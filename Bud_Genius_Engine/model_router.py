"""
Bud_Genius 2.0 — Streamlined Model Router, Client Pool & Health Manager (Pure Google Gemini)
Eliminates per-turn GenAI client reconstruction overhead, dead/saturated model hangs,
and disk-thrashing cooldown checks while enforcing strict Pure-Gemini compliance.
"""

from collections import OrderedDict
import hashlib
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    from .atomic_io import atomic_read_json, atomic_write_json
except ImportError:
    from atomic_io import atomic_read_json, atomic_write_json

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    genai = None  # type: ignore
    types = None  # type: ignore
    GENAI_AVAILABLE = False

# Empirically verified live Google Gemini 4 & 3.5 three-tier pinned model pools
# - Tier 1 (depth-0 default): gemini-3.5-flash-lite ($0.30 / $2.50 per 1M tokens; no cache-write penalty)
# - Tier 2 (agentic tools)  : gemini-helium ($0.75 / $4.50; $0.075 cached read), gemini-4-hydrogen ($1.50 / $7.50) & gemini-4-neon ($3.00 / $15.00)
# - Tier 3 (gated frontier) : gemini-4-carbon ($4.00 / $20.00; gated behind explicit complexity escalation)
# Note: Deprecated `gemini-4-argon` is stripped from all active pools and remapped safely to
# `gemini-4-hydrogen` so no request silently auto-redirects to $4.00/$20.00 `gemini-4-carbon`.
DEPTH_0_DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FAST_MODEL = DEPTH_0_DEFAULT_MODEL
GEMINI_HELIUM_MODEL = "gemini-helium"
GEMINI_4_PRODUCTION_MODEL = "gemini-4-neon"
GEMINI_4_FLAGSHIP_MODEL = "gemini-4-carbon"

GEMINI_4_ITERATIONS: Tuple[str, ...] = (
    "gemini-helium",
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-4-carbon",
)

VERIFIED_CHAT_FALLBACK_SEQUENCE: Tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-helium",
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemma-4-26b-a4b-it",
    "gemma-4-31b-it",
)

VERIFIED_MULTIMODAL_MODELS: Tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-helium",
    "gemini-4-hydrogen",
    "gemini-4-neon",
)

VERIFIED_AUDIO_STT_MODELS: Tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-helium",
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-3.5-transcribe",
)

VERIFIED_GROUNDED_SEARCH_MODELS: Tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-helium",
    "gemini-4-hydrogen",
    "gemini-4-neon",
)

UI_SELECTABLE_MODELS: Tuple[str, ...] = (
    "gemini-3.5-flash-lite",
    "gemini-helium",
    "gemini-4-hydrogen",
    "gemini-4-neon",
    "gemini-4-carbon",
    "gemma-4-26b-a4b-it",
    "gemma-4-31b-it",
)

# Friendly shorthand aliases mapped directly to canonical Gemini 4 / Helium iteration IDs
_GEMINI_4_SHORTHAND_ALIASES: Dict[str, str] = {
    "gemini-4": "gemini-4-hydrogen",
    "gemini-4-latest": "gemini-4-hydrogen",
    "hydrogen": "gemini-4-hydrogen",
    "gemini-4-flash": "gemini-4-hydrogen",
    "helium": "gemini-helium",
    "gemini-4-helium": "gemini-helium",
    "gemini-3.8-flash": "gemini-helium",
    "neon": "gemini-4-neon",
    "argon": "gemini-4-hydrogen",
    "gemini-4-argon": "gemini-4-hydrogen",
    "carbon": "gemini-4-carbon",
    "gemini-4-pro": "gemini-4-carbon",
}

# Models known to be deprecated or consistently quota-blocked on standard keys
_LEGACY_OR_DEPRECATED_ALIASES = frozenset({
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-pro",
    "gemini-pro-latest",
})

# Pre-compiled whole-word regexes for adaptive thinking & HTTP error classification
_DEEP_REASONING_RE = re.compile(
    r"\b(?:debug|architect|proof|derive|refactor|audit|optimize|"
    r"strategy|theorem|research|redesign|restructure|analyze|analyse)\b",
    re.IGNORECASE,
)

