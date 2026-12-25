"""
Bud_Genius 2.0 — Shared Light-Brain Context, Singletons & Model Credentials
Provides zero-cycle access to authoritative singletons (`DRIVE_SHARDS`, `TASK_HANDOVER`,
`GEMINI_PRO_SKILLS_REGISTRY`, `resolve_gemini_api_key`, `_create_genai_client`) across both
the Light Brain (`Bud_Genius_Engine.py`) and lazy-loaded `tools/*.py` domain plugins.
"""

from __future__ import annotations

import importlib.util as _importlib_util
import logging
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

_CONTEXT_LOGGER = logging.getLogger("bud_genius.core_context")

try:
    from .atomic_io import atomic_read_json, resolve_workspace_root
    from .hard_rail_kernel import RESILIENT_GOVERNANCE
    from .host_vitals import _get_budgenius_appdata_dir
    from .lifeos_cherrypick import LIFEOS_CHERRYPICK_SKILLS
    from .herdr_bridge import HERDR_BRIDGE_SKILL
    from .gemini_cost_router import (
        resolve_deterministic_gemini_api_key,
        resolve_production_api_version,
    )
    from .model_router import (
        DEFAULT_FAST_MODEL,
        GENAI_AVAILABLE,
        get_cached_genai_client,
        normalize_model_name,
        select_adaptive_thinking_config,
    )
    from .shard_storage import GoogleDriveMemoryShardManager
    from .skills_loader import LazySkillsRegistry
except ImportError:
    from atomic_io import atomic_read_json, resolve_workspace_root
    from hard_rail_kernel import RESILIENT_GOVERNANCE
    from host_vitals import _get_budgenius_appdata_dir
    from lifeos_cherrypick import LIFEOS_CHERRYPICK_SKILLS
    from herdr_bridge import HERDR_BRIDGE_SKILL
    from gemini_cost_router import (  # type: ignore
        resolve_deterministic_gemini_api_key,
        resolve_production_api_version,
    )
    from model_router import (
        DEFAULT_FAST_MODEL,
        GENAI_AVAILABLE,
        get_cached_genai_client,
        normalize_model_name,
        select_adaptive_thinking_config,
    )
    from shard_storage import GoogleDriveMemoryShardManager
    from skills_loader import LazySkillsRegistry

