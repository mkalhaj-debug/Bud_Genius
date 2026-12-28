"""
Bud_Genius 2.0 — Gemini API Cost Governance, 3-Tier Model Pinning, Token-Zero Prefix Locking,
Deterministic Single-Layer Retry Branching & Local SQLite Spend Circuit Breaker (`gemini_cost_router.py`).

Implements Ticket T-06 (`specs/gear_100_of_100_perfection_spec.md`):
  1. Model Pinning & Three-Tier Routing:
     - Removes deprecated `gemini-4-argon` (remapping safely to `gemini-4-hydrogen` so no request
       silently redirects to $4.00/$20.00 `gemini-4-carbon`).
     - Tier 1 (`TIER_1_ROUTINE`): `gemini-3.5-flash-lite` ($0.30 / $2.50 per 1M tokens; $0.03 cached).
     - Tier 2 (`TIER_2_AGENTIC`): `gemini-4-hydrogen` ($1.50 / $7.50) & `gemini-4-neon` ($3.00 / $15.00).
     - Tier 3 (`TIER_3_FRONTIER`): `gemini-4-carbon` ($4.00 / $20.00; $0.20 cached), gated strictly
       behind explicit complexity/escalation triggers.
     - Optional `service_tier="flex"` / Batch options for background non-urgent jobs.
  2. Client & Key Hygiene:
     - Defaults production GA calls to `api_version="v1"` with `HttpRetryOptions(attempts=1)`,
       isolating `v1beta`/`v1alpha` strictly to explicit experimental/preview modalities.
     - Enforces deterministic `GEMINI_API_KEY` -> `GOOGLE_API_KEY` precedence without logging secrets.
     - Enforces `ThinkingLevel.LOW` floor on all Gemini 4 models (never `MINIMAL`).
  3. Token-Zero Prefix Locking & Thought Signature Preservation:
     - Locks static constitutional, Hard-Rail, DEF-03, and operational instructions at byte offset 0;
       places dynamic timestamps, handover context, memory, and skill briefs strictly in the trailing suffix.
     - Deterministically orders core MCP tool declarations for implicit/explicit prefix cache hits.
     - Preserves `Part.thought` and `Part.thought_signature` across multi-step function-calling turns.
     - Attaches `response_schema` / `response_mime_type="application/json"` only when strict JSON is required.
  4. Deterministic Single-Layer Retry & Local Spend Circuit Breaker:
     - `402` (`PAYMENT_REQUIRED`) / `401` / `403`: 0 retries, structured alert, pause background learning.
     - `400` / `404`: 0 retries (`404` marks model unhealthy and steps down).
     - `429` Daily Quota (`PerDay` / `GenerateRequestsPerDay` / `quota_exceeded`): 0 same-model retries,
       long cooldown, immediate failover to lower cost tier.
     - `429` Rate Limit (`RPM` / `TPM` / `PerMinute`) or `503 UNAVAILABLE`: honors `RetryInfo.retryDelay` /
       `Retry-After` + jittered exponential backoff capped strictly at 3 total attempts.
     - `504 DEADLINE_EXCEEDED`: escalates timeout once (`1.5x`) or degrades to faster tier (never blind retries).
     - Tracks estimated token usage and USD spend per model/day in SQLite (`gemini_spend_ledger`), warning at
       soft budget and throttling non-essential background jobs when the circuit breaker trips.
"""

from __future__ import annotations

import asyncio
import datetime
import os
import random
import re
import socket
import threading
import time
import urllib.request
import uuid
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    genai = None  # type: ignore
    types = None  # type: ignore
    GENAI_AVAILABLE = False

try:
    from .model_router import (
        DEFAULT_FAST_MODEL,
        get_cached_genai_client,
        is_model_unhealthy,
        mark_model_unhealthy,
        normalize_model_name,
    )
    from .runtime_security_shields import get_budgenius_logger
    from .sqlite_state_store import SQLITE_STATE_STORE, SQLiteStateStore
    from .untrusted_ingress_guard import UNTRUSTED_DATA_SYSTEM_INVARIANT
except ImportError:
    from model_router import (  # type: ignore
        DEFAULT_FAST_MODEL,
        get_cached_genai_client,
        is_model_unhealthy,
        mark_model_unhealthy,
        normalize_model_name,
    )
    from runtime_security_shields import get_budgenius_logger  # type: ignore
    from sqlite_state_store import SQLITE_STATE_STORE, SQLiteStateStore  # type: ignore
    from untrusted_ingress_guard import UNTRUSTED_DATA_SYSTEM_INVARIANT  # type: ignore

_COST_LOGGER = get_budgenius_logger("gemini_cost_router")

# ==============================================================================
# 1. Explicit Model Pinning & Four-Tier Pricing Table (Tier 0 Local + Tiers 1..3 Cloud)
# ==============================================================================

TIER_0_LOCAL_FREE = "tier_0_local_free"
TIER_1_ROUTINE = "tier_1_routine"
TIER_2_AGENTIC = "tier_2_agentic"
TIER_3_FRONTIER = "tier_3_frontier"

TIER_1_ROUTINE_MODEL = "gemini-3.5-flash-lite"
TIER_2_AGENTIC_MODELS: Tuple[str, ...] = ("gemini-helium", "gemini-4-hydrogen", "gemini-4-neon")
TIER_3_FRONTIER_MODEL = "gemini-4-carbon"

GEMINI_4_CACHE_WRITE_FEE_MULTIPLIER: float = 1.25
GEMINI_4_CACHE_WRITE_FEE_EFFECTIVE_DATE: str = "2027-01-12"

DEPRECATED_REDIRECT_MODELS = frozenset({"gemini-4-argon", "argon", "models/gemini-4-argon"})

# Pricing in USD per 1,000,000 tokens (input, output/thinking, cached input, cache-write fee multiplier)
MODEL_PRICING_PER_1M_USD: Dict[str, Dict[str, Any]] = {
    "gemini-3.5-flash-lite": {
        "tier": TIER_1_ROUTINE,
        "input_usd": 0.30,
        "output_usd": 2.50,
        "cached_input_usd": 0.03,
        "cache_write_multiplier": 1.0,
    },
    "gemini-helium": {
        "tier": TIER_2_AGENTIC,
        "input_usd": 0.75,
        "output_usd": 4.50,
        "cached_input_usd": 0.075,
        "cache_write_multiplier": GEMINI_4_CACHE_WRITE_FEE_MULTIPLIER,
    },
    "gemini-4-hydrogen": {
        "tier": TIER_2_AGENTIC,
        "input_usd": 1.50,
        "output_usd": 7.50,
        "cached_input_usd": 0.15,
        "cache_write_multiplier": GEMINI_4_CACHE_WRITE_FEE_MULTIPLIER,
    },
    "gemini-4-neon": {
        "tier": TIER_2_AGENTIC,
        "input_usd": 3.00,
        "output_usd": 15.00,
        "cached_input_usd": 0.30,
        "cache_write_multiplier": GEMINI_4_CACHE_WRITE_FEE_MULTIPLIER,
    },
    "gemini-4-carbon": {
        "tier": TIER_3_FRONTIER,
        "input_usd": 4.00,
        "output_usd": 20.00,
        "cached_input_usd": 0.20,  # 95% prefix cache discount
        "cache_write_multiplier": GEMINI_4_CACHE_WRITE_FEE_MULTIPLIER,
    },
    "gemma-4-26b-a4b-it": {
        "tier": TIER_1_ROUTINE,
        "input_usd": 0.10,
        "output_usd": 0.40,
        "cached_input_usd": 0.01,
        "cache_write_multiplier": 1.0,
    },
    "gemma-4-31b-it": {
        "tier": TIER_1_ROUTINE,
        "input_usd": 0.12,
        "output_usd": 0.45,
        "cached_input_usd": 0.01,
        "cache_write_multiplier": 1.0,
    },
}

_FRONTIER_ESCALATION_RE = re.compile(
    r"\b(?:formal\s+proof|mathematical\s+proof|theorem\s+proof|cryptographic\s+proof|"
    r"frontier\s+architecture|principal\s+architecture\s+proof|escalate_frontier|"
    r"tier[\s_\-]*3\s+frontier|deep\s+formal\s+derivation)\b",
    re.IGNORECASE,
)