_HTTP_AUTH_RE = re.compile(r"\b(?:401|402|403)\b")
_HTTP_404_RE = re.compile(r"\b404\b")
_HTTP_429_RE = re.compile(r"\b429\b")
_HTTP_5XX_RE = re.compile(r"\b(?:500|502|503|504)\b")
_HTTP_400_RE = re.compile(r"\b400\b")
# Numbers followed by quantity/size units are validation thresholds, not HTTP status codes
_QUANTITY_STATUS_RE = re.compile(
    r"\b(?:400|401|403|404|429|500|502|503|504)\s*"
    r"(?:chars?|characters?|tokens?|bytes?|words?|items?|lines?|rows?|entries|mb|kb|gb|ms|sec|seconds?|minutes?)\b",
    re.IGNORECASE,
)
_INPUT_VALIDATION_HINTS = (
    "invalid_argument",
    "invalid input",
    "invalid request",
    "validation error",
    "bad request",
    "exceeds maximum",
    "too long",
)

_APPDATA_LOCK = threading.Lock()
_CACHED_APPDATA_DIR: Optional[str] = None

_CLIENT_CACHE_LOCK = threading.RLock()
_CLIENT_CACHE: "OrderedDict[Tuple[str, int, int, str], Any]" = OrderedDict()
_CLIENT_CACHE_MAX_SIZE = 16

_COOLDOWN_LOCK = threading.RLock()
_COOLDOWN_PERSIST_LOCK = threading.Lock()
_MODEL_QUOTA_COOLDOWN: Dict[str, float] = {}
_COOLDOWN_LOADED_FROM_DISK = False
_COOLDOWN_SYNC_INTERVAL_SEC = 10.0
_COOLDOWN_LAST_SYNC_TS = 0.0
_COOLDOWN_LAST_MTIME = 0.0
_COOLDOWN_GEN = 0
_COOLDOWN_DIRTY = False
_COOLDOWN_WRITER_ACTIVE = False

_SETTINGS_CACHE_LOCK = threading.Lock()
_SETTINGS_CACHE_TTL_SEC = 5.0
_THINKING_DEPTH_CACHE: Dict[str, Any] = {
    "value": "auto",
    "checked_at": 0.0,
    "mtime": -1.0,
}


def _appdata_dir() -> str:
    """Resolves and creates the BudGenius AppData directory once, caching the path in memory."""
    global _CACHED_APPDATA_DIR
    cached = _CACHED_APPDATA_DIR
    if cached:
        return cached
    with _APPDATA_LOCK:
        if _CACHED_APPDATA_DIR:
            return _CACHED_APPDATA_DIR
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        path = os.path.join(base, "BudGenius")
        os.makedirs(path, exist_ok=True)
        _CACHED_APPDATA_DIR = path
        return path


def get_model_cooldown_file() -> str:
    return os.path.join(_appdata_dir(), "model_health_cooldown.json")


def normalize_model_name(model_id: Optional[str], fallback: str = DEFAULT_FAST_MODEL) -> str:
    """Normalizes shorthand/legacy model names to verified Google Gemini 4 backbones."""
    raw = (model_id or "").strip()
    if not raw:
        return fallback
    low = raw.lower()
    if low.startswith("models/"):
        low = low[len("models/"):].strip()
    if not low or low in _LEGACY_OR_DEPRECATED_ALIASES:
        return fallback
    if low in _GEMINI_4_SHORTHAND_ALIASES:
        return _GEMINI_4_SHORTHAND_ALIASES[low]
    return low


def _is_pro_model(model_id: str) -> bool:
    low = normalize_model_name(model_id, fallback="").lower()
    return ("-pro" in low) or low.endswith("pro")


def _is_gemini_4(model_id: str) -> bool:
    low = normalize_model_name(model_id, fallback=DEFAULT_FAST_MODEL).lower()
    return low.startswith("gemini-4") or low == "gemini-helium"


