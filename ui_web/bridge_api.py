"""
Bud_Genius 2.0 — Python-to-WebView2 Hard-Rail API Bridge (`ui_web/bridge_api.py`).

Mounted via `webview.create_window(..., js_api=bridge)` with strictly scoped public methods:
  - Never exposes `eval`, shell execution, raw filesystem reads, or raw secret credentials to JS.
  - All engine directives, Doctor checks, and Mobile Drive reconciliations execute asynchronously
    on `UI_WORKER_POOL` so the WebView2 UI thread never blocks.
  - All outbound strings and structures pass through `SEC-05` (`scrub_sensitive_egress` /
    `scrub_sensitive_structure`) and `SEC-02` (`assert_path_not_secret_or_restricted`).
"""

from __future__ import annotations

import asyncio
from collections import OrderedDict
import json
import os
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from Bud_Genius_Engine import (
    DEFAULT_FAST_MODEL,
    FREE_QUOTA_GOVERNOR,
    GEMINI_PRO_SKILLS_REGISTRY,
    MCP_BRIDGE,
    STORAGE_PARTITION_GUARD,
    UI_SELECTABLE_MODELS,
    UI_WORKER_POOL,
    BudGenius,
    FreeFirstQuotaGovernor,
    assert_path_not_secret_or_restricted,
    atomic_read_json,
    atomic_write_json,
    ensure_local_ollama_serving,
    enforce_owner_only_file_permissions,
    get_active_adk_runtime_info,
    get_budgenius_logger,
    normalize_model_name,
    read_standalone_mobile_drive_state,
    reconcile_pending_mobile_drive_updates,
    resolve_adk_mode,
    resolve_budgenius_appdata_root,
    resolve_gdrive_partition_dir,
    resolve_gemini_api_key,
    resolve_tool_output_root,
    scrub_sensitive_egress,
    scrub_sensitive_structure,
    verify_kernel_integrity,
)
from Bud_Genius_Engine.lifeos_cherrypick import run_bud_genius_doctor

_BRIDGE_LOGGER = get_budgenius_logger("webview_bridge")