_ROUTINE_LIGHT_RE = re.compile(
    r"^\s*(?:format|reformat|classify|extract\s+json|parse\s+fields|translate|"
    r"convert\s+to\s+(?:json|csv|iso)|sqlite\s+query|ping|hello|hi\b|thanks|thank\s+you|"
    r"what\s+time|summarize\s+in\s+one\s+sentence)\b",
    re.IGNORECASE,
)

_AGENTIC_COMPLEX_RE = re.compile(
    r"\b(?:debug|architect|refactor|audit|optimize|implement|synthesize|simulate|"
    r"cad|freecad|inkscape|sandbox|python|research|analyze|analyse|investigate|"
    r"workflow|multi[\-\s]?step|compare|design|security|threat\s+model)\b",
    re.IGNORECASE,
)

_EXPERIMENTAL_API_MARKERS: Tuple[str, ...] = (
    "-preview",
    "-exp",
    "experimental",
    "interactions",
    "live",
    "veo",
    "lyria",
    "imagen",
    "transcribe",
    "native-audio",
)

# ==============================================================================
# 2. Token-Zero Static Constitutional & Operational Prefix
# ==============================================================================

STATIC_OPERATIONAL_MANDATES = (
    "You are Bud_Genius, an autonomous multi-agent reasoning assistant on MK-PC powered strictly by Google Gemini "
    "and backed by local WAL SQLite + 500 GB Google Drive Memory Shards (SHARD-01..05) and SIP-10 Shards.\n\n"
    "Operational Mandates:\n"
    "1. Deliver direct, doctoral-level answers tailored to written and verbal inquiries.\n"
    "2. Enforce 'DO NOT SHOW YOUR WORK': never output internal state tags or sub-agent logs.\n"
    "3. Call the provided MCP tools whenever reading files, running Python/CAD/Inkscape/PDF generation, web grounding, "
    "or trading is needed; never claim an unverified file was created.\n"
    "4. Call `query_gemini_skills` if you need to inspect additional skills beyond the Top-18 mounted tools.\n"
    "5. Format text for crisp plain-text/Unicode readability: NEVER emit raw LaTeX ($...$, \\(...\\), \\text{...}, "
    "_{...}, ^{...}); write direct Unicode sub/superscripts and symbols (e.g., CO₂, CH₄, H₂O, 10⁻⁷ Pa, 1 km², -50 °C, "
    "~100 km, ×, ≈, ≤, ≥, →, •OH), and prefer structured bulleted lists over wide multi-column pipe tables."
)

STATIC_CONSTITUTIONAL_SYSTEM_PREFIX = (
    f"{STATIC_OPERATIONAL_MANDATES}\n\n{UNTRUSTED_DATA_SYSTEM_INVARIANT}"
)

DYNAMIC_CONTEXT_DELIMITER = "--- DYNAMIC TURN CONTEXT (APPEND-ONLY SUFFIX) ---"
IMPLICIT_PREFIX_CACHE_MIN_TOKENS = 4096

_CORE_STABLE_TOOL_NAMES = frozenset({
    "query_gemini_skills",
    "read_local_file",
    "list_local_directory",
    "search_local_files",
    "search_google_web",
    "web_search_gemini_grounded",
    "run_local_python_sandbox",
    "get_system_info",
})


def should_route_tier0_local_ollama(
    is_background: bool,
    has_tools: bool = False,
    requires_grounding: bool = False,
    explicit_model_selected: bool = False,
) -> bool:
    """Returns True when a non-critical background turn qualifies for Tier-0 `$0.00` local Ollama execution."""
    env_flag = os.environ.get("BUD_TIER0_LOCAL_BACKGROUND", "1").strip().lower()
    if env_flag in ("0", "false", "no", "off", "disabled"):
        return False
    return bool(
        is_background
        and not has_tools
        and not requires_grounding
        and not explicit_model_selected
    )


def is_local_ollama_available(timeout: float = 0.25) -> bool:
    """Fast proxy-bypassed loopback TCP + `/api/tags` reachability probe for local Ollama (`127.0.0.1:11434`)."""
    eff_timeout = max(0.05, float(timeout))
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=eff_timeout):
            pass
    except OSError:
        return False
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request("http://127.0.0.1:11434/api/tags", method="GET")
        with opener.open(req, timeout=eff_timeout) as resp:
            return 200 <= int(getattr(resp, "status", 200)) < 300
    except Exception:
        return False


def sanitize_pinned_model_id(model_id: Optional[str], fallback: str = DEFAULT_FAST_MODEL) -> str:
    """Normalizes model names and strictly prevents deprecated `gemini-4-argon` from reaching upstream."""
    raw = (model_id or "").strip()
    if not raw:
        return fallback
    low = raw.lower()
    if low.startswith("models/"):
        low = low[len("models/"):].strip()
    if low in DEPRECATED_REDIRECT_MODELS:
        return "gemini-4-hydrogen"
    norm = normalize_model_name(low, fallback=fallback)
    if norm in DEPRECATED_REDIRECT_MODELS:
        return "gemini-4-hydrogen"
    return norm


def classify_directive_cost_tier(
    objective: str,
    *,
    requested_model: str = "",
    model_explicitly_selected: bool = False,
    escalate_frontier: bool = False,
    is_background: bool = False,
    depth: int = 0,
) -> str:
    """Assigns a directive to Tier 1 (`gemini-3.5-flash-lite`, depth-0 default),
    Tier 2 (`gemini-helium`/`gemini-4-hydrogen`/`neon`), or strictly gated Tier 3 (`gemini-4-carbon`)."""
    raw_req = (requested_model or "").strip().lower()
    if raw_req.startswith("models/"):
        raw_req = raw_req[len("models/"):].strip()

    # Never allow deprecated `gemini-4-argon` to auto-escalate to Tier 3 (`gemini-4-carbon`)
    if raw_req in DEPRECATED_REDIRECT_MODELS:
        raw_req = "gemini-4-hydrogen"
    else:
        raw_req = normalize_model_name(raw_req, fallback="") if raw_req else ""

    if is_background and not escalate_frontier:
        return TIER_1_ROUTINE

    clean_obj = (objective or "").strip()
    if escalate_frontier or (model_explicitly_selected and raw_req == TIER_3_FRONTIER_MODEL) or (
        not is_background and bool(_FRONTIER_ESCALATION_RE.search(clean_obj))
    ):
        return TIER_3_FRONTIER

    if model_explicitly_selected and raw_req == TIER_1_ROUTINE_MODEL:
        return TIER_1_ROUTINE

    if model_explicitly_selected and raw_req in TIER_2_AGENTIC_MODELS:
        return TIER_2_AGENTIC

    if int(depth or 0) > 0 or (
        bool(_AGENTIC_COMPLEX_RE.search(clean_obj))
        and not (len(clean_obj) <= 140 and bool(_ROUTINE_LIGHT_RE.search(clean_obj)))
    ):
        return TIER_2_AGENTIC

    # Depth-0 default remains `gemini-3.5-flash-lite` ($0.30 / $2.50, no cache-write penalty)
    return TIER_1_ROUTINE