def _has_module_spec(mod_name: str) -> bool:
    try:
        return _importlib_util.find_spec(mod_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


LANGGRAPH_AVAILABLE: bool = _has_module_spec("langgraph.graph")
YOUTUBE_AVAILABLE: bool = _has_module_spec("youtube_transcript_api")
ANTIGRAVITY_SDK_AVAILABLE: bool = _has_module_spec("google.antigravity")


def _resolve_initial_gemini_model() -> str:
    env_m = (os.environ.get("BUD_GEMINI_MODEL") or "").strip()
    if env_m:
        return normalize_model_name(env_m, fallback=DEFAULT_FAST_MODEL)
    try:
        cfg_file = os.path.join(_get_budgenius_appdata_dir(), "settings.json")
        if os.path.isfile(cfg_file):
            cfg = atomic_read_json(cfg_file, default={})
            if isinstance(cfg, dict) and cfg.get("model"):
                return normalize_model_name(str(cfg["model"]), fallback=DEFAULT_FAST_MODEL)
    except Exception:
        pass
    return DEFAULT_FAST_MODEL


BUD_DEFAULT_MODEL: str = _resolve_initial_gemini_model()
GEMINI_PRO_MODEL: str = BUD_DEFAULT_MODEL


def resolve_gemini_api_key() -> Optional[str]:
    """Resolves the active Google Gemini API key with strict deterministic precedence:
    `GEMINI_API_KEY` -> `GOOGLE_API_KEY` -> `settings.json` -> `.env` (`GEMINI_API_KEY` before `GOOGLE_API_KEY`),
    never logging secret values."""
    return resolve_deterministic_gemini_api_key(
        appdata_dir=_get_budgenius_appdata_dir(),
        workspace_root=resolve_workspace_root(),
        settings_reader=lambda fp: atomic_read_json(fp, default={}),
    )


def _create_genai_client(
    api_key: Optional[str] = None,
    timeout_ms: int = 18000,
    max_attempts: int = 1,
    *,
    model_id: str = "",
    experimental: bool = False,
    api_version: Optional[str] = None,
) -> Optional[Any]:
    resolved = (api_key or "").strip() or resolve_gemini_api_key()
    if not GENAI_AVAILABLE or not resolved:
        return None
    ver = api_version or resolve_production_api_version(model_id, experimental=experimental)
    return get_cached_genai_client(
        resolved,
        timeout_ms=timeout_ms,
        max_attempts=max_attempts,
        api_version=ver,
    )


# Authoritative 500 GB Google Drive + Local WAL SQLite Memory Shard Singleton
DRIVE_SHARDS = GoogleDriveMemoryShardManager()
RESILIENT_GOVERNANCE.bind_shard_recorder(DRIVE_SHARDS.record)

# Authoritative Two-Tier Lazy Markdown Skills Registry (`skills/skills_index.json` + lazy `.md` load)
GEMINI_PRO_SKILLS_REGISTRY = LazySkillsRegistry()
for _cp_slug, _cp_meta in LIFEOS_CHERRYPICK_SKILLS.items():
    if _cp_slug not in GEMINI_PRO_SKILLS_REGISTRY:
        GEMINI_PRO_SKILLS_REGISTRY[_cp_slug] = _cp_meta
for _hb_slug, _hb_meta in HERDR_BRIDGE_SKILL.items():
    if _hb_slug not in GEMINI_PRO_SKILLS_REGISTRY:
        GEMINI_PRO_SKILLS_REGISTRY[_hb_slug] = _hb_meta


_LEARNED_SKILLS_MTIME: float = -1.0


def _load_persisted_learned_skills(force: bool = False) -> None:
    """Syncs any legacy %LOCALAPPDATA%\\BudGenius\\learned_skills.json entries into LazySkillsRegistry."""
    global _LEARNED_SKILLS_MTIME
    learned_file = os.path.join(_get_budgenius_appdata_dir(), "learned_skills.json")
    if os.path.exists(learned_file):
        try:
            mtime = os.path.getmtime(learned_file)
            if not force and mtime == _LEARNED_SKILLS_MTIME:
                return
            data = atomic_read_json(learned_file, default={})
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, dict) and "title" in v and k not in GEMINI_PRO_SKILLS_REGISTRY:
                        GEMINI_PRO_SKILLS_REGISTRY.register_and_persist_skill(k, v, is_learned=True)
                _LEARNED_SKILLS_MTIME = mtime
        except Exception:
            pass


_load_persisted_learned_skills(force=True)