def _supports_xhigh_thinking(model_id: str) -> bool:
    """Empirically verified: gemini-helium, gemini-4-hydrogen, and gemini-4-neon support ThinkingLevel.XHIGH."""
    low = normalize_model_name(model_id, fallback=DEFAULT_FAST_MODEL).lower()
    return low in ("gemini-helium", "gemini-4-hydrogen", "gemini-4-neon")


def _is_gemini_3_or_newer(model_id: str) -> bool:
    low = normalize_model_name(model_id, fallback=DEFAULT_FAST_MODEL).lower()
    return (
        low.startswith("gemini-3")
        or low.startswith("gemini-4")
        or low in ("gemini-helium", "gemini-flash-lite-latest")
    )


def get_recommended_timeout_ms(
    model_id: str = "",
    thinking_config: Any = None,
    default_ms: int = 18000,
) -> int:
    """Selects an appropriate request timeout so Gemini 4 / Pro / deep-thinking calls are not cut off early."""
    low = normalize_model_name(model_id, fallback="").lower()
    if _is_pro_model(low) or low == "gemini-4-carbon":
        return max(default_ms, 60000)
    if thinking_config is not None:
        lvl = getattr(thinking_config, "thinking_level", None)
        lvl_str = str(lvl or "").upper()
        if "XHIGH" in lvl_str or "HIGH" in lvl_str:
            return max(default_ms, 60000)
        if "MEDIUM" in lvl_str:
            return max(default_ms, 45000)
    if low == "gemini-4-neon":
        return max(default_ms, 45000)
    if low.startswith("gemini-4") or low == "gemini-helium":
        return max(default_ms, 25000)
    return int(default_ms)


def _ensure_cooldowns_loaded(force: bool = False) -> None:
    """Loads persisted cooldowns on first use and syncs cross-process updates periodically."""
    global _COOLDOWN_LOADED_FROM_DISK, _COOLDOWN_LAST_SYNC_TS, _COOLDOWN_LAST_MTIME
    now_t = time.time()
    if (
        not force
        and _COOLDOWN_LOADED_FROM_DISK
        and (now_t - _COOLDOWN_LAST_SYNC_TS) < _COOLDOWN_SYNC_INTERVAL_SEC
    ):
        return

    with _COOLDOWN_LOCK:
        now_t = time.time()
        if (
            not force
            and _COOLDOWN_LOADED_FROM_DISK
            and (now_t - _COOLDOWN_LAST_SYNC_TS) < _COOLDOWN_SYNC_INTERVAL_SEC
        ):
            return

        fp = get_model_cooldown_file()
        _COOLDOWN_LAST_SYNC_TS = now_t
        first_load = not _COOLDOWN_LOADED_FROM_DISK
        _COOLDOWN_LOADED_FROM_DISK = True

        try:
            if not os.path.exists(fp):
                # If another process cleared the file since our last observed mtime, reflect it cleanly
                if not first_load and _COOLDOWN_LAST_MTIME > 0.0 and not _COOLDOWN_DIRTY:
                    _MODEL_QUOTA_COOLDOWN.clear()
                _COOLDOWN_LAST_MTIME = 0.0
                return
            mtime = os.path.getmtime(fp)
            if not first_load and not force and mtime == _COOLDOWN_LAST_MTIME:
                return
            cached = atomic_read_json(fp, default={})
            _COOLDOWN_LAST_MTIME = mtime
            if isinstance(cached, dict):
                disk_active: Dict[str, float] = {}
                for k, v in cached.items():
                    if isinstance(v, (int, float)) and float(v) > now_t:
                        disk_active[str(k)] = float(v)
                if first_load:
                    _MODEL_QUOTA_COOLDOWN.update(disk_active)
                else:
                    # Merge active cross-process updates without clobbering newer in-RAM cooldowns
                    for k, v in disk_active.items():
                        cur = float(_MODEL_QUOTA_COOLDOWN.get(k, 0.0) or 0.0)
                        if v > cur:
                            _MODEL_QUOTA_COOLDOWN[k] = v
        except Exception:
            pass