def select_tiered_models_for_directive(
    objective: str,
    *,
    primary_model: Optional[str] = None,
    model_explicitly_selected: bool = False,
    escalate_frontier: bool = False,
    is_background: bool = False,
    depth: int = 0,
    spend_breaker: Optional["GeminiSpendCircuitBreaker"] = None,
) -> Tuple[str, List[str], Dict[str, Any]]:
    """Returns `(effective_tier, ordered_candidate_models, governance_meta)` with `gemini-4-argon` stripped,
    `gemini-3.8-flash` swapped to `gemini-helium`, `gemini-4-carbon` gated behind Tier 3, and spend downgrades applied."""
    breaker = spend_breaker or GEMINI_SPEND_BREAKER
    clean_primary = sanitize_pinned_model_id(primary_model, fallback=DEFAULT_FAST_MODEL)
    raw_lower = (primary_model or "").strip().lower()
    was_argon = raw_lower in DEPRECATED_REDIRECT_MODELS

    tier = classify_directive_cost_tier(
        objective,
        requested_model="gemini-4-hydrogen" if was_argon else clean_primary,
        model_explicitly_selected=(model_explicitly_selected or was_argon),
        escalate_frontier=escalate_frontier,
        is_background=is_background,
        depth=depth,
    )

    pre_check = breaker.check_pre_call_allowance(
        TIER_3_FRONTIER_MODEL if tier == TIER_3_FRONTIER else (
            TIER_1_ROUTINE_MODEL if tier == TIER_1_ROUTINE else clean_primary
        ),
        is_background=is_background,
    )
    if not pre_check["allowed"]:
        return tier, [], pre_check

    if pre_check.get("force_tier_1"):
        tier = TIER_1_ROUTINE
    elif pre_check.get("downgrade_tier_3") and tier == TIER_3_FRONTIER:
        tier = TIER_2_AGENTIC

    if tier == TIER_1_ROUTINE:
        ordered_pool = [TIER_1_ROUTINE_MODEL, "gemini-helium", "gemini-4-hydrogen"]
    elif tier == TIER_3_FRONTIER:
        ordered_pool = [TIER_3_FRONTIER_MODEL, "gemini-4-neon", "gemini-helium", "gemini-4-hydrogen", TIER_1_ROUTINE_MODEL]
    else:
        lead = clean_primary if clean_primary in ("gemini-helium", "gemini-4-hydrogen", "gemini-4-neon") else "gemini-4-hydrogen"
        ordered_pool = [lead, "gemini-helium", "gemini-4-hydrogen", "gemini-4-neon", TIER_1_ROUTINE_MODEL]

    deduped: List[str] = []
    for cand in ordered_pool:
        sc = sanitize_pinned_model_id(cand, fallback="")
        if sc and sc not in DEPRECATED_REDIRECT_MODELS and sc not in deduped:
            if tier != TIER_3_FRONTIER and sc == TIER_3_FRONTIER_MODEL:
                continue
            deduped.append(sc)

    healthy = [m for m in deduped if not is_model_unhealthy(m)]
    if not healthy:
        healthy = [TIER_1_ROUTINE_MODEL, "gemini-4-hydrogen"] if tier == TIER_1_ROUTINE else ["gemini-4-hydrogen", TIER_1_ROUTINE_MODEL]

    meta = dict(pre_check)
    meta["tier"] = tier
    meta["argon_redirect_prevented"] = was_argon
    return tier, healthy, meta


def build_background_flex_or_batch_options(
    *,
    is_background: bool = False,
    use_flex_tier: Optional[bool] = None,
) -> Dict[str, Any]:
    """Builds optional `GenerateContentConfig` kwargs (`service_tier='flex'`) for non-urgent background jobs
    when explicitly enabled, leaving standard interactive AI Studio calls unaltered."""
    env_flex = os.environ.get("BUD_GEMINI_BACKGROUND_FLEX", "").strip().lower() in ("1", "true", "yes", "on")
    want_flex = env_flex if use_flex_tier is None else bool(use_flex_tier)
    if is_background and want_flex:
        return {"service_tier": "flex"}
    return {}


# ==============================================================================
# 3. Client & Key Hygiene (`v1` GA Default, Key Precedence, Gemini 4 Thinking Floor)
# ==============================================================================


def resolve_deterministic_gemini_api_key(
    appdata_dir: Optional[str] = None,
    workspace_root: Optional[str] = None,
    settings_reader: Optional[Callable[[str], Dict[str, Any]]] = None,
) -> Optional[str]:
    """Deterministically resolves `GEMINI_API_KEY` first, then `GOOGLE_API_KEY`, then `settings.json`,
    then `.env` files (`GEMINI_API_KEY` strictly winning over `GOOGLE_API_KEY` inside `.env`), never logging keys."""
    placeholders = ("your_gemini_api_key", "your_api_key", "changeme", "placeholder", "insert_key")

    def _valid(candidate: Optional[str]) -> Optional[str]:
        val = (candidate or "").strip().strip("\"'")
        if val and not any(p in val.lower() for p in placeholders):
            return val
        return None

    for env_k in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        hit = _valid(os.environ.get(env_k))
        if hit:
            return hit

    if appdata_dir:
        cfg_path = os.path.join(appdata_dir, "settings.json")
        if os.path.isfile(cfg_path) and callable(settings_reader):
            try:
                cfg = settings_reader(cfg_path)
                if isinstance(cfg, dict):
                    hit = _valid(str(cfg.get("gemini_api_key") or cfg.get("api_key") or ""))
                    if hit:
                        return hit
            except Exception:
                pass

    env_paths: List[str] = []
    if appdata_dir:
        env_paths.append(os.path.join(appdata_dir, ".env"))
    if workspace_root:
        env_paths.append(os.path.join(workspace_root, ".env"))

    for env_fp in env_paths:
        if os.path.isfile(env_fp):
            parsed_vars: Dict[str, str] = {}
            try:
                with open(env_fp, "r", encoding="utf-8", errors="ignore") as fh:
                    for raw_ln in fh:
                        ln = raw_ln.strip()
                        if not ln or ln.startswith("#") or "=" not in ln:
                            continue
                        k_name, k_raw = ln.split("=", 1)
                        k_clean = k_name.strip()
                        if k_clean in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
                            v_clean = _valid(k_raw)
                            if v_clean:
                                parsed_vars[k_clean] = v_clean
            except OSError:
                continue
            hit = parsed_vars.get("GEMINI_API_KEY") or parsed_vars.get("GOOGLE_API_KEY")
            if hit:
                return hit

    return None


def resolve_production_api_version(model_id: str = "", *, experimental: bool = False) -> str:
    """Pins standard GA production requests to `v1`, isolating `v1beta` strictly to explicit experimental modalities."""
    if experimental:
        return "v1beta"
    low = (model_id or "").strip().lower()
    if any(marker in low for marker in _EXPERIMENTAL_API_MARKERS):
        return "v1beta"
    return "v1"


def create_governed_genai_client(
    api_key: Optional[str],
    *,
    model_id: str = "",
    timeout_ms: int = 18000,
    experimental: bool = False,
    api_version_override: Optional[str] = None,
) -> Optional[Any]:
    """Returns a cached GenAI client with SDK retries locked to `attempts=1` (eliminating double-retry amplification)
    and production `api_version='v1'` by default."""
    ver = api_version_override or resolve_production_api_version(model_id, experimental=experimental)
    return get_cached_genai_client(
        api_key=api_key,
        timeout_ms=timeout_ms,
        max_attempts=1,
        api_version=ver,
    )


def validate_gemini4_thinking_config(model_id: str, thinking_cfg: Any) -> Any:
    """Guarantees `ThinkingLevel.MINIMAL` or `thinking_budget` is NEVER sent to any Gemini 4 / Helium model."""
    if thinking_cfg is None:
        return thinking_cfg
    norm = sanitize_pinned_model_id(model_id, fallback="").lower()
    if not (norm.startswith("gemini-4") or norm == "gemini-helium"):
        return thinking_cfg
    if isinstance(thinking_cfg, str):
        return "LOW" if "MINIMAL" in thinking_cfg.strip().upper() else thinking_cfg
    if not GENAI_AVAILABLE or types is None:
        return thinking_cfg

    lvl = getattr(thinking_cfg, "thinking_level", None)
    budget = getattr(thinking_cfg, "thinking_budget", None)
    lvl_str = str(lvl or "").upper()
    if "MINIMAL" in lvl_str or budget is not None:
        if hasattr(types, "ThinkingConfig") and hasattr(types, "ThinkingLevel"):
            return types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
        return None
    return thinking_cfg


# ==============================================================================
# 4. Token-Zero Prefix Locking, Tool Cache Stabilization & Thought Signatures
# ==============================================================================


def build_prefix_locked_system_instruction(
    static_mandates: str = "",
    dynamic_turn_context: str = "",
) -> str:
    """Assembles `system_instruction` with immutable constitutional + DEF-03 mandates locked at byte offset 0,
    appending all dynamic turn context (timestamps, handover, workspace memory, skill briefs) strictly at the end."""
    base_static = (static_mandates or STATIC_OPERATIONAL_MANDATES).strip()
    if "SECURITY INVARIANT (DEF-03 UNTRUSTED DATA BOUNDARY)" not in base_static:
        locked_prefix = f"{base_static}\n\n{UNTRUSTED_DATA_SYSTEM_INVARIANT}"
    else:
        locked_prefix = base_static

    dyn = (dynamic_turn_context or "").strip()
    if not dyn:
        return locked_prefix
    return f"{locked_prefix}\n\n{DYNAMIC_CONTEXT_DELIMITER}\n{dyn}"