def compute_responsive_layout_metrics(
    width_px: int,
    height_px: int = 840,
    *,
    sidebar_visible: bool = True,
    aux_open: bool = False,
) -> Dict[str, Any]:
    """Deterministic responsive layout breakpoint solver (`< 1,040 px` compact,
    `1,040–1,360 px` split, `> 1,360 px` wide) shared by CSS breakpoints and bridge telemetry."""
    w = max(560, int(width_px or 1280))
    h = max(480, int(height_px or 820))
    if w < 1040:
        bp = "compact"
        sidebar_w = 216
        aux_w = 296
        auto_collapse_sidebar = True
        chat_padx = 12
        composer_padx = 14
        card_padx = 14
        welcome_cols = 1
    elif w <= 1360:
        bp = "split"
        sidebar_w = 236
        aux_w = 324
        auto_collapse_sidebar = False
        chat_padx = 24
        composer_padx = 28
        card_padx = 20
        welcome_cols = 2
    else:
        bp = "wide"
        sidebar_w = 256
        aux_w = 352
        auto_collapse_sidebar = False
        chat_padx = 44
        composer_padx = 52
        card_padx = 24
        welcome_cols = 2

    eff_sidebar_w = sidebar_w if (sidebar_visible and not auto_collapse_sidebar) else (sidebar_w if sidebar_visible else 0)
    eff_aux_w = aux_w if aux_open else 0
    avail_main_w = max(360, w - eff_sidebar_w - eff_aux_w - (chat_padx * 2))

    if bp == "compact":
        user_wrap = max(240, avail_main_w - 64)
        welcome_wrap = max(240, avail_main_w - 72)
    else:
        user_wrap = max(360, min(800, int(avail_main_w * 0.68)))
        welcome_wrap = max(240, (avail_main_w // welcome_cols) - 68)

    return {
        "breakpoint": bp,
        "width_px": w,
        "height_px": h,
        "sidebar_width": sidebar_w,
        "aux_width": aux_w,
        "auto_collapse_sidebar": auto_collapse_sidebar,
        "chat_padx": chat_padx,
        "composer_padx": composer_padx,
        "continuity_padx": card_padx,
        "welcome_columns": welcome_cols,
        "avail_main_width": avail_main_w,
        "user_bubble_wraplength": user_wrap,
        "welcome_card_wraplength": welcome_wrap,
    }


def format_mobile_drive_sync_pills(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Formats deterministic metric (`GiB`) continuity status pills from mobile/Drive sync payloads."""
    rec = payload.get("reconcile") if isinstance(payload, dict) else {}
    drv = payload.get("drive_state") if isinstance(payload, dict) else {}
    part_status = payload.get("drive_partition") if isinstance(payload, dict) else {}
    rec = rec if isinstance(rec, dict) else {}
    drv = drv if isinstance(drv, dict) else {}
    part_status = part_status if isinstance(part_status, dict) else {}

    rec_n = int(rec.get("reconciled_count", 0) or 0)
    conf_n = int(rec.get("conflict_preserved_count", 0) or 0)
    slug = str(rec.get("latest_project_slug") or drv.get("latest_project_slug") or "").strip()
    summary = str(rec.get("latest_status_summary") or drv.get("latest_status_summary") or "").strip()

    if slug:
        short_sum = (summary[:56] + "…") if len(summary) > 56 else (summary or "Synchronized")
        proj_pill = f"{slug}: {short_sum}"
    else:
        proj_pill = "Local SQLite WAL Active • Up to Date"

    if drv.get("available") or part_status.get("mounted"):
        used_gib = float(drv.get("partition_usage_gib", part_status.get("current_usage_gib", 0.0)) or 0.0)
        cap_gib = float(drv.get("ceiling_gib", part_status.get("ceiling_gib", 500.0)) or 500.0)
        pend_n = int(drv.get("pending_ops_count", 0) or 0)
        if rec_n > 0:
            drive_pill = f"Reconciled +{rec_n} mobile op(s) • {used_gib:.2f} / {cap_gib:.0f} GiB"
        else:
            drive_pill = f"Drive Mounted ({pend_n} queued) • {used_gib:.2f} / {cap_gib:.0f} GiB"
        mounted = True
    else:
        drive_pill = "Drive Offline • Local WAL Continuity Active (500.00 GiB Cap)"
        mounted = False

    return {
        "mounted": mounted,
        "reconciled_count": rec_n,
        "conflict_preserved_count": conf_n,
        "project_pill": proj_pill,
        "drive_pill": drive_pill,
    }


class BudGeniusWebBridge:
    """Strictly scoped Hard-Rail Python-to-WebView2 JS API bridge."""

    _MAX_RETAINED_JOBS = 128
    _MAX_CHAT_HISTORY = 32
    _SECRET_CFG_KEYS = frozenset({
        "gemini_api_key",
        "gemini_free_api_key",
        "gemini_paid_api_key",
        "google_api_key",
        "api_key",
        "bud_smtp_password",
        "alpaca_secret_key",
        "token",
        "secret",
    })

    def __init__(
        self,
        *,
        settings_path: Optional[str] = None,
        env_path: Optional[str] = None,
        quota_governor: Optional[FreeFirstQuotaGovernor] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._window: Optional[Any] = None
        self._explicit_settings_path = os.path.abspath(settings_path) if settings_path else None
        self._explicit_env_path = os.path.abspath(env_path) if env_path else None
        self._quota_gov: FreeFirstQuotaGovernor = quota_governor or FREE_QUOTA_GOVERNOR
        self._jobs: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self._history: List[Dict[str, str]] = []
        self._engine: Optional[BudGenius] = None
        self._engine_model: str = ""

    def _attach_window(self, window: Any) -> None:
        self._window = window

    def _resolve_settings_path(self) -> str:
        if self._explicit_settings_path:
            return self._explicit_settings_path
        return os.path.join(resolve_budgenius_appdata_root(), "settings.json")

    def _resolve_env_path(self) -> str:
        if self._explicit_env_path:
            return self._explicit_env_path
        return os.path.join(resolve_budgenius_appdata_root(), ".env")

    def _load_raw_settings(self) -> Dict[str, Any]:
        cfg = atomic_read_json(self._resolve_settings_path(), default={})
        return dict(cfg) if isinstance(cfg, dict) else {}

    def _persist_env_keys(self, key_updates: Dict[str, str]) -> None:
        cleaned_updates: Dict[str, str] = {}
        for var_k, raw_v in key_updates.items():
            cv = str(raw_v or "").strip()
            if cv and "\n" not in cv and "\r" not in cv and "•" not in cv and not cv.startswith("[SEC-05"):
                cleaned_updates[var_k] = cv
        if not cleaned_updates:
            return
        env_file = self._resolve_env_path()
        os.makedirs(os.path.dirname(env_file), exist_ok=True)
        kept_lines: List[str] = []
        if os.path.isfile(env_file):
            with open(env_file, "r", encoding="utf-8", errors="replace") as ef:
                for ln in ef:
                    stripped = ln.strip()
                    if any(stripped.startswith(f"{vk}=") for vk in cleaned_updates):
                        continue
                    kept_lines.append(ln if ln.endswith("\n") else f"{ln}\n")
        for vk, cv in cleaned_updates.items():
            kept_lines.append(f"{vk}={cv}\n")
        with open(env_file, "w", encoding="utf-8", newline="\n") as ef:
            ef.writelines(kept_lines)
        enforce_owner_only_file_permissions(env_file)
        if self._explicit_env_path is None and "GEMINI_FREE_API_KEY" in cleaned_updates:
            os.environ["GEMINI_FREE_API_KEY"] = cleaned_updates["GEMINI_FREE_API_KEY"]

    def _resolve_active_creds(self) -> Dict[str, Any]:
        return self._quota_gov.resolve_credentials(
            settings_path=self._resolve_settings_path(),
            env_path=self._resolve_env_path(),
            ignore_process_env=(self._explicit_env_path is not None),
        )

    def _has_configured_api_key(self) -> bool:
        creds = self._resolve_active_creds()
        return bool(creds["free_key_configured"] or creds["paid_key_configured"])

    def _get_or_create_engine(self, model_name: str, adk_mode: str) -> BudGenius:
        norm_m = normalize_model_name(model_name, fallback=DEFAULT_FAST_MODEL)
        with self._lock:
            if self._engine is None or self._engine_model != norm_m:
                ctx = {
                    "framework_identifier": "bud_genius_webview_ui",
                    "llm_engine": norm_m,
                    "adk_mode": adk_mode,
                    "units": "metric",
                    "source": "desktop_webview_ui",
                    "settings_path": self._resolve_settings_path(),
                    "env_path": self._resolve_env_path(),
                    "quota_governor": self._quota_gov,
                }
                self._engine = BudGenius(
                    account_context=ctx,
                    model_name=norm_m,
                    event_callback=self._on_engine_event,
                    show_work=False,
                )
                self._engine_model = norm_m
            elif isinstance(self._engine.logic_anchor, dict):
                self._engine.logic_anchor["adk_mode"] = adk_mode
                self._engine.adk_mode = resolve_adk_mode(runtime_context=self._engine.logic_anchor)
            return self._engine

    def _on_engine_event(self, event_type: str, payload: Any) -> None:
        if event_type != "status":
            return
        safe_stage, _ = scrub_sensitive_egress(str(payload or "")[:180])
        if not safe_stage:
            return
        with self._lock:
            for job in reversed(self._jobs.values()):
                if job.get("status") == "running":
                    job["stage"] = safe_stage
                    self._notify_frontend_job(job)
                    break

    def _notify_frontend_job(self, job_snapshot: Dict[str, Any]) -> None:
        win = self._window
        if win is None:
            return
        try:
            safe_json = json.dumps(scrub_sensitive_structure(dict(job_snapshot)), ensure_ascii=False)
            win.evaluate_js(
                f"window.dispatchEvent(new CustomEvent('budgenius:job', {{ detail: {safe_json} }}));"
            )
        except Exception as js_err:
            _BRIDGE_LOGGER.debug("WebView evaluate_js push skipped (polling fallback active): %s", js_err)

    def _build_drive_and_mobile_summary(self, cfg: Dict[str, Any]) -> Dict[str, Any]:
        cfg_drive = str(cfg.get("gdrive_partition_dir") or "").strip()
        part_dir = cfg_drive or (resolve_gdrive_partition_dir() or "")
        part_status = dict(STORAGE_PARTITION_GUARD.get_partition_status_summary(partition_dir=part_dir))
        gib = float(1024**3)
        part_status.setdefault("ceiling_gib", round(float(part_status.get("ceiling_bytes", 536_870_912_000) or 0) / gib, 2))
        part_status.setdefault("current_usage_gib", round(float(part_status.get("current_usage_bytes", 0) or 0) / gib, 4))
        mob_state = read_standalone_mobile_drive_state(partition_dir=part_dir or None)
        return {
            "drive_partition": scrub_sensitive_structure(part_status),
            "mobile_sync": scrub_sensitive_structure(mob_state),
        }

    # ==========================================================================
    # Public Scoped JS Bridge Methods (`window.pywebview.api.*`)
    # ==========================================================================

    def get_bootstrap_state(self) -> Dict[str, Any]:
        """Returns sanitized startup state for the HTML5 desktop shell."""
        cfg = self._load_raw_settings()
        raw_model = str(cfg.get("llm_engine") or cfg.get("model") or DEFAULT_FAST_MODEL)
        active_model = normalize_model_name(raw_model, fallback=DEFAULT_FAST_MODEL)
        selectable = [
            m for m in UI_SELECTABLE_MODELS
            if isinstance(m, str) and "argon" not in m.lower()
        ]
        if active_model not in selectable:
            selectable.insert(0, active_model)

        adk_info = get_active_adk_runtime_info(
            explicit_mode=cfg.get("adk_mode"),
            settings_path=self._resolve_settings_path(),
        )
        kernel_info = verify_kernel_integrity()
        storage_summary = self._build_drive_and_mobile_summary(cfg)

        tier0_default = os.environ.get("BUD_TIER0_LOCAL_BACKGROUND", "1").strip().lower() not in (
            "0", "false", "no", "off", "disabled"
        )
        tier0_enabled = bool(cfg.get("tier0_local_background", tier0_default))

        quota_pill = self._quota_gov.get_quota_pill_status(
            settings_path=self._resolve_settings_path(),
            env_path=self._resolve_env_path(),
        )
        if (
            self._explicit_settings_path is None
            and not quota_pill.get("free_key_configured")
            and quota_pill.get("local_ollama_installed")
            and not quota_pill.get("local_ollama_live")
        ):
            UI_WORKER_POOL.submit(ensure_local_ollama_serving, 12.0)
        payload = {
            "app_title": "Bud_Genius 2.0",
            "active_model": active_model,
            "selectable_models": selectable,
            "adk_runtime": adk_info,
            "adk_mode": adk_info.get("requested_mode", "adk"),
            "effective_adk_mode": adk_info.get("effective_mode", "adk-runner"),
            "tier0_local_background": tier0_enabled,
            "kernel_integrity": kernel_info,
            "drive_partition": storage_summary["drive_partition"],
            "mobile_sync": storage_summary["mobile_sync"],
            "tools_count": len(MCP_BRIDGE.list_mcp_tools()),
            "skills_count": len(GEMINI_PRO_SKILLS_REGISTRY),
            "api_key_configured": self._has_configured_api_key(),
            "quota_status": quota_pill,
            "units": "metric_si_iec",
        }
        return scrub_sensitive_structure(payload)

    def get_settings(self) -> Dict[str, Any]:
        """Reads sanitized user settings from `settings.json` without ever returning secret keys."""
        cfg = self._load_raw_settings()
        for sec_k in list(cfg.keys()):
            if sec_k.lower() in self._SECRET_CFG_KEYS:
                cfg.pop(sec_k, None)

        active_model = normalize_model_name(
            str(cfg.get("llm_engine") or cfg.get("model") or DEFAULT_FAST_MODEL),
            fallback=DEFAULT_FAST_MODEL,
        )
        adk_mode = resolve_adk_mode(
            explicit_mode=cfg.get("adk_mode"),
            settings_path=self._resolve_settings_path(),
        )
        tier0_default = os.environ.get("BUD_TIER0_LOCAL_BACKGROUND", "1").strip().lower() not in (
            "0", "false", "no", "off", "disabled"
        )
        creds = self._resolve_active_creds()
        has_free = bool(creds["free_key_configured"])
        has_paid = bool(creds["paid_key_configured"])
        has_any = has_free or has_paid
        return {
            "llm_engine": active_model,
            "adk_mode": adk_mode,
            "paid_spillover_policy": creds["paid_spillover_policy"],
            "tool_output_root": scrub_sensitive_egress(
                str(cfg.get("tool_output_root") or resolve_tool_output_root())
            )[0],
            "gdrive_partition_dir": scrub_sensitive_egress(
                str(cfg.get("gdrive_partition_dir") or resolve_gdrive_partition_dir() or "")
            )[0],
            "tier0_local_background": bool(cfg.get("tier0_local_background", tier0_default)),
            "api_key_configured": has_any,
            "free_api_key_configured": has_free,
            "paid_api_key_configured": has_paid,
            "free_api_key_placeholder": "•••••••••••••••• (Free Primary Configured)" if has_free else "Paste unbilled Free-Tier AI Studio API key ($0.00)",
            "api_key_placeholder": "•••••••••••••••• (Paid BYOK Locked Behind HITL)" if has_paid else "Paste Paid Gemini API key (optional • HITL-gated)",
        }

    def save_settings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Persists sanitized settings to `settings.json` and writes Free/Paid keys owner-only to `.env`."""
        if not isinstance(payload, dict):
            return {"saved": False, "error": "Invalid settings payload."}

        existing = self._load_raw_settings()
        for sec_k in list(existing.keys()):
            if sec_k.lower() in self._SECRET_CFG_KEYS:
                existing.pop(sec_k, None)

        raw_model = str(payload.get("llm_engine") or payload.get("model") or existing.get("llm_engine") or DEFAULT_FAST_MODEL)
        clean_model = normalize_model_name(raw_model, fallback=DEFAULT_FAST_MODEL)
        clean_adk = resolve_adk_mode(explicit_mode=str(payload.get("adk_mode") or existing.get("adk_mode") or "adk"))
        raw_pol = str(payload.get("paid_spillover_policy") or existing.get("paid_spillover_policy") or "hitl_per_turn").strip().lower()
        clean_pol = raw_pol if raw_pol in ("hitl_per_turn", "free_only") else "hitl_per_turn"
        clean_out_root = str(payload.get("tool_output_root", existing.get("tool_output_root", "")) or "").strip()
        clean_drive_dir = str(payload.get("gdrive_partition_dir", existing.get("gdrive_partition_dir", "")) or "").strip()
        clean_tier0 = bool(payload.get("tier0_local_background", existing.get("tier0_local_background", True)))

        existing["llm_engine"] = clean_model
        existing["model"] = clean_model
        existing["adk_mode"] = clean_adk
        existing["paid_spillover_policy"] = clean_pol
        existing["tier0_local_background"] = clean_tier0
        if clean_out_root:
            existing["tool_output_root"] = clean_out_root
        if clean_drive_dir or "gdrive_partition_dir" in payload:
            existing["gdrive_partition_dir"] = clean_drive_dir

        settings_file = self._resolve_settings_path()
        os.makedirs(os.path.dirname(settings_file), exist_ok=True)
        atomic_write_json(settings_file, existing, indent=2)

        if self._explicit_settings_path is None:
            os.environ["BUD_ADK_MODE"] = clean_adk
            os.environ["BUD_TIER0_LOCAL_BACKGROUND"] = "1" if clean_tier0 else "0"
            if clean_out_root:
                os.environ["BUD_TOOL_OUTPUT_DIR"] = clean_out_root
            if clean_drive_dir:
                os.environ["BUD_GDRIVE_PARTITION_DIR"] = clean_drive_dir

        env_updates: Dict[str, str] = {}
        raw_free_key = str(payload.get("gemini_free_api_key") or "").strip()
        raw_paid_key = str(payload.get("gemini_paid_api_key") or "").strip()
        raw_legacy_key = str(payload.get("gemini_api_key") or "").strip()
        if raw_free_key:
            env_updates["GEMINI_FREE_API_KEY"] = raw_free_key
        if raw_paid_key:
            env_updates["GEMINI_PAID_API_KEY"] = raw_paid_key
        if raw_legacy_key:
            env_updates["GEMINI_API_KEY"] = raw_legacy_key
        if env_updates:
            self._persist_env_keys(env_updates)

        with self._lock:
            self._engine = None

        sanitized = self.get_settings()
        sanitized["saved"] = True
        return sanitized

    def new_chat(self) -> Dict[str, Any]:
        """Resets active conversation turn memory cleanly."""
        with self._lock:
            self._history.clear()
        return {"cleared": True, "history_turns": 0}

    def new_chat_session(self) -> Dict[str, Any]:
        """Alias for `new_chat()` resetting active conversation turn memory."""
        return self.new_chat()

    @staticmethod
    def format_mobile_drive_sync_pills(payload: Dict[str, Any]) -> Dict[str, Any]:
        """Static bridge helper formatting metric (`GiB`) continuity status pills."""
        return format_mobile_drive_sync_pills(payload)

    def send_directive(
        self,
        prompt: str,
        attachments: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Submits a user prompt (+ optional SEC-02-validated `@filepath` attachments) to `UI_WORKER_POOL`."""
        clean_prompt = str(prompt or "").strip()
        valid_attachments: List[str] = []
        for att in (attachments or []):
            cand = str(att or "").strip().strip("\"' ")
            if not cand:
                continue
            try:
                assert_path_not_secret_or_restricted(cand, mode="read")
            except PermissionError as pe:
                safe_err, _ = scrub_sensitive_egress(str(pe))
                return {"accepted": False, "status": "blocked", "error": safe_err}
            valid_attachments.append(cand)

        if not clean_prompt and not valid_attachments:
            return {"accepted": False, "status": "empty", "error": "Directive cannot be empty."}

        att_prefix = " ".join(f"@{p}" for p in valid_attachments)
        combined_directive = f"{att_prefix} {clean_prompt}".strip() if att_prefix else clean_prompt

        cfg = self.get_settings()
        active_model = str(cfg.get("llm_engine") or DEFAULT_FAST_MODEL)
        adk_mode = str(cfg.get("adk_mode") or "adk")
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        t0 = time.perf_counter()

        with self._lock:
            hist_snapshot = list(self._history[-self._MAX_CHAT_HISTORY :])
            job_rec: Dict[str, Any] = {
                "job_id": job_id,
                "status": "running",
                "stage": f"Routing via {active_model} ({adk_mode})...",
                "model": active_model,
                "adk_mode": adk_mode,
                "result": "",
                "elapsed_ms": 0.0,
            }
            self._jobs[job_id] = job_rec
            while len(self._jobs) > self._MAX_RETAINED_JOBS:
                self._jobs.popitem(last=False)

        def _worker() -> None:
            try:
                if clean_prompt.lower() in ("/doctor", "doctor"):
                    doc_res = self._execute_doctor_sync()
                    reply_txt = str(doc_res.get("markdown") or "Doctor audit completed.")
                elif clean_prompt.lower() in ("/sync", "/mobile-sync"):
                    sync_res = self._execute_mobile_sync_sync()
                    reply_txt = (
                        f"**Mobile & Google Drive Continuity Sync**\n\n"
                        f"- **Reconciled Operations**: `{sync_res.get('reconciled_count', 0)}`\n"
                        f"- **Preserved Local Conflicts**: `{sync_res.get('conflict_preserved_count', 0)}`\n"
                        f"- **Drive Status**: `{sync_res.get('drive_pill', 'Checked')}`\n"
                        f"- **Project Continuity**: `{sync_res.get('project_pill', 'Local WAL Active')}`"
                    )
                else:
                    engine = self._get_or_create_engine(active_model, adk_mode)
                    reply_txt = asyncio.run(engine.execute_directive(combined_directive, history=hist_snapshot))
                    pending_sp = getattr(engine, "_last_pending_spillover", None)
                    if isinstance(pending_sp, dict) and pending_sp.get("spillover_id"):
                        safe_warn, _ = scrub_sensitive_egress(str(reply_txt or ""))
                        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                        with self._lock:
                            job_rec["status"] = "awaiting_paid_hitl"
                            job_rec["stage"] = "Awaiting HITL Approval Before Paid APK"
                            job_rec["result"] = safe_warn
                            job_rec["pending_spillover"] = scrub_sensitive_structure(dict(pending_sp))
                            job_rec["elapsed_ms"] = elapsed_ms
                            snap_hitl = dict(job_rec)
                        self._notify_frontend_job(snap_hitl)
                        return

                safe_reply, _ = scrub_sensitive_egress(str(reply_txt or ""))
                safe_user, _ = scrub_sensitive_egress(combined_directive)
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                with self._lock:
                    self._history.append({"role": "user", "content": safe_user})
                    self._history.append({"role": "model", "content": safe_reply})
                    if len(self._history) > self._MAX_CHAT_HISTORY:
                        self._history = self._history[-self._MAX_CHAT_HISTORY :]
                    job_rec["status"] = "completed"
                    job_rec["stage"] = "Completed"
                    job_rec["result"] = safe_reply
                    job_rec["elapsed_ms"] = elapsed_ms
                    snap = dict(job_rec)
                self._notify_frontend_job(snap)
            except Exception as exc:
                safe_err, _ = scrub_sensitive_egress(str(exc))
                _BRIDGE_LOGGER.warning("WebView directive execution failed (%s): %s", job_id, safe_err)
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                with self._lock:
                    job_rec["status"] = "error"
                    job_rec["stage"] = "Error"
                    job_rec["result"] = f"⚠️ **Directive Execution Error**: {safe_err}"
                    job_rec["elapsed_ms"] = elapsed_ms
                    snap = dict(job_rec)
                self._notify_frontend_job(snap)

        UI_WORKER_POOL.submit(_worker)
        return {"accepted": True, "job_id": job_id, "status": "running", "model": active_model}

    def resolve_paid_spillover(self, spillover_id: str, decision: str = "cancel") -> Dict[str, Any]:
        """Executes the operator's explicit HITL decision (`approve_paid_once`, `use_local_free`, or `cancel`)."""
        clean_sid = str(spillover_id or "").strip().lower()
        clean_dec = str(decision or "cancel").strip().lower()
        cmd_map = {
            "approve_paid_once": f"/approve-paid {clean_sid}".strip(),
            "use_local_free": f"/use-local {clean_sid}".strip(),
            "cancel": f"/stay-free {clean_sid}".strip(),
        }
        hitl_cmd = cmd_map.get(clean_dec)
        if not hitl_cmd:
            return {"accepted": False, "status": "invalid_decision", "error": "Invalid HITL spillover decision."}
        pending_rec = self._quota_gov.peek_pending_spillover(clean_sid)
        orig_prompt = str((pending_rec or {}).get("directive") or "")
        cfg = self.get_settings()
        active_model = str(cfg.get("llm_engine") or DEFAULT_FAST_MODEL)
        adk_mode = str(cfg.get("adk_mode") or "adk")
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        t0 = time.perf_counter()
        with self._lock:
            job_rec: Dict[str, Any] = {
                "job_id": job_id,
                "status": "running",
                "stage": f"Applying HITL choice ({clean_dec})...",
                "model": active_model,
                "adk_mode": adk_mode,
                "result": "",
                "elapsed_ms": 0.0,
            }
            self._jobs[job_id] = job_rec

        def _hitl_worker() -> None:
            try:
                engine = self._get_or_create_engine(active_model, adk_mode)
                out_txt = asyncio.run(engine.execute_directive(hitl_cmd))
                safe_out, _ = scrub_sensitive_egress(str(out_txt or ""))
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                with self._lock:
                    if orig_prompt and clean_dec in ("approve_paid_once", "use_local_free"):
                        self._history.append({"role": "user", "content": scrub_sensitive_egress(orig_prompt)[0]})
                        self._history.append({"role": "model", "content": safe_out})
                        if len(self._history) > self._MAX_CHAT_HISTORY:
                            self._history = self._history[-self._MAX_CHAT_HISTORY :]
                    job_rec["status"] = "completed"
                    job_rec["stage"] = "Completed"
                    job_rec["result"] = safe_out
                    job_rec["elapsed_ms"] = elapsed_ms
                    snap = dict(job_rec)
                self._notify_frontend_job(snap)
            except Exception as exc:
                safe_err, _ = scrub_sensitive_egress(str(exc))
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                with self._lock:
                    job_rec["status"] = "error"
                    job_rec["stage"] = "Error"
                    job_rec["result"] = f"⚠️ **HITL Resolution Error**: {safe_err}"
                    job_rec["elapsed_ms"] = elapsed_ms
                    snap = dict(job_rec)
                self._notify_frontend_job(snap)

        UI_WORKER_POOL.submit(_hitl_worker)
        return {"accepted": True, "job_id": job_id, "status": "running", "decision": clean_dec}

    def poll_job(self, job_id: str) -> Dict[str, Any]:
        """Polls the status and `SEC-05`-scrubbed output of an asynchronous `send_directive` job."""
        clean_id = str(job_id or "").strip()
        with self._lock:
            rec = self._jobs.get(clean_id)
            if rec is None:
                return {"found": False, "job_id": clean_id, "status": "not_found"}
            snap = dict(rec)
        snap["found"] = True
        return scrub_sensitive_structure(snap)

    def _execute_doctor_sync(self) -> Dict[str, Any]:
        t0 = time.perf_counter()
        raw_json = run_bud_genius_doctor(action="json")
        raw_md = run_bud_genius_doctor(action="audit")
        try:
            parsed = json.loads(raw_json)
        except (TypeError, ValueError):
            parsed = {}
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return scrub_sensitive_structure({
            "ok": True,
            "elapsed_ms": elapsed_ms,
            "report": parsed,
            "markdown": scrub_sensitive_egress(str(raw_md or ""))[0],
        })

    def run_doctor(self) -> Dict[str, Any]:
        """Runs `run_bud_genius_doctor()` on `UI_WORKER_POOL` and returns scrubbed metric diagnostics."""
        fut = UI_WORKER_POOL.submit(self._execute_doctor_sync)
        return fut.result(timeout=30.0)

    def _execute_mobile_sync_sync(self) -> Dict[str, Any]:
        t0 = time.perf_counter()
        cfg = self._load_raw_settings()
        part_dir = str(cfg.get("gdrive_partition_dir") or "").strip() or None
        rec = reconcile_pending_mobile_drive_updates(partition_dir=part_dir)
        drv = read_standalone_mobile_drive_state(partition_dir=part_dir)
        part_status = STORAGE_PARTITION_GUARD.get_partition_status_summary(
            partition_dir=part_dir or (resolve_gdrive_partition_dir() or "")
        )

        pills = format_mobile_drive_sync_pills({
            "reconcile": rec,
            "drive_state": drv,
            "drive_partition": part_status,
        })
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return scrub_sensitive_structure({
            "ok": True,
            "mounted": pills["mounted"],
            "elapsed_ms": elapsed_ms,
            "reconciled_count": pills["reconciled_count"],
            "conflict_preserved_count": pills["conflict_preserved_count"],
            "project_pill": pills["project_pill"],
            "drive_pill": pills["drive_pill"],
            "reconcile": rec,
            "drive_state": drv,
            "drive_partition": part_status,
        })

    def trigger_mobile_sync(self) -> Dict[str, Any]:
        """Executes `reconcile_pending_mobile_drive_updates()` on `UI_WORKER_POOL`."""
        fut = UI_WORKER_POOL.submit(self._execute_mobile_sync_sync)
        return fut.result(timeout=20.0)

    def pick_local_file(self) -> str:
        """Opens a native `pywebview` file dialog and validates the selected path via `SEC-02` (`-> str`)."""
        win = self._window
        if win is None:
            return ""
        import webview

        dialog_type = getattr(getattr(webview, "FileDialog", None), "OPEN", None)
        if dialog_type is None:
            dialog_type = getattr(webview, "OPEN_DIALOG", 10)
        chosen = win.create_file_dialog(
            dialog_type,
            directory=resolve_tool_output_root(),
            allow_multiple=False,
        )
        if not chosen:
            return ""
        selected_path = str(chosen[0] if isinstance(chosen, (list, tuple)) else chosen).strip()
        if not selected_path:
            return ""
        assert_path_not_secret_or_restricted(selected_path, mode="read")
        return selected_path
