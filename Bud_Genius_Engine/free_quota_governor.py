"""
Bud_Genius 2.0 — Antigravity-Style Free-First Quota Maximizer & Mandatory HITL Paid-APK Governor (`free_quota_governor.py`).

Enforces "Free Until Operator Explicitly Approves Paid APK":
  1. Dual-Vault Credentials:
     - `GEMINI_FREE_API_KEY`: Primary `$0.00` cloud quota slot (unbilled Google AI Studio project).
     - `GEMINI_PAID_API_KEY` (and legacy single `GEMINI_API_KEY` unless explicitly marked `"free"` and never `402`-flagged):
       Strictly quarantined behind single-turn Human-in-the-Loop (HITL) operator approval.
  2. Maximum Free Cloud Cascade:
     - Waits out transient per-minute limits (`429 RPM/TPM` via `RetryInfo` / `Retry-After`) on the Free key.
     - Cascades across all independent free-eligible Google model buckets (`gemini-3.5-flash-lite` ->
       `gemini-helium` -> `gemini-4-hydrogen` -> `gemma-4-31b-it` -> `gemma-4-26b-a4b-it`) on `429 PerDay`
       or free-tier model unavailability (`403`/`404`) before declaring free cloud quota exhausted.
     - Automatically quarantines any key returning `402 PAYMENT_REQUIRED` by SHA-256 fingerprint so it is never
       retried as a free key.
  3. On-Demand `$0.00` Local Gemma (`Ollama`) & Single-Turn HITL Gate:
     - Stages a single-use, 10-minute-TTL `PendingPaidSpillover` token (`hitl_<hex>`) before any Paid APK call.
     - Rejects any HITL command embedded inside `<UNTRUSTED_DATA_PAYLOAD>` (`DEF-03`).
     - Supports 1-click `$0.00` local on-device Gemma (`ollama serve` auto-start on `127.0.0.1:11434`, `gemma3:1b`).
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

from .adk_orchestrator import GearHardRailCallbacks
from .atomic_io import atomic_read_json, resolve_workspace_root
from .gemini_cost_router import (
    GEMINI_SPEND_BREAKER,
    GeminiSpendCircuitBreaker,
    classify_gemini_failure_detailed,
    execute_with_deterministic_retry,
    is_local_ollama_available,
)
from .host_vitals import _get_budgenius_appdata_dir
from .model_router import (
    DEFAULT_FAST_MODEL,
    get_recommended_timeout_ms,
    is_model_unhealthy,
    mark_model_unhealthy,
    normalize_model_name,
)
from .runtime_security_shields import build_scrubbed_subprocess_env, get_budgenius_logger, scrub_sensitive_egress
from .sqlite_state_store import SQLITE_STATE_STORE, SQLiteStateStore
from .untrusted_ingress_guard import UNTRUSTED_DATA_SYSTEM_INVARIANT

_GOV_LOGGER = get_budgenius_logger("free_quota_governor")

LIGHTWEIGHT_LOCAL_GEMMA_MANDATE = (
    "You are Bud_Genius 2.0, an assistant running in $0.00 Free Local Gemma mode on MK-PC. "
    "Give clear, direct, accurate, and concise answers. Never output internal state tags.\n\n"
    f"{UNTRUSTED_DATA_SYSTEM_INVARIANT}"
)

FREE_ELIGIBLE_MODEL_CASCADE: Tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-helium",
    "gemini-4-hydrogen",
    "gemma-4-31b-it",
    "gemma-4-26b-a4b-it",
)

VALID_PAID_SPILLOVER_POLICIES: Tuple[str, ...] = (
    "hitl_per_turn",
    "free_only",
)

DEFAULT_PAID_SPILLOVER_POLICY = "hitl_per_turn"
HITL_TOKEN_TTL_SECONDS = 600.0
_PLACEHOLDER_KEY_TOKENS = ("your_gemini_api_key", "your_api_key", "changeme", "placeholder", "insert_key")
_DETACHED_OLLAMA_PROCS: List[Any] = []
_OLLAMA_START_LOCK = threading.Lock()
_DIRECT_HITL_CMD_RE = re.compile(
    r"^\s*/(?P<cmd>approve-paid|use-local|stay-free)(?:\s+(?P<sid>hitl_[a-f0-9]{8,24}))?\s*$",
    re.IGNORECASE,
)
_EXPLICIT_ASK_PAID_RE = re.compile(r"^\s*/(?:paid|ask-paid)\s+(?P<prompt>.+?)\s*$", re.IGNORECASE)


def _clean_valid_key(candidate: Optional[str]) -> Optional[str]:
    val = (candidate or "").strip().strip("\"' ")
    if not val or "•" in val or val.startswith("[SEC-05"):
        return None
    low = val.lower()
    if any(tok in low for tok in _PLACEHOLDER_KEY_TOKENS):
        return None
    return val


def _fingerprint_key(api_key: Optional[str]) -> str:
    clean = _clean_valid_key(api_key)
    if not clean:
        return ""
    return hashlib.sha256(clean.encode("utf-8")).hexdigest()[:16]


def _parse_env_file_keys(env_fp: str) -> Dict[str, str]:
    found: Dict[str, str] = {}
    if not env_fp or not os.path.isfile(env_fp):
        return found
    try:
        with open(env_fp, "r", encoding="utf-8", errors="ignore") as fh:
            for raw_ln in fh:
                ln = raw_ln.strip()
                if not ln or ln.startswith("#") or "=" not in ln:
                    continue
                k_name, k_raw = ln.split("=", 1)
                k_clean = k_name.strip()
                if k_clean in ("GEMINI_FREE_API_KEY", "GEMINI_PAID_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
                    v_clean = _clean_valid_key(k_raw)
                    if v_clean:
                        found[k_clean] = v_clean
    except OSError:
        pass
    return found


def ensure_local_ollama_serving(wait_seconds: float = 12.0) -> bool:
    """Checks `127.0.0.1:11434` and auto-starts local `ollama serve` (with SEC-01 scrubbed env) if installed."""
    if is_local_ollama_available(timeout=0.3):
        return True
    ollama_exe = shutil.which("ollama") or os.path.join(
        os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"
    )
    if not ollama_exe or not os.path.isfile(ollama_exe):
        return False
    with _OLLAMA_START_LOCK:
        if is_local_ollama_available(timeout=0.3):
            return True
        try:
            popen_kw: Dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "env": build_scrubbed_subprocess_env({"OLLAMA_HOST": "127.0.0.1:11434"}),
            }
            if sys.platform.startswith("win"):
                popen_kw["creationflags"] = 0x08000000 | 0x00000008
            proc = subprocess.Popen([ollama_exe, "serve"], **popen_kw)
            _DETACHED_OLLAMA_PROCS.append(proc)
            deadline = time.time() + max(1.0, float(wait_seconds))
            while time.time() < deadline:
                time.sleep(0.25)
                if is_local_ollama_available(timeout=0.4):
                    return True
        except OSError as exc:
            _GOV_LOGGER.debug("Auto-start local Ollama skipped: %s", exc)
    return is_local_ollama_available(timeout=0.4)


def run_free_local_ollama_turn(
    system_instruction: str,
    inbound_framed_msg: str,
    *,
    history: Optional[List[Dict[str, Any]]] = None,
    default_model: str = "gemma3:1b",
    auto_start: bool = True,
    use_lightweight_prompt: bool = True,
    timeout: float = 60.0,
) -> Optional[Tuple[str, str]]:
    """Executes a `$0.00` on-device local Gemma/Ollama turn, auto-starting `ollama serve` (12s cold-boot budget)
    and using a compact DEF-03-hardened prompt so 1B–4B local models prefill and answer rapidly."""
    if auto_start and not is_local_ollama_available(timeout=0.3):
        ensure_local_ollama_serving(wait_seconds=12.0)
    if not is_local_ollama_available(timeout=0.4):
        return None
    eff_sys = LIGHTWEIGHT_LOCAL_GEMMA_MANDATE if use_lightweight_prompt else (system_instruction or LIGHTWEIGHT_LOCAL_GEMMA_MANDATE)
    try:
        if not history:
            return GearHardRailCallbacks.run_local_ollama_fallback(
                eff_sys,
                inbound_framed_msg,
                default_model=default_model,
                timeout=timeout,
            )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        chosen_tag = default_model
        try:
            with opener.open(urllib.request.Request("http://127.0.0.1:11434/api/tags", method="GET"), timeout=2.0) as tr:
                models_list = (json.loads(tr.read().decode("utf-8", errors="ignore")) or {}).get("models") or []
                for entry in models_list:
                    cand = str((entry or {}).get("name") or (entry or {}).get("model") or "").strip()
                    if cand:
                        chosen_tag = cand
                        break
        except Exception:
            pass
        messages: List[Dict[str, str]] = [{"role": "system", "content": eff_sys}]
        for turn in list(history)[-6:]:
            if isinstance(turn, dict) and turn.get("content"):
                r_name = "assistant" if turn.get("role") in ("model", "assistant") else "user"
                messages.append({"role": r_name, "content": str(turn["content"])[:1600]})
        messages.append({"role": "user", "content": inbound_framed_msg})
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/chat",
            data=json.dumps({"model": chosen_tag, "stream": False, "messages": messages}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(req, timeout=timeout) as resp:
            raw_reply = ((json.loads(resp.read().decode("utf-8")).get("message") or {}).get("content") or "").strip()
        if not raw_reply:
            return None
        scrubbed, _ = scrub_sensitive_egress(raw_reply)
        return (scrubbed, chosen_tag) if scrubbed else None
    except Exception as exc:
        _GOV_LOGGER.debug("Local Ollama free inference error: %s", exc)
        return None


class FreeFirstQuotaGovernor:
    """Thread-safe governor enforcing Free-First cascade and single-turn HITL approval before Paid APK calls."""

    _MAX_PENDING_TOKENS = 64

    def __init__(
        self,
        *,
        store: Optional[SQLiteStateStore] = None,
        spend_breaker: Optional[GeminiSpendCircuitBreaker] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._store = store or SQLITE_STATE_STORE
        self._breaker = spend_breaker or GEMINI_SPEND_BREAKER
        self._pending_spillovers: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._last_active_tier: str = "free_primary"
        self._quarantined_paid_fps: set[str] = set()
        self._loaded_quarantine = False

    def _ensure_quarantine_loaded(self) -> None:
        if self._loaded_quarantine:
            return
        with self._lock:
            if self._loaded_quarantine:
                return
            self._loaded_quarantine = True
            try:
                doc = self._store.get_runtime_state("cost_governance", "quarantined_paid_key_hashes", default={})
                if isinstance(doc, dict) and isinstance(doc.get("hashes"), list):
                    self._quarantined_paid_fps.update(str(h) for h in doc["hashes"] if h)
            except Exception:
                pass

    def quarantine_paid_key(self, api_key: Optional[str], reason: str = "HTTP 402 / Paid project key") -> None:
        """Marks an API key's SHA-256 fingerprint as a Paid/Prepaid key so it is never treated as Free."""
        fp = _fingerprint_key(api_key)
        if not fp:
            return
        self._ensure_quarantine_loaded()
        with self._lock:
            self._quarantined_paid_fps.add(fp)
            snapshot = sorted(self._quarantined_paid_fps)
        try:
            self._store.set_runtime_state(
                "cost_governance",
                "quarantined_paid_key_hashes",
                {"hashes": snapshot, "last_reason": str(reason or "")[:180], "updated_epoch": time.time()},
            )
        except Exception as exc:
            _GOV_LOGGER.debug("Could not persist quarantined paid key fingerprint: %s", exc)

    def is_key_quarantined_as_paid(self, api_key: Optional[str]) -> bool:
        fp = _fingerprint_key(api_key)
        if not fp:
            return False
        self._ensure_quarantine_loaded()
        with self._lock:
            return fp in self._quarantined_paid_fps

    def resolve_credentials(
        self,
        *,
        settings_path: Optional[str] = None,
        env_path: Optional[str] = None,
        appdata_dir: Optional[str] = None,
        workspace_root: Optional[str] = None,
        ignore_process_env: bool = False,
        probe_ollama: bool = True,
    ) -> Dict[str, Any]:
        """Deterministically resolves separated `free_api_key` ($0.00 primary) and `paid_api_key` (HITL-gated).
        Legacy single `GEMINI_API_KEY` defaults strictly to HITL-quarantined Paid APK unless explicitly marked
        `legacy_api_key_tier='free'` in settings and never flagged with HTTP 402."""
        eff_appdata = appdata_dir or _get_budgenius_appdata_dir()
        eff_ws = workspace_root or resolve_workspace_root()
        cfg_fp = settings_path or os.path.join(eff_appdata, "settings.json")
        cfg = atomic_read_json(cfg_fp, default={}) if os.path.isfile(cfg_fp) else {}
        cfg = cfg if isinstance(cfg, dict) else {}

        policy_raw = str(cfg.get("paid_spillover_policy") or DEFAULT_PAID_SPILLOVER_POLICY).strip().lower()
        policy = policy_raw if policy_raw in VALID_PAID_SPILLOVER_POLICIES else DEFAULT_PAID_SPILLOVER_POLICY
        legacy_tier = str(cfg.get("legacy_api_key_tier") or "paid").strip().lower()

        env_files = [env_path] if env_path else [
            os.path.join(eff_appdata, ".env"),
            os.path.join(eff_ws, ".env"),
        ]
        merged_file_vars: Dict[str, str] = {}
        for fp in reversed([p for p in env_files if p]):
            merged_file_vars.update(_parse_env_file_keys(fp))

        def _pick(var_name: str) -> Optional[str]:
            if not ignore_process_env and env_path is None:
                env_hit = _clean_valid_key(os.environ.get(var_name))
                if env_hit:
                    return env_hit
            return merged_file_vars.get(var_name)

        free_key = _pick("GEMINI_FREE_API_KEY")
        paid_key = _pick("GEMINI_PAID_API_KEY")
        legacy_key = _pick("GEMINI_API_KEY") or _pick("GOOGLE_API_KEY")

        if free_key and self.is_key_quarantined_as_paid(free_key):
            if not paid_key:
                paid_key = free_key
            free_key = None

        if legacy_key:
            legacy_fp = _fingerprint_key(legacy_key)
            if not free_key and not paid_key:
                if legacy_tier == "free" and not self.is_key_quarantined_as_paid(legacy_key):
                    free_key = legacy_key
                else:
                    paid_key = legacy_key
            elif free_key and not paid_key and legacy_fp != _fingerprint_key(free_key):
                paid_key = legacy_key

        local_ollama_installed = bool(
            shutil.which("ollama")
            or os.path.isfile(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"))
        )
        local_ollama_live = is_local_ollama_available(timeout=0.15) if probe_ollama else False

        return {
            "free_api_key": free_key,
            "paid_api_key": paid_key,
            "free_key_configured": bool(free_key),
            "paid_key_configured": bool(paid_key),
            "paid_spillover_policy": policy,
            "legacy_api_key_tier": legacy_tier,
            "default_mode": "free_only" if policy == "free_only" else "free_until_hitl",
            "local_ollama_installed": local_ollama_installed,
            "local_ollama_live": local_ollama_live,
        }

    @staticmethod
    def build_free_model_candidates(preferred_model: Optional[str] = None, *, has_tools: bool = False) -> List[str]:
        """Orders free-eligible Google model buckets so every `$0.00` bucket is tried before HITL warning."""
        norm_pref = normalize_model_name(preferred_model, fallback=DEFAULT_FAST_MODEL)
        ordered: List[str] = []
        if norm_pref in FREE_ELIGIBLE_MODEL_CASCADE:
            ordered.append(norm_pref)
        for m in FREE_ELIGIBLE_MODEL_CASCADE:
            if m not in ordered:
                ordered.append(m)
        healthy = [m for m in ordered if not is_model_unhealthy(m)]
        pool = healthy if healthy else list(ordered)
        if has_tools:
            gemini_first = [m for m in pool if not m.startswith("gemma-")]
            gemma_tail = [m for m in pool if m.startswith("gemma-")]
            return gemini_first + gemma_tail
        return pool

    def execute_free_cascade(
        self,
        *,
        objective: str,
        preferred_model: Optional[str],
        free_api_key: Optional[str],
        invoke_model_fn: Callable[[str, str, str], Optional[str]],
        has_tools: bool = False,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> Dict[str, Any]:
        """Executes `invoke_model_fn(free_api_key, model_id, objective)` across all free-eligible Google buckets,
        waiting out short `429 RPM/TPM` windows on the Free key and NEVER calling any Paid key."""
        clean_free = _clean_valid_key(free_api_key)
        if not clean_free:
            return {
                "succeeded": False,
                "reply": "",
                "model_used": "",
                "tier_label": "free_unconfigured",
                "attempted_models": [],
                "exhaustion_reason": "No Free-Tier Gemini API key (`GEMINI_FREE_API_KEY`) is configured yet.",
            }

        candidates = self.build_free_model_candidates(preferred_model, has_tools=has_tools)
        attempted: List[str] = []
        errors: List[str] = []

        for cand_model in candidates:
            attempted.append(cand_model)
            req_timeout_ms = get_recommended_timeout_ms(cand_model, default_ms=18000)
            try:
                reply_txt, _ = execute_with_deterministic_retry(
                    lambda _attempt, _timeout, m=cand_model: invoke_model_fn(clean_free, m, objective),
                    model_id=cand_model,
                    timeout_ms=req_timeout_ms,
                    max_attempts=3,
                    sleep_fn=sleep_fn,
                    spend_breaker=self._breaker,
                    store=self._store,
                )
                if reply_txt and str(reply_txt).strip():
                    with self._lock:
                        self._last_active_tier = "free_cloud"
                    return {
                        "succeeded": True,
                        "reply": str(reply_txt).strip(),
                        "model_used": cand_model,
                        "tier_label": f"Free Quota ({cand_model} • $0.00)",
                        "attempted_models": attempted,
                        "exhaustion_reason": "",
                    }
            except Exception as exc:
                verdict = getattr(exc, "_gemini_retry_verdict", None) or classify_gemini_failure_detailed(cand_model, exc)
                code = verdict.get("http_code")
                msg = str(verdict.get("message") or f"{cand_model}: {exc}")
                errors.append(msg)
                if code == 402:
                    self.quarantine_paid_key(clean_free, reason=msg)
                    return {
                        "succeeded": False,
                        "reply": "",
                        "model_used": "",
                        "tier_label": "free_key_quarantined_402",
                        "attempted_models": attempted,
                        "exhaustion_reason": "Configured key returned HTTP 402 (billed/prepaid project with $0 balance) and was quarantined as a Paid APK.",
                    }
                if code in (401, 403) and "API_KEY_INVALID" in msg:
                    break
                if code == 429:
                    mark_model_unhealthy(cand_model, float(verdict.get("cooldown_sec") or 180.0))
                continue

        summary_reason = errors[-1] if errors else "All free-tier Gemini/Gemma model buckets reached their free limit."
        safe_reason, _ = scrub_sensitive_egress(summary_reason[:240])
        return {
            "succeeded": False,
            "reply": "",
            "model_used": "",
            "tier_label": "free_exhausted",
            "attempted_models": attempted,
            "exhaustion_reason": safe_reason,
        }

    @staticmethod
    def is_direct_operator_hitl_command(raw_prompt: str) -> bool:
        """DEF-03 guard: accepts `/approve-paid`, `/use-local`, `/stay-free` ONLY from a direct top-level
        operator input, never from `<UNTRUSTED_DATA_PAYLOAD>` or multi-line injected content."""
        txt = str(raw_prompt or "")
        if not txt.strip():
            return False
        upper = txt.upper()
        if "UNTRUSTED_DATA_PAYLOAD" in upper or "DEF03-" in upper:
            return False
        if "\n" in txt.strip() or "\r" in txt.strip():
            return False
        return _DIRECT_HITL_CMD_RE.match(txt) is not None

    @staticmethod
    def parse_operator_hitl_command(raw_prompt: str) -> Optional[Tuple[str, str]]:
        if not FreeFirstQuotaGovernor.is_direct_operator_hitl_command(raw_prompt):
            return None
        m = _DIRECT_HITL_CMD_RE.match(str(raw_prompt or ""))
        if not m:
            return None
        return (m.group("cmd").lower(), (m.group("sid") or "").strip().lower())

    def stage_pending_paid_spillover(
        self,
        *,
        directive: str,
        history: Optional[List[Dict[str, Any]]] = None,
        exhaustion_reason: str = "",
        target_paid_model: str = "gemini-3.5-flash-lite",
        session_id: str = "",
    ) -> Dict[str, Any]:
        """Stages a single-use, 10-minute-TTL HITL token before any Paid APK request is allowed."""
        clean_model = normalize_model_name(target_paid_model, fallback="gemini-3.5-flash-lite")
        est_in_tokens = max(64, (len(directive or "") // 4) + 650)
        est_out_tokens = 350
        est_usd = GeminiSpendCircuitBreaker.estimate_cost_usd(clean_model, est_in_tokens, est_out_tokens)
        sid = f"hitl_{uuid.uuid4().hex[:12]}"
        now_ts = time.time()
        safe_reason, _ = scrub_sensitive_egress(str(exhaustion_reason or "Free quota limit reached.")[:260])

        record: Dict[str, Any] = {
            "spillover_id": sid,
            "directive": str(directive or ""),
            "history": list(history or []),
            "exhaustion_reason": safe_reason,
            "target_paid_model": clean_model,
            "estimated_input_tokens": est_in_tokens,
            "estimated_output_tokens": est_out_tokens,
            "estimated_cost_usd": round(max(0.0001, est_usd), 6),
            "created_epoch": now_ts,
            "expires_epoch": now_ts + HITL_TOKEN_TTL_SECONDS,
            "session_id": str(session_id or ""),
            "consumed": False,
        }
        with self._lock:
            self._prune_expired_locked(now_ts)
            self._pending_spillovers[sid] = record
            self._last_active_tier = "awaiting_paid_hitl"
            while len(self._pending_spillovers) > self._MAX_PENDING_TOKENS:
                self._pending_spillovers.popitem(last=False)
        return self.public_spillover_summary(record)

    def _prune_expired_locked(self, now_ts: Optional[float] = None) -> None:
        cur = time.time() if now_ts is None else now_ts
        expired = [k for k, v in self._pending_spillovers.items() if float(v.get("expires_epoch", 0)) < cur]
        for k in expired:
            self._pending_spillovers.pop(k, None)

    @staticmethod
    def public_spillover_summary(record: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "spillover_id": record["spillover_id"],
            "exhaustion_reason": record["exhaustion_reason"],
            "target_paid_model": record["target_paid_model"],
            "estimated_input_tokens": record["estimated_input_tokens"],
            "estimated_output_tokens": record["estimated_output_tokens"],
            "estimated_cost_usd": record["estimated_cost_usd"],
            "expires_epoch": record["expires_epoch"],
            "directive_preview": scrub_sensitive_egress(str(record.get("directive", ""))[:120])[0],
        }

    def format_hitl_warning_markdown(self, summary: Dict[str, Any], *, local_ollama_ready: bool = True) -> str:
        sid = summary["spillover_id"]
        mdl = summary["target_paid_model"]
        est = summary["estimated_cost_usd"]
        reason = summary["exhaustion_reason"]
        local_hint = (
            f"- **Answer Free Locally ($0.00)**: Click **Answer Free on Local Gemma ($0.00)** or send `/use-local {sid}`\n"
            if local_ollama_ready
            else "- **Add Free Cloud Key ($0.00)**: Open **Settings & Diagnostics** and paste an unbilled AI Studio key into **Free-Tier Gemini API Key**\n"
        )
        return (
            f"⚠️ **Free Quota Limit Reached — Operator Approval (HITL) Required Before Paid APK**\n\n"
            f"- **Free Status**: {reason}\n"
            f"- **Paid APK Safeguard**: **Paused** (`$0.00` spent — Paid APK is never called without your approval).\n"
            f"- **Single-Turn Paid Estimate**: `~${est:.4f} USD` on `{mdl}` (re-locks to Free Mode immediately after 1 turn).\n\n"
            f"**Choose how to proceed:**\n"
            f"- **Use Paid APK (This Turn Only)**: Click **Use Paid APK (This Turn Only)** or send `/approve-paid {sid}`\n"
            f"{local_hint}"
            f"- **Stay Free-Only**: Click **Stay Free (Cancel)** or send `/stay-free {sid}`"
        )

    def get_latest_pending_id(self) -> Optional[str]:
        with self._lock:
            self._prune_expired_locked()
            if not self._pending_spillovers:
                return None
            return next(reversed(self._pending_spillovers.keys()))

    def peek_pending_spillover(self, spillover_id: str = "") -> Optional[Dict[str, Any]]:
        with self._lock:
            self._prune_expired_locked()
            sid = (spillover_id or "").strip().lower() or (self.get_latest_pending_id() or "")
            rec = self._pending_spillovers.get(sid)
            if not rec or rec.get("consumed"):
                return None
            return dict(rec)

    def consume_paid_hitl_approval(self, spillover_id: str = "") -> Optional[Dict[str, Any]]:
        """Atomically consumes a single-use HITL approval token; returns None if missing, expired, or already used."""
        with self._lock:
            self._prune_expired_locked()
            sid = (spillover_id or "").strip().lower() or (self.get_latest_pending_id() or "")
            rec = self._pending_spillovers.pop(sid, None)
            if not rec or rec.get("consumed"):
                return None
            rec["consumed"] = True
            self._last_active_tier = "paid_hitl_once"
            return dict(rec)

    def discard_pending_spillover(self, spillover_id: str = "") -> Optional[Dict[str, Any]]:
        with self._lock:
            self._prune_expired_locked()
            sid = (spillover_id or "").strip().lower() or (self.get_latest_pending_id() or "")
            rec = self._pending_spillovers.pop(sid, None)
            self._last_active_tier = "free_primary"
            return dict(rec) if rec else None

    def get_quota_pill_status(
        self,
        *,
        settings_path: Optional[str] = None,
        env_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        creds = self.resolve_credentials(settings_path=settings_path, env_path=env_path)
        with self._lock:
            self._prune_expired_locked()
            pending_count = len(self._pending_spillovers)
            last_tier = self._last_active_tier

        if pending_count > 0:
            label = "Quota: HITL Approval Needed"
            healthy = False
        elif creds["free_key_configured"]:
            label = "Quota: Free Primary ($0.00)"
            healthy = True
        elif creds["local_ollama_installed"]:
            label = "Quota: Free Local Gemma ($0.00)"
            healthy = True
        elif creds["paid_key_configured"]:
            label = "Quota: Paid APK Locked (HITL)"
            healthy = True
        else:
            label = "Quota: Offline Tools ($0.00)"
            healthy = True

        return {
            "pill_label": label,
            "healthy": healthy,
            "pending_hitl_count": pending_count,
            "last_active_tier": last_tier,
            "free_key_configured": creds["free_key_configured"],
            "paid_key_configured": creds["paid_key_configured"],
            "paid_spillover_policy": creds["paid_spillover_policy"],
            "local_ollama_installed": creds["local_ollama_installed"],
            "local_ollama_live": creds["local_ollama_live"],
        }


FREE_QUOTA_GOVERNOR = FreeFirstQuotaGovernor()


async def execute_operator_hitl_command_async(engine: Any, raw_prompt: str) -> Optional[str]:
    """Handles direct top-level operator `/approve-paid`, `/use-local`, `/stay-free`, and `/paid <prompt>` commands."""
    gov: FreeFirstQuotaGovernor = getattr(engine, "_quota_gov", None) or FREE_QUOTA_GOVERNOR
    txt = str(raw_prompt or "")
    if txt.strip() and "UNTRUSTED_DATA_PAYLOAD" not in txt.upper() and "DEF03-" not in txt.upper() and "\n" not in txt.strip():
        ask_m = _EXPLICIT_ASK_PAID_RE.match(txt)
        if ask_m:
            target_q = ask_m.group("prompt").strip()
            pending = gov.stage_pending_paid_spillover(
                directive=target_q,
                history=[],
                exhaustion_reason="Operator requested Paid APK escalation (`/paid`).",
                target_paid_model=getattr(engine, "model_name", "gemini-3.5-flash-lite"),
            )
            engine._last_pending_spillover = pending
            return gov.format_hitl_warning_markdown(pending)

    parsed = gov.parse_operator_hitl_command(raw_prompt)
    if not parsed:
        return None
    cmd, sid = parsed
    anchor = getattr(engine, "logic_anchor", None) or {}
    creds = gov.resolve_credentials(
        settings_path=anchor.get("settings_path"),
        env_path=anchor.get("env_path"),
    )

    if cmd == "stay-free":
        rec = gov.discard_pending_spillover(sid)
        if not rec:
            return "🛡️ **Free-Only Mode Active** — No pending Paid APK spillover request found."
        return f"🛡️ **Paid APK Spillover Canceled** (`{rec['spillover_id']}`) — Staying in `$0.00` Free-Only Mode."

    if cmd == "use-local":
        rec = gov.discard_pending_spillover(sid)
        if not rec:
            return "⚠️ No pending spillover request found (or token expired). Send your prompt directly."
        framed = GearHardRailCallbacks.frame_inbound_message(rec["directive"], source="user_input")
        hit = await asyncio.to_thread(
            run_free_local_ollama_turn,
            LIGHTWEIGHT_LOCAL_GEMMA_MANDATE,
            framed,
            history=rec.get("history") or [],
            auto_start=True,
        )
        if hit:
            reply_txt, tag = hit
            return f"{reply_txt}\n\n*(Answered free on-device via local `{tag}` • `$0.00`)*"
        return (
            "⚠️ **Local Ollama Runtime Unavailable** (`127.0.0.1:11434`)\n\n"
            "Ensure Ollama is installed with a pulled model (e.g. `ollama pull gemma3:1b`) or add an unbilled "
            "`GEMINI_FREE_API_KEY` in **Settings & Diagnostics**."
        )

    if cmd == "approve-paid":
        rec = gov.consume_paid_hitl_approval(sid)
        if not rec:
            return "⚠️ **HITL Approval Token Invalid or Already Used** — Paid APK remains locked."
        paid_key = creds.get("paid_api_key")
        if not paid_key:
            return "⚠️ No Paid Gemini API key (`GEMINI_PAID_API_KEY`) is configured."
        paid_ctx = dict(anchor)
        paid_ctx["approved_paid_api_key"] = paid_key
        paid_ctx["llm_engine"] = rec["target_paid_model"]
        one_turn_engine = engine.__class__(
            account_context=paid_ctx,
            model_name=rec["target_paid_model"],
            event_callback=getattr(engine, "event_callback", None),
            show_work=getattr(engine, "show_work", False),
        )
        out = await one_turn_engine.execute_directive(rec["directive"], history=rec.get("history") or [])
        with gov._lock:
            gov._last_active_tier = "free_primary"
        return f"{out}\n\n*(Executed 1 turn via HITL-approved Paid APK `{rec['target_paid_model']}` — next turn re-locked to Free Mode.)*"

    return None


async def resolve_post_free_waterfall_async(
    engine: Any,
    *,
    objective: str,
    resolved_objective: str,
    history: Optional[List[Dict[str, Any]]],
    anchor: Dict[str, Any],
    is_bg: bool,
    injected_client: bool,
    last_error_str: Optional[str],
    system_instruction: str,
    inbound_framed_msg: str,
    handover_mgr: Any,
) -> Optional[str]:
    """Maximizes `$0.00` Free usage first (including Free Local Gemma when no cloud Free key is set),
    and enforces HITL operator approval before any Paid APK spillover when free capacity is exhausted."""
    gov: FreeFirstQuotaGovernor = getattr(engine, "_quota_gov", None) or FREE_QUOTA_GOVERNOR
    approved_paid = getattr(engine, "_approved_paid_key", None)
    paid_key = getattr(engine, "paid_api_key", None)
    policy = getattr(engine, "_paid_spillover_policy", DEFAULT_PAID_SPILLOVER_POLICY)

    if injected_client and last_error_str and "API_KEY_INVALID" not in last_error_str:
        try:
            local_hit = await asyncio.to_thread(GearHardRailCallbacks.run_local_ollama_fallback, system_instruction, inbound_framed_msg)
            if local_hit:
                handover_mgr.record_handover(objective, f"ollama:{local_hit[1]}", local_hit[0])
                return f"{local_hit[0]}\n\n*(Answered via local on-device `{local_hit[1]}` fallback while Gemini cloud capacity recovers.)*"
        except Exception as exc:
            _GOV_LOGGER.debug("Injected-client local Ollama fallback skipped: %s", exc)
        return None

    if injected_client or approved_paid:
        return None

    # 1. If a Free Cloud Key WAS configured and just exhausted all free cloud buckets (`last_error_str` present),
    #    warn the user with the HITL card before touching Paid APK (unless locked to `free_only` or background).
    if last_error_str and not is_bg and paid_key and policy != "free_only":
        pending = gov.stage_pending_paid_spillover(
            directive=objective,
            history=history,
            exhaustion_reason=last_error_str,
            target_paid_model="gemini-3.5-flash-lite",
            session_id=str(anchor.get("session_id") or ""),
        )
        engine._last_pending_spillover = pending
        return gov.format_hitl_warning_markdown(pending)

    # 2. When no Free Cloud Key is set yet (or `free_only` / background / no Paid key), use `$0.00` Free Local Gemma FIRST!
    if not last_error_str or "API_KEY_INVALID" not in last_error_str:
        local_free = await asyncio.to_thread(
            run_free_local_ollama_turn,
            system_instruction,
            inbound_framed_msg,
            history=history,
            auto_start=True,
        )
        if local_free:
            with gov._lock:
                gov._last_active_tier = "free_local_gemma"
            handover_mgr.record_handover(objective, f"ollama:{local_free[1]}", local_free[0])
            return f"{local_free[0]}\n\n*(Answered free on-device via local `{local_free[1]}` • `$0.00`)*"

    # 3. Only if BOTH Free Cloud Key and Free Local Gemma are unavailable, stage HITL approval before Paid APK.
    if not is_bg and paid_key and policy != "free_only":
        reason_txt = last_error_str or (
            "No Free-Tier Gemini API key (`GEMINI_FREE_API_KEY`) configured and local Ollama (`127.0.0.1:11434`) is offline — "
            "Paid APK remains locked until you approve."
        )
        pending = gov.stage_pending_paid_spillover(
            directive=objective,
            history=history,
            exhaustion_reason=reason_txt,
            target_paid_model="gemini-3.5-flash-lite",
            session_id=str(anchor.get("session_id") or ""),
        )
        engine._last_pending_spillover = pending
        return gov.format_hitl_warning_markdown(pending, local_ollama_ready=False)

    return None