def estimate_implicit_cache_eligibility(system_instruction: str, tools_count: int = 0) -> Dict[str, Any]:
    """Estimates Token-Zero static prefix size against Gemini's `>= 4,096`-token implicit prefix-cache threshold (`B-07`)."""
    raw = str(system_instruction or "")
    split_idx = raw.find(DYNAMIC_CONTEXT_DELIMITER)
    static_part = raw[:split_idx].rstrip() if split_idx != -1 else raw
    est_static_tokens = (len(static_part) // 4) + (max(0, int(tools_count)) * 185)
    return {
        "static_prefix_chars": len(static_part),
        "estimated_static_prefix_tokens": est_static_tokens,
        "implicit_cache_min_tokens": IMPLICIT_PREFIX_CACHE_MIN_TOKENS,
        "eligible_for_implicit_prefix_cache": est_static_tokens >= IMPLICIT_PREFIX_CACHE_MIN_TOKENS,
        "token_zero_locked": raw.startswith(STATIC_OPERATIONAL_MANDATES[:64]),
    }


def stabilize_tool_declarations_for_cache(tools_seq: Optional[Sequence[Any]]) -> List[Any]:
    """Deterministically orders core always-on tools at the prefix of the tool list followed by sorted
    turn-specific tools so repeated turns maximize Gemini prefix cache hits."""
    if not tools_seq:
        return []
    core_bucket: List[Tuple[str, Any]] = []
    dyn_bucket: List[Tuple[str, Any]] = []
    seen: set[str] = set()
    for fn in tools_seq:
        name = str(getattr(fn, "__name__", "") or repr(fn))
        if name in seen:
            continue
        seen.add(name)
        if name in _CORE_STABLE_TOOL_NAMES:
            core_bucket.append((name, fn))
        else:
            dyn_bucket.append((name, fn))
    core_bucket.sort(key=lambda pair: pair[0])
    dyn_bucket.sort(key=lambda pair: pair[0])
    return [fn for _, fn in core_bucket] + [fn for _, fn in dyn_bucket]


def extract_thought_and_call_parts(response_or_content: Any) -> List[Any]:
    """Extracts model `Part` objects preserving `thought`, `thought_signature`, and `function_call` in order."""
    parts: List[Any] = []
    if response_or_content is None:
        return parts
    if hasattr(response_or_content, "candidates") and getattr(response_or_content, "candidates", None):
        cand0 = response_or_content.candidates[0]
        content = getattr(cand0, "content", None)
        raw_parts = getattr(content, "parts", None) or []
    else:
        raw_parts = getattr(response_or_content, "parts", None) or []

    for p in raw_parts:
        if (
            getattr(p, "thought", None)
            or getattr(p, "thought_signature", None)
            or getattr(p, "function_call", None)
            or getattr(p, "text", None)
        ):
            parts.append(p)
    return parts


def preserve_thought_signatures_in_history(history_contents: Optional[Sequence[Any]]) -> List[Any]:
    """Normalizes/filters multi-turn history without ever stripping `thought` or `thought_signature` parts."""
    if not history_contents:
        return []
    preserved: List[Any] = []
    for item in history_contents:
        if isinstance(item, dict):
            preserved.append(dict(item))
            continue
        raw_parts = getattr(item, "parts", None)
        if raw_parts is None:
            preserved.append(item)
            continue
        kept_parts = [
            p
            for p in raw_parts
            if (
                getattr(p, "thought", None) is not None
                or getattr(p, "thought_signature", None) is not None
                or getattr(p, "function_call", None) is not None
                or getattr(p, "function_response", None) is not None
                or getattr(p, "text", None) is not None
                or getattr(p, "inline_data", None) is not None
                or getattr(p, "file_data", None) is not None
            )
        ]
        if GENAI_AVAILABLE and types is not None and hasattr(types, "Content") and hasattr(item, "role"):
            preserved.append(types.Content(role=getattr(item, "role", "user"), parts=kept_parts))
        else:
            preserved.append(item)
    return preserved


def apply_strict_json_schema_if_required(
    config_kwargs: Dict[str, Any],
    response_schema: Any = None,
) -> Dict[str, Any]:
    """Attaches `response_mime_type='application/json'` and `response_schema` ONLY when strict structured
    output is explicitly required downstream, avoiding unnecessary schema token bloat on free-form replies."""
    out = dict(config_kwargs)
    if response_schema is not None:
        out["response_mime_type"] = "application/json"
        out["response_schema"] = response_schema
    return out


_ONE_OFF_FILE_EXT_RE = re.compile(
    r"(?:@|\b[\w./\\:-]+\.)(?:csv|tsv|pdf|xlsx|xls|jsonl|parquet|ofx|qfx|docx|pptx|log)\b",
    re.IGNORECASE,
)
_ONE_OFF_INGEST_HEADER_RE = re.compile(
    r"\[(?:PDF Document|Document|Presentation|File):\s*[^\]]+\]",
    re.IGNORECASE,
)
_ONE_OFF_INGEST_TASK_RE = re.compile(
    r"\b(?:subscriptions\.csv|single[\-\s]?pass|one[\-\s]?off|classify|classification|categorize|"
    r"pdf\s+audit|audit\s+pdf|invoice\s+audit|bank\s+statement|statement\s+audit|parse\s+csv|ingest)\b",
    re.IGNORECASE,
)
_MULTI_TURN_REUSE_RE = re.compile(
    r"\b(?:multi[\-\s]?turn\s+cache|keep\s+cached|cache\s+for\s+future\s+turns|reuse\s+across\s+turns)\b",
    re.IGNORECASE,
)


def _is_gemini4_cache_fee_model(model_id: str) -> bool:
    norm = sanitize_pinned_model_id(model_id, fallback="").lower()
    return norm.startswith("gemini-4") or norm == "gemini-helium"


def is_after_january_12_cache_fee_cutoff(as_of_date: Optional[str] = None) -> bool:
    """Returns True when `as_of_date` (or UTC today) is on/after the January 12 Gemini 4 cache-write fee cutoff."""
    cutoff_raw = (os.environ.get("BUD_GEMINI4_CACHE_FEE_EFFECTIVE_DATE") or GEMINI_4_CACHE_WRITE_FEE_EFFECTIVE_DATE).strip()
    try:
        cutoff_dt = datetime.date.fromisoformat(cutoff_raw[:10])
    except ValueError:
        cutoff_dt = datetime.date(2027, 1, 12)
    if as_of_date:
        try:
            probe_dt = datetime.date.fromisoformat(str(as_of_date).strip()[:10])
        except ValueError:
            probe_dt = datetime.datetime.now(datetime.timezone.utc).date()
    else:
        probe_dt = datetime.datetime.now(datetime.timezone.utc).date()
    return probe_dt >= cutoff_dt


def detect_one_off_file_ingestion(
    prompt: str,
    *,
    filepath: str = "",
    attachments: Optional[Sequence[str]] = None,
    logic_anchor: Optional[Dict[str, Any]] = None,
) -> bool:
    """Detects one-off single-pass file ingestions (e.g., `subscriptions.csv` classification or PDF audits)."""
    anc = logic_anchor if isinstance(logic_anchor, dict) else {}
    if anc.get("enable_file_caching") is True or anc.get("multi_turn_cache") is True:
        return False
    if any(bool(anc.get(k)) for k in ("one_off_ingestion", "disable_caching", "single_pass_audit")):
        return True
    txt = str(prompt or "")
    if _MULTI_TURN_REUSE_RE.search(txt):
        return False
    has_att = bool(filepath and str(filepath).strip()) or bool(attachments and any(str(a).strip() for a in attachments))
    if has_att:
        return True
    if _ONE_OFF_FILE_EXT_RE.search(txt) or _ONE_OFF_INGEST_HEADER_RE.search(txt):
        return True
    if "subscriptions.csv" in txt.lower() or ("single-pass" in txt.lower() and _ONE_OFF_INGEST_TASK_RE.search(txt)):
        return True
    return False


def evaluate_one_off_ingestion_cache_policy(
    prompt: str,
    *,
    model_id: str,
    is_paid_key: bool = False,
    system_instruction: str = "",
    tools_count: int = 0,
    estimated_tokens: Optional[int] = None,
    filepath: str = "",
    attachments: Optional[Sequence[str]] = None,
    logic_anchor: Optional[Dict[str, Any]] = None,
    as_of_date: Optional[str] = None,
    strict_date_gate: bool = False,
) -> Dict[str, Any]:
    """Disables context caching on one-off file ingestions (> 4,096 tokens) routed to Gemini 4 / Helium paid keys,
    preventing the 1.25× cache-write fee on single-pass CSV/PDF workloads while keeping depth-0 `gemini-3.5-flash-lite`
    and multi-turn prefix caching untouched."""
    norm_model = sanitize_pinned_model_id(model_id, fallback=DEFAULT_FAST_MODEL)
    is_g4_paid_target = bool(is_paid_key) and _is_gemini4_cache_fee_model(norm_model)
    one_off = detect_one_off_file_ingestion(
        prompt,
        filepath=filepath,
        attachments=attachments,
        logic_anchor=logic_anchor,
    )
    if estimated_tokens is not None:
        est_tok = max(0, int(estimated_tokens))
    else:
        est_tok = ((len(str(system_instruction or "")) + len(str(prompt or ""))) // 4) + (max(0, int(tools_count)) * 185)

    over_threshold = est_tok > IMPLICIT_PREFIX_CACHE_MIN_TOKENS
    after_jan_12 = is_after_january_12_cache_fee_cutoff(as_of_date)
    date_qualifies = after_jan_12 if strict_date_gate else True
    disable = bool(is_g4_paid_target and one_off and over_threshold and date_qualifies)

    return {
        "disable_caching": disable,
        "model_id": norm_model,
        "is_gemini_4_family": _is_gemini4_cache_fee_model(norm_model),
        "is_paid_key": bool(is_paid_key),
        "is_one_off_file_ingestion": one_off,
        "estimated_tokens": est_tok,
        "min_cache_tokens": IMPLICIT_PREFIX_CACHE_MIN_TOKENS,
        "over_4096_tokens": over_threshold,
        "after_january_12": after_jan_12,
        "write_fee_multiplier_avoided": GEMINI_4_CACHE_WRITE_FEE_MULTIPLIER if disable else 1.0,
        "nonce": uuid.uuid4().hex[:12] if disable else "",
        "reason": (
            "Disabled caching for one-off >4,096-token file ingestion on Gemini 4 paid route (avoids 1.25x cache-write fee)."
            if disable
            else "Standard caching policy active."
        ),
    }


def apply_one_off_cache_bypass_to_config(
    config_kwargs: Dict[str, Any],
    policy: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Strips `cached_content`, injects `Cache-Control: no-store` HTTP headers, and prepends a byte-0 ephemeral
    nonce to `system_instruction` so Google's >=4,096-token implicit prefix cacher never writes a one-off cache."""
    out = dict(config_kwargs or {})
    if not isinstance(policy, dict) or not policy.get("disable_caching"):
        return out
    out.pop("cached_content", None)
    nonce = str(policy.get("nonce") or uuid.uuid4().hex[:12])
    sys_inst = str(out.get("system_instruction") or "").strip()
    prefix_tag = f"[ONE-OFF-UNCACHED-INGESTION id={nonce}]"
    out["system_instruction"] = f"{prefix_tag}\n{sys_inst}" if sys_inst else prefix_tag

    no_store_headers = {
        "Cache-Control": "no-cache, no-store",
        "X-BudGenius-Cache-Policy": "bypass-one-off-gemini4-paid",
    }
    existing_http = out.get("http_options")
    if GENAI_AVAILABLE and types is not None and hasattr(types, "HttpOptions"):
        try:
            merged_hdrs: Dict[str, str] = {}
            if existing_http is not None:
                prev_h = getattr(existing_http, "headers", None) or (
                    existing_http.get("headers") if isinstance(existing_http, dict) else None
                )
                if isinstance(prev_h, dict):
                    merged_hdrs.update(prev_h)
            merged_hdrs.update(no_store_headers)
            out["http_options"] = types.HttpOptions(headers=merged_hdrs)
            return out
        except Exception:
            pass
    out["http_options"] = {"headers": no_store_headers}
    return out


# ==============================================================================
# 5. Deterministic Single-Layer Retry Branching (`402`/`401`/`403`/`429`/`503`/`504`)
# ==============================================================================

_RETRY_DELAY_SEC_RE = re.compile(
    r"(?:retrydelay['\"\s:=]+|retry[\-\s_]*after['\"\s:=]+|retry\s+in\s+)([0-9]+(?:\.[0-9]+)?)\s*s?",
    re.IGNORECASE,
)
_RETRY_DELAY_MS_RE = re.compile(
    r"(?:retrydelay['\"\s:=]+|retry\s+in\s+)([0-9]+)\s*ms\b",
    re.IGNORECASE,
)
_PER_DAY_QUOTA_RE = re.compile(
    r"(?:per[_\-\s]?day|requestsperday|tokensperday|generaterequestsperday|"
    r"daily\s+quota|daily\s+limit|quota_exceeded_per_day|free_tier_requests_per_day)",
    re.IGNORECASE,
)
_QUANTITY_NOISE_RE = re.compile(
    r"\b(?:400|401|402|403|404|429|500|502|503|504)\s*"
    r"(?:chars?|characters?|tokens?|bytes?|words?|items?|lines?|rows?|entries|mb|kb|gb|ms|sec|seconds?|minutes?)\b",
    re.IGNORECASE,
)


def _extract_http_code(err: Any) -> Optional[int]:
    for attr in ("code", "status_code", "http_status"):
        val = getattr(err, attr, None)
        if isinstance(val, int):
            return val
        if isinstance(val, str) and val.strip().isdigit():
            return int(val.strip())
    scrubbed = _QUANTITY_NOISE_RE.sub(" ", str(err or ""))
    m = re.search(r"\b(400|401|402|403|404|429|500|502|503|504)\b", scrubbed)
    return int(m.group(1)) if m else None


def parse_retry_delay_seconds(err: Any) -> Optional[float]:
    """Extracts upstream `RetryInfo.retryDelay` or HTTP `Retry-After` seconds from a Gemini API error."""
    # 1. Structured headers / response headers if exposed on SDK exception
    resp = getattr(err, "response", None)
    headers = getattr(resp, "headers", None) or getattr(err, "headers", None)
    if isinstance(headers, dict) or hasattr(headers, "get"):
        ra = headers.get("Retry-After") or headers.get("retry-after")
        if ra is not None:
            try:
                return max(0.05, min(60.0, float(str(ra).strip().rstrip("s"))))
            except ValueError:
                pass

    # 2. Structured `details` list (`google.rpc.RetryInfo`)
    details = getattr(err, "details", None)
    raw_blob = f"{err!s} {details!r}" if details is not None else str(err or "")

    m_ms = _RETRY_DELAY_MS_RE.search(raw_blob)
    if m_ms:
        return max(0.05, min(60.0, float(m_ms.group(1)) / 1000.0))

    m_sec = _RETRY_DELAY_SEC_RE.search(raw_blob)
    if m_sec:
        return max(0.05, min(60.0, float(m_sec.group(1))))
    return None


def set_background_learning_paused(
    paused: bool,
    *,
    reason: str = "",
    store: Optional[SQLiteStateStore] = None,
) -> Dict[str, Any]:
    """Persists a background-daemon pause state in SQLite (`cost_governance.background_learning_paused`)
    so `402`/`401`/`403` billing/auth errors or spend circuit-breaker trips immediately halt background loops."""
    target_store = store or SQLITE_STATE_STORE
    payload = {
        "paused": bool(paused),
        "reason": str(reason or ""),
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "updated_epoch": time.time(),
    }
    try:
        target_store.set_runtime_state("cost_governance", "background_learning_paused", payload)
    except Exception as exc:
        _COST_LOGGER.warning("Failed persisting background_learning_paused state: %s", exc)
    return payload


def is_background_learning_paused(store: Optional[SQLiteStateStore] = None) -> Tuple[bool, str]:
    target_store = store or SQLITE_STATE_STORE
    try:
        doc = target_store.get_runtime_state("cost_governance", "background_learning_paused", default={})
        if isinstance(doc, dict) and doc.get("paused"):
            return True, str(doc.get("reason") or "Paused by Gemini cost/auth circuit breaker")
    except Exception:
        pass
    return False, ""


def classify_gemini_failure_detailed(model_id: str, err: Any) -> Dict[str, Any]:
    """Deterministically classifies a Gemini API exception into actionable single-layer retry/failover policy."""
    raw_msg = str(err or "")
    upper_msg = raw_msg.upper()
    lower_msg = raw_msg.lower()
    code = _extract_http_code(err)
    status_attr = str(getattr(err, "status", None) or "").strip().upper()
    retry_hint = parse_retry_delay_seconds(err)

    # 1. HTTP 402 PAYMENT_REQUIRED / Spend cap / Billing disabled -> 0 retries, pause background jobs
    if (
        code == 402
        or status_attr == "PAYMENT_REQUIRED"
        or "PAYMENT_REQUIRED" in upper_msg
        or "BILLING_DISABLED" in upper_msg
        or "SPEND_CAP_REACHED" in upper_msg
        or "CREDIT_BALANCE_EXHAUSTED" in upper_msg
    ):
        return {
            "http_code": 402,
            "category": "payment_required_402",
            "retryable_same_model": False,
            "fail_fast_all_models": True,
            "pause_background": True,
            "action": "fail_fast_alert_and_pause_background",
            "cooldown_sec": 0.0,
            "retry_delay_sec": None,
            "message": f"{model_id}: PAYMENT_REQUIRED (402) - Billing/spend cap reached ({raw_msg[:180]}).",
        }

    # 2. HTTP 401 / 403 Auth / Permission fatal -> 0 retries, pause background jobs
    if (
        code in (401, 403)
        or status_attr in ("UNAUTHENTICATED", "PERMISSION_DENIED")
        or any(
            k in upper_msg
            for k in ("API_KEY_INVALID", "API KEY NOT VALID", "UNAUTHENTICATED", "PERMISSION_DENIED", "API_KEY_SERVICE_BLOCKED")
        )
    ):
        return {
            "http_code": code or 401,
            "category": "auth_fatal",
            "retryable_same_model": False,
            "fail_fast_all_models": True,
            "pause_background": True,
            "action": "fail_fast_alert_and_pause_background",
            "cooldown_sec": 0.0,
            "retry_delay_sec": None,
            "message": f"{model_id}: API_KEY_INVALID ({code or 401}) - Unauthorized or blocked Gemini API key ({raw_msg[:180]}).",
        }

    # 3. Non-transient 400 INVALID_ARGUMENT -> 0 retries, do not poison model health
    if code == 400 or status_attr == "INVALID_ARGUMENT" or "invalid_argument" in lower_msg:
        is_v1_unsupported = "not found for api version v1" in lower_msg or "not supported in gemini api v1" in lower_msg
        return {
            "http_code": 400,
            "category": "invalid_argument_400",
            "retryable_same_model": False,
            "fail_fast_all_models": False,
            "pause_background": False,
            "v1_compat_fallback": is_v1_unsupported,
            "action": "v1beta_compat_once" if is_v1_unsupported else "fail_fast_no_retry",
            "cooldown_sec": 0.0,
            "retry_delay_sec": None,
            "message": f"{model_id}: {raw_msg[:220]}",
        }

    # 4. HTTP 404 NOT_FOUND -> 0 same-model retries, 900s model cooldown & failover
    if code == 404 or status_attr == "NOT_FOUND" or "NOT_FOUND" in upper_msg:
        is_v1_not_found = "api version v1" in lower_msg and "v1beta" not in lower_msg
        return {
            "http_code": 404,
            "category": "not_found_404",
            "retryable_same_model": False,
            "fail_fast_all_models": False,
            "pause_background": False,
            "v1_compat_fallback": is_v1_not_found,
            "action": "v1beta_compat_once" if is_v1_not_found else "cooldown_and_failover",
            "cooldown_sec": 900.0,
            "retry_delay_sec": None,
            "message": f"{model_id}: {raw_msg[:220]}",
        }

    # 5. HTTP 429 RESOURCE_EXHAUSTED -> Branch Daily Quota vs Transient RPM/TPM Rate Limit
    if code == 429 or status_attr == "RESOURCE_EXHAUSTED" or "RESOURCE_EXHAUSTED" in upper_msg:
        details_blob = f"{raw_msg} {getattr(err, 'details', '')!r}"
        is_daily = bool(_PER_DAY_QUOTA_RE.search(details_blob))
        if is_daily:
            return {
                "http_code": 429,
                "category": "quota_per_day_429",
                "retryable_same_model": False,
                "fail_fast_all_models": False,
                "pause_background": False,
                "action": "immediate_lower_tier_failover",
                "cooldown_sec": 3600.0,
                "retry_delay_sec": None,
                "message": f"{model_id}: Daily quota exhausted (429 PerDay) - failing over to lower cost tier ({raw_msg[:180]}).",
            }
        return {
            "http_code": 429,
            "category": "rate_limit_rpm_tpm_429",
            "retryable_same_model": True,
            "fail_fast_all_models": False,
            "pause_background": False,
            "action": "retry_with_backoff_max_3",
            "cooldown_sec": 120.0,
            "retry_delay_sec": retry_hint,
            "message": f"{model_id}: Transient rate limit (429 RPM/TPM) ({raw_msg[:180]}).",
        }

    # 6. HTTP 504 DEADLINE_EXCEEDED / Timeout -> Escalate timeout once or degrade tier (never blind-retry identical)
    if (
        code == 504
        or status_attr == "DEADLINE_EXCEEDED"
        or "DEADLINE_EXCEEDED" in upper_msg
        or isinstance(err, TimeoutError)
        or any(k in lower_msg for k in ("timed out", "readtimeout", "connecttimeout", "deadline exceeded"))
    ):
        return {
            "http_code": 504,
            "category": "deadline_exceeded_504",
            "retryable_same_model": False,
            "fail_fast_all_models": False,
            "pause_background": False,
            "can_escalate_timeout_once": True,
            "action": "escalate_timeout_or_degrade_tier",
            "cooldown_sec": 60.0,
            "retry_delay_sec": None,
            "message": f"{model_id}: DEADLINE_EXCEEDED (504) ({raw_msg[:180]}).",
        }

    # 7. HTTP 503 UNAVAILABLE (and transient 500/502) -> Retry up to 3 total attempts with RetryInfo + jitter
    if code in (500, 502, 503) or status_attr in ("UNAVAILABLE", "INTERNAL") or "UNAVAILABLE" in upper_msg:
        return {
            "http_code": code or 503,
            "category": "transient_unavailable_503",
            "retryable_same_model": True,
            "fail_fast_all_models": False,
            "pause_background": False,
            "action": "retry_with_backoff_max_3",
            "cooldown_sec": 90.0,
            "retry_delay_sec": retry_hint,
            "message": f"{model_id}: Service unavailable ({code or 503}) ({raw_msg[:180]}).",
        }

    return {
        "http_code": code,
        "category": "unclassified_error",
        "retryable_same_model": False,
        "fail_fast_all_models": False,
        "pause_background": False,
        "action": "fail_fast_no_retry",
        "cooldown_sec": 0.0,
        "retry_delay_sec": None,
        "message": f"{model_id}: {raw_msg[:220]}",
    }


def compute_jittered_backoff_seconds(
    attempt_number: int,
    *,
    retry_delay_hint: Optional[float] = None,
    base_delay_sec: float = 0.6,
    max_delay_sec: float = 12.0,
    rng: Optional[Callable[[float, float], float]] = None,
) -> float:
    """Computes RetryInfo/Retry-After aware exponential backoff with bounded positive jitter."""
    uniform_fn = rng or random.uniform
    exp_base = base_delay_sec * (2 ** max(0, int(attempt_number) - 1))
    anchor = max(exp_base, float(retry_delay_hint)) if retry_delay_hint is not None else exp_base
    capped = min(max_delay_sec, max(0.05, anchor))
    jitter = uniform_fn(0.05 * capped, 0.25 * capped)
    return round(min(max_delay_sec, capped + jitter), 4)


def execute_with_deterministic_retry(
    call_fn: Callable[[int, int], Any],
    *,
    model_id: str,
    timeout_ms: int = 18000,
    max_attempts: int = 3,
    allow_timeout_escalation: bool = True,
    sleep_fn: Callable[[float], None] = time.sleep,
    spend_breaker: Optional["GeminiSpendCircuitBreaker"] = None,
    store: Optional[SQLiteStateStore] = None,
) -> Tuple[Any, Dict[str, Any]]:
    """Executes `call_fn(attempt_index_1based, effective_timeout_ms)` under single-layer deterministic retry rules:
      - Hard cap of `max_attempts` (default 3) for transient `429 RPM/TPM` and `503`.
      - 0 retries for `402`, `401`, `403`, `400`, `404`, and `429 PerDay`.
      - At most 1 escalated-timeout retry (`1.5x timeout_ms`) on `504 DEADLINE_EXCEEDED` when enabled,
        otherwise immediate tier degradation."""
    hard_cap = max(1, min(3, int(max_attempts)))
    breaker = spend_breaker or GEMINI_SPEND_BREAKER
    eff_timeout = max(1000, int(timeout_ms))
    timeout_escalated = False
    attempts_made = 0
    backoff_history: List[float] = []

    while attempts_made < hard_cap:
        attempts_made += 1
        try:
            resp = call_fn(attempts_made, eff_timeout)
            return resp, {
                "attempts": attempts_made,
                "final_timeout_ms": eff_timeout,
                "timeout_escalated": timeout_escalated,
                "backoffs_sec": backoff_history,
                "status": "OK",
            }
        except Exception as err:
            verdict = classify_gemini_failure_detailed(model_id, err)
            verdict["attempts"] = attempts_made
            verdict["backoffs_sec"] = list(backoff_history)
            verdict["final_timeout_ms"] = eff_timeout
            verdict["timeout_escalated"] = timeout_escalated

            if verdict.get("pause_background"):
                _COST_LOGGER.error("Critical Gemini billing/auth halt on %s: %s", model_id, verdict["message"])
                set_background_learning_paused(True, reason=verdict["message"], store=store)
                if verdict.get("http_code") == 402:
                    breaker.trip_billing_halt(reason=verdict["message"])

            # 504 DEADLINE_EXCEEDED: escalate timeout once (never identical parameters), else degrade tier
            if (
                verdict["category"] == "deadline_exceeded_504"
                and allow_timeout_escalation
                and not timeout_escalated
                and attempts_made < hard_cap
            ):
                timeout_escalated = True
                eff_timeout = min(120_000, max(eff_timeout + 5000, int(eff_timeout * 1.5)))
                _COST_LOGGER.warning(
                    "504 DEADLINE_EXCEEDED on %s (attempt %d); escalating timeout to %d ms once.",
                    model_id,
                    attempts_made,
                    eff_timeout,
                )
                continue

            # Transient 429 RPM/TPM or 503 UNAVAILABLE: retry up to hard_cap (3) total attempts
            if verdict["retryable_same_model"] and attempts_made < hard_cap:
                delay_s = compute_jittered_backoff_seconds(
                    attempts_made,
                    retry_delay_hint=verdict.get("retry_delay_sec"),
                )
                backoff_history.append(delay_s)
                _COST_LOGGER.info(
                    "Transient %s on %s (attempt %d/%d); sleeping %.2fs before retry.",
                    verdict["category"],
                    model_id,
                    attempts_made,
                    hard_cap,
                    delay_s,
                )
                sleep_fn(delay_s)
                continue

            # Terminal failure on this model: apply appropriate cooldown if warranted and attach verdict
            cooldown = float(verdict.get("cooldown_sec") or 0.0)
            if cooldown > 0.0:
                mark_model_unhealthy(model_id, cooldown)
            try:
                setattr(err, "_gemini_retry_verdict", verdict)
            except Exception:
                pass
            raise


# ==============================================================================
# 6. Local SQLite Spend Circuit Breaker (`GeminiSpendCircuitBreaker`)
# ==============================================================================


class GeminiSpendCircuitBreaker:
    """Tracks estimated input/output/cached token usage and daily USD spend per model in SQLite
    (`gemini_spend_ledger`), downgrading tiers at the soft warning threshold and throttling
    non-essential background jobs ahead of Google Cloud billing lag or $0.00 cutoffs."""

    def __init__(
        self,
        store: Optional[SQLiteStateStore] = None,
        *,
        soft_daily_warn_usd: Optional[float] = None,
        hard_daily_limit_usd: Optional[float] = None,
    ) -> None:
        self._store = store or SQLITE_STATE_STORE
        self._lock = threading.RLock()
        self._soft_override = soft_daily_warn_usd
        self._hard_override = hard_daily_limit_usd
        self._billing_halted = False
        self._billing_halt_reason = ""

    @property
    def soft_daily_warn_usd(self) -> float:
        if self._soft_override is not None:
            return max(0.01, float(self._soft_override))
        try:
            return max(0.01, float(os.environ.get("BUD_GEMINI_DAILY_WARN_USD", "5.00")))
        except ValueError:
            return 5.00

    @property
    def hard_daily_limit_usd(self) -> float:
        if self._hard_override is not None:
            return max(self.soft_daily_warn_usd, float(self._hard_override))
        try:
            return max(self.soft_daily_warn_usd, float(os.environ.get("BUD_GEMINI_DAILY_HARD_USD", "15.00")))
        except ValueError:
            return max(self.soft_daily_warn_usd, 15.00)

    def trip_billing_halt(self, reason: str = "HTTP 402 PAYMENT_REQUIRED") -> None:
        with self._lock:
            self._billing_halted = True
            self._billing_halt_reason = reason
        set_background_learning_paused(True, reason=reason, store=self._store)

    def reset_billing_halt(self) -> None:
        with self._lock:
            self._billing_halted = False
            self._billing_halt_reason = ""
        set_background_learning_paused(False, reason="", store=self._store)

    @staticmethod
    def estimate_cost_usd(
        model_id: str,
        input_tokens: int,
        output_tokens: int,
        cached_input_tokens: int = 0,
        *,
        cache_write_tokens: int = 0,
        as_of_date: Optional[str] = None,
        is_flex_or_batch: bool = False,
    ) -> float:
        norm = sanitize_pinned_model_id(model_id, fallback=DEFAULT_FAST_MODEL)
        rates = MODEL_PRICING_PER_1M_USD.get(norm) or MODEL_PRICING_PER_1M_USD["gemini-4-hydrogen"]
        in_tok = max(0, int(input_tokens))
        cached_tok = max(0, min(in_tok, int(cached_input_tokens)))
        rem_in = max(0, in_tok - cached_tok)
        write_tok = max(0, min(rem_in, int(cache_write_tokens)))
        uncached_in = max(0, rem_in - write_tok)
        out_tok = max(0, int(output_tokens))

        write_mult = float(rates.get("cache_write_multiplier", 1.0))
        if write_tok > 0 and as_of_date is not None and not is_after_january_12_cache_fee_cutoff(as_of_date):
            write_mult = 1.0

        cost = (
            (uncached_in / 1_000_000.0) * float(rates["input_usd"])
            + (write_tok / 1_000_000.0) * float(rates["input_usd"]) * write_mult
            + (cached_tok / 1_000_000.0) * float(rates["cached_input_usd"])
            + (out_tok / 1_000_000.0) * float(rates["output_usd"])
        )
        if is_flex_or_batch:
            cost *= 0.50  # 50% Batch / Flex tier discount
        return round(max(0.0, cost), 8)

    @staticmethod
    def extract_token_usage(resp: Any = None, prompt_text: str = "", output_text: str = "") -> Dict[str, int]:
        usage = getattr(resp, "usage_metadata", None) if resp is not None else None
        if usage is not None:
            p_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
            c_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
            t_tok = int(getattr(usage, "thoughts_token_count", 0) or 0)
            cache_tok = int(getattr(usage, "cached_content_token_count", 0) or 0)
            if p_tok > 0 or c_tok > 0:
                return {
                    "input_tokens": p_tok,
                    "cached_input_tokens": min(p_tok, cache_tok),
                    "output_tokens": c_tok + t_tok,
                }
        est_in = max(1, len(prompt_text or "") // 4) if prompt_text else 0
        est_out = max(1, len(output_text or "") // 4) if output_text else 0
        return {
            "input_tokens": est_in,
            "cached_input_tokens": 0,
            "output_tokens": est_out,
        }

    def get_daily_summary(self, day_utc: Optional[str] = None) -> Dict[str, Any]:
        return self._store.get_gemini_daily_spend_summary(day_utc=day_utc)

    def check_pre_call_allowance(
        self,
        model_id: str,
        *,
        is_background: bool = False,
        day_utc: Optional[str] = None,
    ) -> Dict[str, Any]:
        norm = sanitize_pinned_model_id(model_id, fallback=DEFAULT_FAST_MODEL)
        with self._lock:
            halted = self._billing_halted
            halt_reason = self._billing_halt_reason

        paused_bg, pause_reason = is_background_learning_paused(store=self._store)
        summary = self.get_daily_summary(day_utc=day_utc)
        spent_usd = float(summary.get("total_usd") or 0.0)
        soft_usd = self.soft_daily_warn_usd
        hard_usd = self.hard_daily_limit_usd

        if halted:
            if is_background:
                return {
                    "allowed": False,
                    "effective_model": norm,
                    "daily_spend_usd": spent_usd,
                    "reason": f"BILLING_HALT_ACTIVE: {halt_reason}",
                    "warning": True,
                    "tripped": True,
                }
            return {
                "allowed": True,
                "effective_model": TIER_1_ROUTINE_MODEL,
                "force_tier_1": True,
                "daily_spend_usd": spent_usd,
                "reason": f"BILLING_HALT_DOWNGRADE_TIER_1: {halt_reason}",
                "warning": True,
                "tripped": True,
            }

        if is_background and paused_bg:
            return {
                "allowed": False,
                "effective_model": norm,
                "daily_spend_usd": spent_usd,
                "reason": f"BACKGROUND_PAUSED: {pause_reason}",
                "warning": True,
                "tripped": True,
            }

        if spent_usd >= hard_usd:
            set_background_learning_paused(
                True,
                reason=f"Daily spend ${spent_usd:.4f} reached hard circuit-breaker limit ${hard_usd:.2f}",
                store=self._store,
            )
            if is_background:
                _COST_LOGGER.warning(
                    "Spend circuit breaker throttled background Gemini call (spent=$%.4f >= hard=$%.2f).",
                    spent_usd,
                    hard_usd,
                )
                return {
                    "allowed": False,
                    "effective_model": TIER_1_ROUTINE_MODEL,
                    "daily_spend_usd": spent_usd,
                    "reason": f"SPEND_CIRCUIT_BREAKER_HARD_LIMIT (${spent_usd:.4f} >= ${hard_usd:.2f})",
                    "warning": True,
                    "tripped": True,
                }
            return {
                "allowed": True,
                "effective_model": TIER_1_ROUTINE_MODEL,
                "force_tier_1": True,
                "daily_spend_usd": spent_usd,
                "reason": f"SPEND_CIRCUIT_BREAKER_INTERACTIVE_TIER1_DOWNGRADE (${spent_usd:.4f} >= ${hard_usd:.2f})",
                "warning": True,
                "tripped": True,
            }

        if spent_usd >= soft_usd:
            _COST_LOGGER.warning(
                "Gemini daily spend soft warning: $%.4f >= $%.2f (downgrading Tier-3 frontier models).",
                spent_usd,
                soft_usd,
            )
            eff = "gemini-4-hydrogen" if norm == TIER_3_FRONTIER_MODEL else norm
            return {
                "allowed": True,
                "effective_model": eff,
                "downgrade_tier_3": True,
                "daily_spend_usd": spent_usd,
                "reason": f"SPEND_SOFT_WARNING (${spent_usd:.4f} >= ${soft_usd:.2f})",
                "warning": True,
                "tripped": False,
            }

        return {
            "allowed": True,
            "effective_model": norm,
            "daily_spend_usd": spent_usd,
            "reason": "OK",
            "warning": False,
            "tripped": False,
        }

    def record_call_usage(
        self,
        model_id: str,
        *,
        resp: Any = None,
        prompt_text: str = "",
        output_text: str = "",
        is_background: bool = False,
        is_flex_or_batch: bool = False,
        status: str = "OK",
        day_utc: Optional[str] = None,
    ) -> Dict[str, Any]:
        norm = sanitize_pinned_model_id(model_id, fallback=DEFAULT_FAST_MODEL)
        rates = MODEL_PRICING_PER_1M_USD.get(norm) or MODEL_PRICING_PER_1M_USD["gemini-4-hydrogen"]
        tok = self.extract_token_usage(resp=resp, prompt_text=prompt_text, output_text=output_text)
        cost = self.estimate_cost_usd(
            norm,
            tok["input_tokens"],
            tok["output_tokens"],
            tok["cached_input_tokens"],
            is_flex_or_batch=is_flex_or_batch,
        )
        rec = self._store.record_gemini_spend_event(
            model_id=norm,
            tier=str(rates["tier"]),
            input_tokens=tok["input_tokens"],
            output_tokens=tok["output_tokens"],
            cached_input_tokens=tok["cached_input_tokens"],
            estimated_cost_usd=cost,
            is_background=is_background,
            status=status,
            day_utc=day_utc,
        )
        cum_usd = float(rec.get("daily_cumulative_usd") or 0.0)
        if cum_usd >= self.hard_daily_limit_usd:
            set_background_learning_paused(
                True,
                reason=f"Daily spend ${cum_usd:.4f} reached hard limit ${self.hard_daily_limit_usd:.2f}",
                store=self._store,
            )
        return rec


async def try_execute_tier0_local_background(
    *,
    objective: str,
    resolved_objective: str,
    logic_anchor: Optional[Dict[str, Any]],
    explicit_model_selected: bool,
    local_tools: Optional[Sequence[Any]] = None,
    probe_fn: Optional[Callable[[], bool]] = None,
    callbacks_cls: Optional[Any] = None,
    normalize_fn: Optional[Callable[[str], str]] = None,
    handover_mgr: Optional[Any] = None,
) -> Optional[str]:
    """Executes Tier-0 ($0.00) local Ollama pre-routing strictly for non-tool, non-grounded background turns.
    Seamlessly returns `None` on interactive turns or if local Ollama is offline/errors so Tier-1 cloud routing runs."""
    anchor = logic_anchor or {}
    is_bg = bool(anchor.get("is_background"))
    obj_low = resolved_objective.lower()
    bg_has_tools = bool(
        anchor.get("has_tools")
        or anchor.get("require_tools")
        or anchor.get("use_tools")
        or (
            not anchor.get("disable_tools")
            and anchor.get("has_tools") is not False
            and any(
                getattr(t, "__name__", "").lower() in obj_low
                for t in (local_tools or ())
                if getattr(t, "__name__", "")
            )
        )
    )
    bg_req_grounding = bool(
        anchor.get("requires_grounding")
        or anchor.get("google_search")
        or any(
            gk in obj_low
            for gk in (
                "search google",
                "web search",
                "latest news",
                "live web",
                "grounded search",
                "http://",
                "https://",
            )
        )
    )
    if not should_route_tier0_local_ollama(is_bg, bg_has_tools, bg_req_grounding, explicit_model_selected):
        return None
    active_probe = probe_fn if callable(probe_fn) else is_local_ollama_available
    try:
        if callbacks_cls is not None and await asyncio.to_thread(active_probe):
            t0_sys = callbacks_cls.build_hardened_system_instruction(STATIC_OPERATIONAL_MANDATES)
            t0_msg = callbacks_cls.frame_inbound_message(
                resolved_objective,
                source=str(anchor.get("source", "background_task")),
            )
            t0_hit = await asyncio.to_thread(callbacks_cls.run_local_ollama_fallback, t0_sys, t0_msg)
            if t0_hit and t0_hit[0]:
                t0_clean = normalize_fn(t0_hit[0]) if callable(normalize_fn) else str(t0_hit[0])
                if handover_mgr is not None:
                    handover_mgr.record_handover(objective, f"tier0_ollama:{t0_hit[1]}", t0_clean)
                return t0_clean
    except Exception as t0_err:
        _COST_LOGGER.debug("Tier-0 local Ollama background probe fell through to Tier-1 Gemini: %s", t0_err)
    return None


GEMINI_SPEND_BREAKER = GeminiSpendCircuitBreaker()