class TaskHandoverManager:
    """Manages seamless cross-task, sub-agent, and multi-turn artifact handover across Bud_Genius."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.last_directive: str = ""
        self.last_tool: str = ""
        self.last_output: str = ""
        self.last_artifacts: List[str] = []
        self.handover_history: List[Dict[str, Any]] = []

    @staticmethod
    def extract_artifacts(text: str) -> List[str]:
        if not text:
            return []
        matches = re.findall(
            r'((?:[A-Za-z]:[\\/]|/)[^\s`\'"<>|\*\?\n\r]+?\.(?:pdf|svg|png|dxf|step|stp|fcstd|stl|html|md|py|json|docx|pptx|txt|wav))',
            str(text),
            flags=re.IGNORECASE,
        )
        seen: List[str] = []
        for m in matches:
            clean = os.path.normpath(m.strip("`.,;:)"))
            if clean not in seen:
                seen.append(clean)
        return seen

    def record_handover(
        self,
        directive: str,
        tool_name: str,
        output: str,
        conv_id: str = "",
        checkpoint_id: str = "",
    ) -> Dict[str, Any]:
        artifacts = self.extract_artifacts(output)
        with self._lock:
            self.last_directive = directive
            self.last_tool = tool_name
            self.last_output = output
            if artifacts:
                self.last_artifacts = artifacts
            entry = {
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "conv_id": conv_id,
                "directive": directive[:200],
                "tool": tool_name,
                "artifacts": artifacts,
                "output_excerpt": (output or "")[:360],
                "checkpoint_id": checkpoint_id,
            }
            self.handover_history.append(entry)
            if len(self.handover_history) > 40:
                self.handover_history = self.handover_history[-40:]
        try:
            DRIVE_SHARDS.record("SHARD-02", "latest_task_handover", entry)
        except Exception as sh_err:
            _CONTEXT_LOGGER.debug("Deferred SHARD-02 handover record: %s", sh_err)
        return entry

    def get_latest_artifact(self, extensions: Optional[Tuple[str, ...]] = None) -> str:
        with self._lock:
            candidates = list(self.last_artifacts)
            for item in reversed(self.handover_history):
                for art in item.get("artifacts", []):
                    if art not in candidates:
                        candidates.append(art)
        for art in candidates:
            if extensions and not art.lower().endswith(extensions):
                continue
            if os.path.exists(art):
                return art
        return candidates[0] if (candidates and not extensions) else (
            next((c for c in candidates if c.lower().endswith(extensions)), "") if extensions else ""
        )

    def get_context_summary(self) -> str:
        with self._lock:
            if not self.last_directive and not self.last_output:
                return ""
            arts = ", ".join(self.last_artifacts[:4]) if self.last_artifacts else "None"
            return (
                f"Active Task Handover Context:\n"
                f"- Prior Directive: {self.last_directive[:160]}\n"
                f"- Prior Tool / Node: {self.last_tool}\n"
                f"- Prior Artifacts: {arts}\n"
                f"- Prior Output Digest: {(self.last_output or '')[:320]}"
            )


TASK_HANDOVER = TaskHandoverManager()


def _get_persistent_memory_path() -> str:
    env_p = (os.environ.get("BUD_PERSISTENT_MEMORY_PATH") or "").strip().strip("\"' ")
    if env_p:
        return os.path.abspath(env_p)
    app_dir = _get_budgenius_appdata_dir()
    cfg = atomic_read_json(os.path.join(app_dir, "settings.json"), default={})
    if isinstance(cfg, dict) and cfg.get("persistent_memory_path"):
        return os.path.abspath(str(cfg["persistent_memory_path"]).strip())
    return os.path.join(app_dir, "persistent_memory.json")


def _get_latest_artifact_state_path() -> str:
    env_p = (os.environ.get("BUD_LATEST_ARTIFACT_PATH") or "").strip().strip("\"' ")
    if env_p:
        return os.path.abspath(env_p)
    app_dir = _get_budgenius_appdata_dir()
    cfg = atomic_read_json(os.path.join(app_dir, "settings.json"), default={})
    if isinstance(cfg, dict) and cfg.get("latest_artifact_path"):
        return os.path.abspath(str(cfg["latest_artifact_path"]).strip())
    return os.path.join(app_dir, "latest_artifact.json")


def _load_project_and_memory_context() -> str:
    parts: List[str] = []
    mem_path = _get_persistent_memory_path()
    mem_data = atomic_read_json(mem_path, default={})
    if isinstance(mem_data, dict):
        facts = mem_data.get("facts", mem_data)
        if isinstance(facts, dict) and facts:
            fact_lines = [f"- {k}: {str(v)[:140]}" for k, v in list(facts.items())[-12:]]
            parts.append("Persistent User & Project Memory:\n" + "\n".join(fact_lines))
    ws_root = resolve_workspace_root()
    for md_name in ("BUDGENIUS.md", "GEMINI.md", os.path.join(".agents", "rules", "BUDGENIUS_IDE_RULES.md")):
        p = os.path.join(ws_root, md_name)
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    parts.append(f"Workspace Context ({md_name}):\n{f.read(800)}")
            except Exception as md_err:
                _CONTEXT_LOGGER.debug("Workspace markdown context read skipped for '%s': %s", md_name, md_err)
    return "\n\n".join(parts)


def _select_gemini_thinking_config(objective: str, depth_override: str = "", model_id: str = "") -> Optional[Any]:
    return select_adaptive_thinking_config(objective, depth_override=depth_override, model_id=model_id)
