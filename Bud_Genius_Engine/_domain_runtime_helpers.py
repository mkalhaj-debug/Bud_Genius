"""
Bud_Genius 2.0 — Neutral Domain Runtime Helpers (`_domain_runtime_helpers.py`)
Shared lightweight runtime utilities (`_appdata_dir`, `_engine_attr`, `_record_handover`,
`_publish_canvas_artifact`, and `_run_gemini_text`) decoupled from heavy media/video
modules while honoring `BUD_APPDATA_DIR` uniformly with `resolve_budgenius_appdata_root()`.
"""

from __future__ import annotations

import importlib
import os
import re
from typing import Any, List, Optional

try:
    from .atomic_io import resolve_tool_output_dir
    from .model_router import normalize_model_name
    from .runtime_security_shields import get_budgenius_logger, resolve_budgenius_appdata_root
except ImportError:
    from atomic_io import resolve_tool_output_dir  # type: ignore
    from model_router import normalize_model_name  # type: ignore
    from runtime_security_shields import get_budgenius_logger, resolve_budgenius_appdata_root  # type: ignore

_DOMAIN_HELPER_LOGGER = get_budgenius_logger("domain_runtime_helpers")


def _engine_attr(name: str, default: Any = None) -> Any:
    """Lazily resolves symbols from `Bud_Genius_Engine.Bud_Genius_Engine` without circular imports."""
    for mod_name in ("Bud_Genius_Engine.Bud_Genius_Engine", "Bud_Genius_Engine"):
        try:
            mod = importlib.import_module(mod_name)
            if hasattr(mod, name):
                return getattr(mod, name)
        except Exception:
            continue
    return default


def _appdata_dir() -> str:
    """Resolves and ensures the user-local BudGenius AppData directory (honoring `BUD_APPDATA_DIR`)."""
    path = resolve_budgenius_appdata_root()
    os.makedirs(path, exist_ok=True)
    return path


def _record_handover(directive: str, tool_name: str, output: str) -> None:
    handover = _engine_attr("TASK_HANDOVER")
    if handover is not None and hasattr(handover, "record_handover"):
        try:
            handover.record_handover(directive, tool_name, output)
        except Exception as exc:
            _DOMAIN_HELPER_LOGGER.debug("Handover record skipped for %s: %s", tool_name, exc)


def _publish_canvas_artifact(title: str, artifact_type: str, content: str) -> str:
    fn = _engine_attr("create_interactive_artifact")
    if callable(fn):
        try:
            return str(fn(title=title, artifact_type=artifact_type, content=content))
        except Exception as exc:
            _DOMAIN_HELPER_LOGGER.debug("create_interactive_artifact fallback engaged: %s", exc)
    art_dir = resolve_tool_output_dir("Canvas_Artifacts")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", title[:40]).strip("_").lower() or "artifact"
    fp = os.path.join(art_dir, f"{slug}.{artifact_type}")
    with open(fp, "w", encoding="utf-8") as f:
        f.write(content)
    return fp


def _run_gemini_text(
    prompt: str,
    preferred_models: Optional[List[str]] = None,
    thinking: bool = False,
) -> Optional[str]:
    resolve_key = _engine_attr("resolve_gemini_api_key")
    create_client = _engine_attr("_create_genai_client")
    is_unhealthy = _engine_attr("_is_model_unhealthy")
    mark_unhealthy = _engine_attr("_mark_model_unhealthy")
    if not callable(resolve_key) or not callable(create_client):
        return None
    key = resolve_key()
    if not key:
        return None
    try:
        from google.genai import types as gtypes
    except Exception:
        gtypes = None

    candidates = preferred_models or [
        "gemini-4-hydrogen",
        "gemini-4-neon",
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemma-4-26b-a4b-it",
    ]
    seen = set()
    for raw_m in candidates:
        m = normalize_model_name(raw_m) if raw_m else ""
        if not m or m in seen:
            continue
        seen.add(m)
        if callable(is_unhealthy) and is_unhealthy(m):
            continue
        try:
            low_m = m.lower()
            is_gemma = low_m.startswith("gemma-")
            is_heavy = ("-pro" in low_m) or (low_m in ("gemini-4-carbon", "gemini-4-neon"))
            req_timeout_ms = 55000 if (thinking or is_heavy) else (25000 if low_m.startswith("gemini-4") else 18000)
            client = create_client(key, timeout_ms=req_timeout_ms, max_attempts=1)
            cfg = None
            if (
                not is_gemma
                and gtypes is not None
                and hasattr(gtypes, "ThinkingConfig")
                and hasattr(gtypes, "ThinkingLevel")
            ):
                try:
                    if thinking:
                        lvl = gtypes.ThinkingLevel.HIGH
                    elif low_m.startswith("gemini-4") or "-pro" in low_m:
                        lvl = gtypes.ThinkingLevel.LOW
                    elif low_m.startswith("gemini-3") or low_m == "gemini-flash-lite-latest":
                        lvl = getattr(gtypes.ThinkingLevel, "MINIMAL", gtypes.ThinkingLevel.LOW)
                    else:
                        lvl = None
                    if lvl is not None:
                        cfg = gtypes.GenerateContentConfig(
                            thinking_config=gtypes.ThinkingConfig(thinking_level=lvl)
                        )
                except Exception:
                    cfg = None
            resp = (
                client.models.generate_content(model=m, contents=prompt, config=cfg)
                if cfg
                else client.models.generate_content(model=m, contents=prompt)
            )
            if resp and getattr(resp, "text", None):
                return resp.text.strip()
        except Exception as exc:
            err_s = str(exc)
            if callable(mark_unhealthy) and any(
                k in err_s
                for k in (
                    "429",
                    "503",
                    "504",
                    "RESOURCE_EXHAUSTED",
                    "UNAVAILABLE",
                    "DEADLINE_EXCEEDED",
                    "timeout",
                    "timed out",
                )
            ):
                mark_unhealthy(m, 300.0)
            continue
    return None


__all__ = [
    "_appdata_dir",
    "_engine_attr",
    "_publish_canvas_artifact",
    "_record_handover",
    "_run_gemini_text",
]