def _coalesced_cooldown_persist_loop() -> None:
    """Single serialized background writer eliminating concurrent Windows WinError 5 races."""
    global _COOLDOWN_DIRTY, _COOLDOWN_WRITER_ACTIVE, _COOLDOWN_LAST_MTIME, _COOLDOWN_LAST_SYNC_TS
    try:
        while True:
            with _COOLDOWN_LOCK:
                if not _COOLDOWN_DIRTY:
                    _COOLDOWN_WRITER_ACTIVE = False
                    return
                write_gen = _COOLDOWN_GEN
                now_t = time.time()
                snapshot = {k: v for k, v in _MODEL_QUOTA_COOLDOWN.items() if v > now_t}
                _COOLDOWN_DIRTY = False

            with _COOLDOWN_PERSIST_LOCK:
                with _COOLDOWN_LOCK:
                    if _COOLDOWN_GEN != write_gen:
                        # Either cleared or superseded by a newer update; never write stale data
                        continue
                fp = get_model_cooldown_file()
                try:
                    atomic_write_json(fp, snapshot)
                    mtime = os.path.getmtime(fp) if os.path.exists(fp) else 0.0
                    with _COOLDOWN_LOCK:
                        if _COOLDOWN_GEN == write_gen:
                            _COOLDOWN_LAST_MTIME = mtime
                            _COOLDOWN_LAST_SYNC_TS = time.time()
                except Exception:
                    pass
    finally:
        with _COOLDOWN_LOCK:
            _COOLDOWN_WRITER_ACTIVE = False


def mark_model_unhealthy(model_id: str, ttl_seconds: float = 300.0) -> None:
    """Marks a model unhealthy in RAM immediately and persists coalesced cooldowns asynchronously."""
    global _COOLDOWN_GEN, _COOLDOWN_DIRTY, _COOLDOWN_WRITER_ACTIVE
    if not model_id:
        return
    _ensure_cooldowns_loaded()
    until_ts = time.time() + max(30.0, float(ttl_seconds))
    start_writer = False
    with _COOLDOWN_LOCK:
        _MODEL_QUOTA_COOLDOWN[model_id] = until_ts
        _COOLDOWN_GEN += 1
        _COOLDOWN_DIRTY = True
        if not _COOLDOWN_WRITER_ACTIVE:
            _COOLDOWN_WRITER_ACTIVE = True
            start_writer = True

    if start_writer:
        threading.Thread(
            target=_coalesced_cooldown_persist_loop,
            daemon=True,
            name="BudModelCooldownPersist",
        ).start()


def is_model_unhealthy(model_id: str) -> bool:
    """O(1) RAM check with periodic multi-process mtime sync (zero per-call disk I/O)."""
    if not model_id:
        return True
    _ensure_cooldowns_loaded()
    with _COOLDOWN_LOCK:
        ts = float(_MODEL_QUOTA_COOLDOWN.get(model_id, 0.0) or 0.0)
        if ts > time.time():
            return True
        if model_id in _MODEL_QUOTA_COOLDOWN:
            _MODEL_QUOTA_COOLDOWN.pop(model_id, None)
        return False


def clear_model_cooldowns() -> None:
    """Atomically clears RAM and persisted cooldown state without writer resurrection races."""
    global _COOLDOWN_GEN, _COOLDOWN_DIRTY, _COOLDOWN_LAST_MTIME, _COOLDOWN_LAST_SYNC_TS, _COOLDOWN_LOADED_FROM_DISK
    with _COOLDOWN_PERSIST_LOCK:
        with _COOLDOWN_LOCK:
            _MODEL_QUOTA_COOLDOWN.clear()
            _COOLDOWN_GEN += 1
            _COOLDOWN_DIRTY = False
            _COOLDOWN_LAST_MTIME = 0.0
            _COOLDOWN_LAST_SYNC_TS = time.time()
            _COOLDOWN_LOADED_FROM_DISK = True
        try:
            fp = get_model_cooldown_file()
            if os.path.exists(fp):
                os.remove(fp)
        except Exception:
            pass


def _extract_error_code(err: Any) -> Optional[int]:
    for attr in ("code", "status_code"):
        val = getattr(err, attr, None)
        if isinstance(val, int):
            return val
        if isinstance(val, str) and val.strip().isdigit():
            return int(val.strip())
    return None


def classify_and_cooldown_error(model_id: str, err: Any) -> Tuple[bool, str]:
    """Classifies a Gemini API exception, applies appropriate cooldown, and returns (is_auth_fatal, message)."""
    err_str = str(err)
    err_upper = err_str.upper()
    err_lower = err_str.lower()

    # 1. Inspect structured exception attributes first (google.genai.errors.APIError etc.)
    err_code = _extract_error_code(err)
    err_status = str(getattr(err, "status", None) or "").strip().upper()

    # Scrub quantity-bound numbers (e.g. "500 chars", "404 items") before regex status-code scans
    scrubbed_str = _QUANTITY_STATUS_RE.sub(" ", err_str)

    # 2. Fatal auth / permission errors -> fail fast across fallback chain
    is_input_validation = (
        err_code == 400
        or err_status == "INVALID_ARGUMENT"
        or any(h in err_lower for h in _INPUT_VALIDATION_HINTS)
    )
    if (
        err_code in (401, 402, 403)
        or err_status in ("UNAUTHENTICATED", "PERMISSION_DENIED", "PAYMENT_REQUIRED")
        or any(
            k in err_str
            for k in (
                "API_KEY_INVALID",
                "API key not valid",
                "API_KEY_SERVICE_BLOCKED",
                "CREDENTIAL_MISCONFIGURED",
                "PAYMENT_REQUIRED",
                "BILLING_DISABLED",
                "SPEND_CAP_REACHED",
            )
        )
        or "UNAUTHENTICATED" in err_upper
        or "PERMISSION_DENIED" in err_upper
        or "PAYMENT_REQUIRED" in err_upper
        or (not is_input_validation and _HTTP_AUTH_RE.search(scrubbed_str) is not None)
    ):
        if err_code == 402 or err_status == "PAYMENT_REQUIRED" or "PAYMENT_REQUIRED" in err_upper or "BILLING_DISABLED" in err_upper:
            return (
                True,
                f"{model_id}: PAYMENT_REQUIRED (402) - Billing or spend cap reached ({err_str[:140]}).",
            )
        return (
            True,
            f"{model_id}: API_KEY_INVALID - The configured Gemini API key is missing, unauthorized, "
            f"or blocked by Google AI ({err_str[:140]}).",
        )

    # 3. Never quarantine healthy models on 400 / INVALID_ARGUMENT / input validation errors
    if is_input_validation or (_HTTP_400_RE.search(scrubbed_str) is not None and err_code is None and "429" not in scrubbed_str):
        return False, f"{model_id}: {err_str}"

    # 4. 404 / NOT_FOUND -> long cooldown (model unavailable on endpoint)
    if (
        err_code == 404
        or err_status == "NOT_FOUND"
        or "NOT_FOUND" in err_upper
        or _HTTP_404_RE.search(scrubbed_str) is not None
    ):
        mark_model_unhealthy(model_id, 900.0)
        return False, f"{model_id}: {err_str}"

    # 5. 429 / RESOURCE_EXHAUSTED -> medium cooldown (quota / rate limit)
    if (
        err_code == 429
        or err_status == "RESOURCE_EXHAUSTED"
        or "RESOURCE_EXHAUSTED" in err_upper
        or _HTTP_429_RE.search(scrubbed_str) is not None
    ):
        mark_model_unhealthy(model_id, 180.0)
        return False, f"{model_id}: {err_str}"

    # 6. Transient 5xx / timeout / deadline errors -> short cooldown
    if (
        (err_code is not None and err_code in (500, 502, 503, 504))
        or err_status in ("UNAVAILABLE", "DEADLINE_EXCEEDED", "INTERNAL")
        or any(
            k in err_str
            for k in (
                "UNAVAILABLE",
                "DEADLINE_EXCEEDED",
                "timed out",
                "timeout",
                "Deadline",
                "ReadTimeout",
                "ConnectTimeout",
            )
        )
        or _HTTP_5XX_RE.search(scrubbed_str) is not None
    ):
        mark_model_unhealthy(model_id, 90.0)
        return False, f"{model_id}: {err_str}"

    return False, f"{model_id}: {err_str}"


def get_ordered_candidate_models(
    primary_model: Optional[str] = None,
    fallback_pool: Tuple[str, ...] = VERIFIED_CHAT_FALLBACK_SEQUENCE,
    rescue_models: Tuple[str, ...] = ("gemini-3.5-flash-lite", "gemini-helium", "gemini-4-hydrogen", "gemini-4-neon"),
) -> List[str]:
    """Builds an ordered, deduplicated list of healthy models with verified rescue fallbacks."""
    raw: List[str] = []
    norm_primary = normalize_model_name(primary_model, fallback="")
    if norm_primary:
        raw.append(norm_primary)
    for m in fallback_pool:
        nm = normalize_model_name(m, fallback="")
        if nm and nm not in raw:
            raw.append(nm)

    active = [m for m in raw if not is_model_unhealthy(m)]
    if not active:
        for rm in rescue_models:
            nrm = normalize_model_name(rm, fallback="")
            if nrm and nrm not in active:
                active.append(nrm)
    return active


def get_cached_genai_client(
    api_key: Optional[str],
    timeout_ms: int = 18000,
    max_attempts: int = 1,
    api_version: str = "v1",
) -> Optional[Any]:
    """Returns a cached, thread-safe Google GenAI client pinned to GA `v1` by default (`attempts=1`)."""
    key_clean = (api_key or "").strip()
    if not GENAI_AVAILABLE or not key_clean:
        return None

    key_sig = hashlib.sha256(key_clean.encode("utf-8")).hexdigest()[:16]
    cache_key = (key_sig, int(timeout_ms), int(max_attempts), str(api_version))
    with _CLIENT_CACHE_LOCK:
        existing = _CLIENT_CACHE.get(cache_key)
        if existing is not None:
            _CLIENT_CACHE.move_to_end(cache_key)
            return existing

    client = None
    http_opts_applied = False
    http_opts_supported = types is not None and hasattr(types, "HttpOptions")
    if http_opts_supported:
        try:
            if hasattr(types, "HttpRetryOptions"):
                http_opts = types.HttpOptions(
                    api_version=api_version,
                    timeout=timeout_ms,
                    retry_options=types.HttpRetryOptions(attempts=max_attempts),
                )
                client = genai.Client(api_key=key_clean, http_options=http_opts)
            else:
                client = genai.Client(
                    api_key=key_clean,
                    http_options=types.HttpOptions(api_version=api_version, timeout=timeout_ms),
                )
            http_opts_applied = client is not None
        except Exception:
            client = None
            http_opts_applied = False

    if client is None:
        try:
            client = genai.Client(api_key=key_clean)
        except Exception:
            return None
        # Do not cache a bare fallback client under a custom HttpOptions key if HttpOptions failed
        if http_opts_supported and not http_opts_applied:
            return client

    with _CLIENT_CACHE_LOCK:
        existing = _CLIENT_CACHE.get(cache_key)
        if existing is not None:
            _CLIENT_CACHE.move_to_end(cache_key)
            return existing
        _CLIENT_CACHE[cache_key] = client
        while len(_CLIENT_CACHE) > _CLIENT_CACHE_MAX_SIZE:
            _CLIENT_CACHE.popitem(last=False)
    return client


def _get_cached_thinking_depth() -> str:
    """Thread-safe 5-second TTL + mtime cache for thinking_depth in settings.json."""
    now_t = time.time()
    with _SETTINGS_CACHE_LOCK:
        if (now_t - _THINKING_DEPTH_CACHE["checked_at"]) < _SETTINGS_CACHE_TTL_SEC:
            return str(_THINKING_DEPTH_CACHE["value"])
        _THINKING_DEPTH_CACHE["checked_at"] = now_t
        cfg_path = os.path.join(_appdata_dir(), "settings.json")
        try:
            if not os.path.exists(cfg_path):
                _THINKING_DEPTH_CACHE["mtime"] = -1.0
                _THINKING_DEPTH_CACHE["value"] = "auto"
                return "auto"
            mtime = os.path.getmtime(cfg_path)
            if mtime == _THINKING_DEPTH_CACHE["mtime"]:
                return str(_THINKING_DEPTH_CACHE["value"])
            ui_cfg = atomic_read_json(cfg_path, default={})
            mode = str(ui_cfg.get("thinking_depth", "auto")).strip().lower() if isinstance(ui_cfg, dict) else "auto"
            _THINKING_DEPTH_CACHE["mtime"] = mtime
            _THINKING_DEPTH_CACHE["value"] = mode or "auto"
            return str(_THINKING_DEPTH_CACHE["value"])
        except Exception:
            return str(_THINKING_DEPTH_CACHE["value"] or "auto")


def select_adaptive_thinking_config(
    objective: str,
    depth_override: str = "",
    model_id: str = "",
) -> Optional[Any]:
    """Selects lightweight adaptive ThinkingConfig so simple chat stays sub-second while deep work gets rigor."""
    if not GENAI_AVAILABLE or types is None or not hasattr(types, "ThinkingConfig"):
        return None
    low_raw = (model_id or "").strip().lower()
    if low_raw.startswith("models/"):
        low_raw = low_raw[len("models/"):].strip()
    if low_raw.startswith("gemma-") or "transcribe" in low_raw:
        return None

    eff_model = normalize_model_name(low_raw, fallback=DEFAULT_FAST_MODEL)
    is_pro = _is_pro_model(eff_model)
    is_g4 = _is_gemini_4(eff_model)
    is_g3_plus = _is_gemini_3_or_newer(eff_model)

    mode = (depth_override or "").strip().lower()
    if not mode:
        mode = _get_cached_thinking_depth()

    low_obj = (objective or "").strip().lower()
    is_deep = bool(_DEEP_REASONING_RE.search(low_obj)) or len(low_obj) > 220

    wants_minimal = (
        any(w in mode for w in ("off", "none", "disable", "minimal"))
        or ("auto" in mode and not is_deep and len(low_obj) < 90)
    )

    if hasattr(types, "ThinkingLevel"):
        if wants_minimal:
            # Gemini 3+ leaves default MEDIUM/HIGH thinking enabled if ThinkingConfig is omitted (None).
            # Empirically verified: all Gemini 4 iterations & Pro 3.x require LOW as minimum (MINIMAL returns 400),
            # whereas Gemini 3 Flash/Flash-Lite support MINIMAL.
            if not is_g3_plus:
                return None
            minimal_lvl = getattr(types.ThinkingLevel, "MINIMAL", types.ThinkingLevel.LOW)
            lvl = types.ThinkingLevel.LOW if (is_g4 or is_pro) else minimal_lvl
        elif "xhigh" in mode:
            # Empirically verified: gemini-4-hydrogen & gemini-4-neon accept XHIGH; argon/carbon/3.x cap at HIGH.
            xhigh_lvl = getattr(types.ThinkingLevel, "XHIGH", types.ThinkingLevel.HIGH)
            lvl = xhigh_lvl if _supports_xhigh_thinking(eff_model) else types.ThinkingLevel.HIGH
        elif "high" in mode:
            lvl = types.ThinkingLevel.HIGH
        elif "medium" in mode:
            lvl = types.ThinkingLevel.MEDIUM
        elif "low" in mode:
            lvl = types.ThinkingLevel.LOW
        else:
            lvl = types.ThinkingLevel.MEDIUM if is_deep else types.ThinkingLevel.LOW
        try:
            return types.ThinkingConfig(thinking_level=lvl)
        except Exception:
            return None

    # Legacy thinking_budget fallback: NEVER send thinking_budget to gemini-3*, gemini-4*, or gemini-helium models
    if eff_model.startswith(("gemini-3", "gemini-4")) or eff_model == "gemini-helium":
        return None
    if wants_minimal:
        return None

    budget = 1024 if ("high" in mode or is_deep) else 256
    try:
        return types.ThinkingConfig(thinking_budget=budget)
    except Exception:
        return None
