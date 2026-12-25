"""
Bud_Genius 2.0 — Cherry-Picked LifeOS Capabilities & Public Cognitive Frameworks
Native Pure-Gemini & Hard-Rail Doctrine Re-Engineering.

Attribution:
  Architectural ideas and cognitive skill frameworks selectively adapted from
  MIT-licensed concepts in danielmiessler/LifeOS (Copyright (c) 2025-2026 Daniel Miessler):
    - TELOS Personal Context & Current -> Ideal State Spine (with timestamped backups & changelog)
    - Live Capability Doctor & Persistent Decline Registry (Doctor / PulseHealth pattern)
    - Read-Only Conflict & Integrity Scanner (ScanConflicts pattern)
    - Defensive Estate Threat Modeling & Scored Risk Register (ThreatModel pattern)
    - High-Leverage Cognitive Frameworks: FirstPrinciples, RedTeam, Council,
      ExtractWisdom / ExtractAlpha, RootCauseAnalysis, SystemsThinking
    - Reversible Quarantine Asset Removal (move-never-delete Uninstall pattern)

Strict Bud_Genius Invariants Enforced:
  1. Pure Google Gemini Backbone — zero OpenAI or Anthropic SDK imports/dependencies.
  2. Engineering Resilient Intelligence Hard-Rail Doctrine (Mohammed Al-Haj Khalil / mkalhaj):
     all tools gated by @require_hard_rail_clearance, protected kernel files immutable,
     Rules 4-6 IP/Data Sovereignty enforced, 50% diagnostic floor & 80% safe halting preserved.
  3. Zero Split-Brain Storage — TELOS & ThreatModel state lives in %LOCALAPPDATA%\\BudGenius
     and mirrors additively into SIP-10 Shards (Shard_1, Shard_2, Shard_7) & Google Drive;
     structurally refuses writing private personal/security data into workspace or skills trees.
  4. Strict "DO NOT SHOW YOUR WORK" user-facing synthesis output (no forced banners/PUA icons).
"""

import ast
import importlib.util
import json
import os
import platform
import re
import shutil
import socket
import sys
import threading
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

try:
    from .atomic_io import atomic_read_json, atomic_write_json, resolve_workspace_root
    from .hard_rail_kernel import (
        PROTECTED_KERNEL_FILES,
        RESILIENT_GOVERNANCE,
        assert_target_not_protected,
        require_hard_rail_clearance,
        verify_kernel_integrity,
    )
    from .instinct_whatsapp_hardrail import SIP10_SHARDS
    from .runtime_security_shields import assert_path_not_secret_or_restricted
    from .untrusted_ingress_guard import frame_untrusted_payload
    from .video_capabilities import _appdata_dir, _engine_attr, _record_handover, _run_gemini_text
except ImportError:
    from atomic_io import atomic_read_json, atomic_write_json, resolve_workspace_root
    from hard_rail_kernel import (
        PROTECTED_KERNEL_FILES,
        RESILIENT_GOVERNANCE,
        assert_target_not_protected,
        require_hard_rail_clearance,
        verify_kernel_integrity,
    )
    from instinct_whatsapp_hardrail import SIP10_SHARDS
    from runtime_security_shields import assert_path_not_secret_or_restricted
    from untrusted_ingress_guard import frame_untrusted_payload
    from video_capabilities import _appdata_dir, _engine_attr, _record_handover, _run_gemini_text


# ==============================================================================
# 0. Shared Sovereignty & Security Helpers
# ==============================================================================

_TELOS_DIMENSIONS = (
    "health",
    "money",
    "freedom",
    "creative",
    "relationships",
    "rhythms",
    "infrastructure",
)

_TELOS_SECTIONS = (
    "mission",
    "current_state",
    "ideal_state",
    "problems",
    "goals",
    "challenges",
    "strategies",
    "beliefs",
    "models",
    "projects",
    "sparks",
    "learned",
)

_SECRET_LEAK_PATTERN = re.compile(
    r"(?:AIza[0-9A-Za-z\-_]{25,}|sk-[A-Za-z0-9\-_]{20,}|ghp_[A-Za-z0-9]{30,}|"
    r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]+ PRIVATE KEY-----)",
    re.IGNORECASE,
)


def _assert_private_data_outside_workspace(target_dir: str) -> None:
    """Data-sovereignty gate (inspired by LifeOS TELOS/ThreatModel):
    Structurally refuses placing private personal or threat-model data inside the
    code workspace or any .agents/skills directory so it cannot leak into git/public repos.
    """
    abs_target = os.path.abspath(target_dir)
    norm_low = abs_target.replace("\\", "/").lower()
    if "/.agents/skills" in norm_low or norm_low.endswith("/skills") or "/skills/" in norm_low:
        raise PermissionError(
            f"[DATA SOVEREIGNTY GATE] Refusing to store private data inside skills directory: '{abs_target}'."
        )
    try:
        ws_root = os.path.abspath(resolve_workspace_root())
        if os.path.commonpath([abs_target, ws_root]) == ws_root:
            raise PermissionError(
                f"[DATA SOVEREIGNTY GATE] Private TELOS/Security data must reside outside workspace '{ws_root}'."
            )
    except ValueError:
        pass


def _redact_inline_secrets(text: str) -> str:
    """Redacts accidental inline API keys or private key blocks before persistence."""
    if not text:
        return ""
    return _SECRET_LEAK_PATTERN.sub("[REDACTED_CREDENTIAL_USE_ENV_VAR_NAME]", str(text))


def _check_tcp_port(host: str, port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


_TS_FORBIDDEN_IMPORT_RE = re.compile(
    r"""(?:import\s+(?:[\s\S]*?\s+from\s+)?|require\s*\(\s*)['"]((?:@anthropic-ai|@openai)/[^'"]+|openai|anthropic|claude[_-]agent[_-]sdk)['"]""",
    re.IGNORECASE,
)


def _strip_ts_comments(src: str) -> str:
    """Strips /* ... */ and // comments from TypeScript source before import scanning."""
    no_block = re.sub(r"/\*[\s\S]*?\*/", "", src)
    return re.sub(r"//[^\n]*", "", no_block)


def _scan_pure_gemini_compliance(ws_root: str) -> Dict[str, Any]:
    """AST + TypeScript import gate verifying zero OpenAI/Anthropic imports across
    Layer 1 (Bud_Genius_Engine/), Layer 2 (root UI/daemons/bridges),
    Layer 3 (tests), and Layer 5 (augmented_apps/ Python & TypeScript).
    """
    forbidden_roots = {"openai", "anthropic", "claude_agent_sdk"}
    skip_dirs = {
        ".git", "__pycache__", "node_modules", ".venv", "venv",
        "artifacts", "cad_output", ".pytest_cache", "_preserved_versions",
        "dist", "build",
    }
    violations: List[Dict[str, Any]] = []
    files_scanned = 0
    py_scanned = 0
    ts_scanned = 0

    candidate_files: List[str] = []
    # Layer 1: Bud_Genius_Engine/*.py
    engine_dir = os.path.join(ws_root, "Bud_Genius_Engine")
    if os.path.isdir(engine_dir):
        for fn in sorted(os.listdir(engine_dir)):
            if fn.endswith(".py"):
                candidate_files.append(os.path.join(engine_dir, fn))

    # Layer 2 & Layer 3: Root .py / .ts / .tsx files (daemons, UI, bridges, tests)
    if os.path.isdir(ws_root):
        for fn in sorted(os.listdir(ws_root)):
            fp = os.path.join(ws_root, fn)
            if os.path.isfile(fp) and fn.endswith((".py", ".ts", ".tsx")):
                candidate_files.append(fp)

    # Layer 5: augmented_apps/ (Python & TypeScript)
    aug_dir = os.path.join(ws_root, "augmented_apps")
    if os.path.isdir(aug_dir):
        for dirpath, dirnames, filenames in os.walk(aug_dir):
            dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs)
            for fn in sorted(filenames):
                if fn.endswith((".py", ".ts", ".tsx")):
                    candidate_files.append(os.path.join(dirpath, fn))

    seen_paths = set()
    for fp in candidate_files:
        norm_fp = os.path.normcase(os.path.abspath(fp))
        if norm_fp in seen_paths:
            continue
        seen_paths.add(norm_fp)
        rel_label = os.path.relpath(fp, ws_root).replace("\\", "/")
        files_scanned += 1

        if fp.endswith(".py"):
            py_scanned += 1
            try:
                with open(fp, "r", encoding="utf-8", errors="ignore") as src_f:
                    src = src_f.read()
                tree = ast.parse(src, filename=fp)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            root_mod = (alias.name or "").split(".")[0].lower()
                            if root_mod in forbidden_roots:
                                violations.append({"file": rel_label, "line": node.lineno, "import": alias.name})
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        root_mod = node.module.split(".")[0].lower()
                        if root_mod in forbidden_roots:
                            violations.append({"file": rel_label, "line": node.lineno, "import": node.module})
            except Exception as exc:
                violations.append({"file": rel_label, "line": 0, "import": f"ast_error: {str(exc)[:100]}"})
        else:
            ts_scanned += 1
            try:
                with open(fp, "r", encoding="utf-8", errors="ignore") as src_f:
                    raw_ts = src_f.read()
                cleaned_ts = _strip_ts_comments(raw_ts)
                for m in _TS_FORBIDDEN_IMPORT_RE.finditer(cleaned_ts):
                    line_no = cleaned_ts[:m.start()].count("\n") + 1
                    violations.append({"file": rel_label, "line": line_no, "import": m.group(1)})
            except Exception as exc:
                violations.append({"file": rel_label, "line": 0, "import": f"ts_scan_error: {str(exc)[:100]}"})

    return {
        "compliant": len(violations) == 0,
        "files_scanned": files_scanned,
        "python_files_scanned": py_scanned,
        "typescript_files_scanned": ts_scanned,
        "violations": violations,
    }


def _compute_risk_level(score: int) -> str:
    if score >= 15:
        return "CRITICAL"
    if score >= 10:
        return "HIGH"
    if score >= 5:
        return "MEDIUM"
    return "LOW"


# ==============================================================================
# 1. TELOS Personal Context & Current -> Ideal State Spine (SIP-10 Synced)
# ==============================================================================

class TELOSManager:
    """Manages personal TELOS (Current State -> Ideal State, Mission, Goals, Strategies,
    Beliefs, Challenges, Projects, Risks) under %LOCALAPPDATA%\\BudGenius\\TELOS with
    timestamped pre-write backups, append-only changelog, and additive SIP-10 shard sync.
    """

    def __init__(self, data_dir: Optional[str] = None) -> None:
        self._lock = threading.RLock()
        self.root_dir = os.path.abspath(data_dir or os.path.join(_appdata_dir(), "TELOS"))
        _assert_private_data_outside_workspace(self.root_dir)
        self.backups_dir = os.path.join(self.root_dir, "Backups")
        self.profile_path = os.path.join(self.root_dir, "telos_profile.json")
        self.markdown_path = os.path.join(self.root_dir, "TELOS.md")
        self.changelog_path = os.path.join(self.root_dir, "updates.md")
        os.makedirs(self.root_dir, exist_ok=True)
        os.makedirs(self.backups_dir, exist_ok=True)
        self._ensure_initialized()

    def _default_profile(self) -> Dict[str, Any]:
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        return {
            "schema": "BUD_GENIUS_TELOS_V1",
            "attribution": "Adapted from MIT-licensed LifeOS TELOS concept for Bud_Genius 2.0",
            "principal": os.environ.get("USERNAME", "MK-Al-Haj"),
            "host": os.environ.get("COMPUTERNAME", "MK-PC"),
            "created_at": now,
            "updated_at": now,
            "dimensions": {
                dim: {
                    "current_pct": 50,
                    "ideal_pct": 100,
                    "current_summary": "Baseline active — run /telos update to refine",
                    "ideal_summary": "Target Ideal State pending principal calibration",
                    "updated_at": now,
                }
                for dim in _TELOS_DIMENSIONS
            },
            "sections": {sec: [] for sec in _TELOS_SECTIONS},
            "risks": [],
        }

    def _ensure_initialized(self) -> None:
        with self._lock:
            if not os.path.isfile(self.profile_path):
                profile = self._default_profile()
                atomic_write_json(self.profile_path, profile)
                self._render_markdown(profile)
                self._append_changelog("Initialized Bud_Genius TELOS Spine (schema BUD_GENIUS_TELOS_V1).")
                self._sync_to_sip10(profile)

    def _backup_before_write(self, tag: str = "update") -> str:
        ts = time.strftime("%Y%m%d_%H%M%S")
        snap_name = f"telos_profile.{tag}-{ts}-{int(time.time() * 1000) % 1000:03d}.json"
        snap_path = os.path.join(self.backups_dir, snap_name)
        if os.path.isfile(self.profile_path):
            shutil.copy2(self.profile_path, snap_path)
        return snap_path

    def _append_changelog(self, entry: str) -> None:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        header_needed = not os.path.isfile(self.changelog_path)
        with open(self.changelog_path, "a", encoding="utf-8") as cf:
            if header_needed:
                cf.write("# Bud_Genius TELOS Changelog\n\n")
            cf.write(f"- `{ts}` — {_redact_inline_secrets(entry)}\n")

    def _render_markdown(self, profile: Dict[str, Any]) -> None:
        lines = [
            f"# TELOS — {profile.get('principal', 'Principal')}",
            f"_Updated: {profile.get('updated_at', '')} | Host: {profile.get('host', 'MK-PC')} | Schema: {profile.get('schema')}_",
            "",
            "## Current State -> Ideal State Dimensions",
            "",
            "| Dimension | Current % | Ideal % | Gap | Current Summary | Ideal Summary |",
            "|---|---:|---:|---:|---|---|",
        ]
        for dim, info in (profile.get("dimensions") or {}).items():
            c_pct = int(info.get("current_pct", 0))
            i_pct = int(info.get("ideal_pct", 100))
            gap = max(0, i_pct - c_pct)
            lines.append(
                f"| `{dim}` | {c_pct}% | {i_pct}% | {gap}% | "
                f"{info.get('current_summary', '')} | {info.get('ideal_summary', '')} |"
            )
        lines.append("")
        sections = profile.get("sections") or {}
        for sec in _TELOS_SECTIONS:
            items = sections.get(sec) or []
            lines.append(f"## {sec.replace('_', ' ').title()}")
            if not items:
                lines.append("- _(None recorded yet)_")
            else:
                for idx, it in enumerate(items, 1):
                    if isinstance(it, dict):
                        lines.append(f"- **{sec[0].upper()}{idx}:** {it.get('text', '')} _(added {it.get('added_at', '')})_")
                    else:
                        lines.append(f"- **{sec[0].upper()}{idx}:** {it}")
            lines.append("")
        risks = profile.get("risks") or []
        lines.append("## Personal & Strategic Risk Register (Likelihood x Impact)")
        if not risks:
            lines.append("- _(No TELOS risks registered yet)_")
        else:
            for r in risks:
                lines.append(
                    f"- **{r.get('id')} [{r.get('level')} {r.get('score')}/25]** ({r.get('domain')}): "
                    f"{r.get('scenario')} | prevent=`{r.get('prevent')}` detect=`{r.get('detect')}` respond=`{r.get('respond')}`"
                )
        lines.append("")
        tmp_md = self.markdown_path + ".tmp"
        with open(tmp_md, "w", encoding="utf-8") as mf:
            mf.write("\n".join(lines))
        os.replace(tmp_md, self.markdown_path)

    def _sync_to_sip10(self, profile: Dict[str, Any]) -> None:
        """Additive mirror into SIP-10 Shards (Shard_1 Identity, Shard_2 Anchors, Shard_7 Strategy)."""
        try:
            sections = profile.get("sections") or {}
            SIP10_SHARDS.write_record("Shard_1", "telos_identity_mission", {
                "principal": profile.get("principal"),
                "mission": sections.get("mission", []),
                "beliefs": sections.get("beliefs", []),
                "models": sections.get("models", []),
                "updated_at": profile.get("updated_at"),
            })
            SIP10_SHARDS.write_record("Shard_2", "telos_state_dimensions", {
                "dimensions": profile.get("dimensions", {}),
                "current_state": sections.get("current_state", []),
                "ideal_state": sections.get("ideal_state", []),
                "updated_at": profile.get("updated_at"),
            })
            SIP10_SHARDS.write_record("Shard_7", "telos_strategy_and_risks", {
                "problems": sections.get("problems", []),
                "goals": sections.get("goals", []),
                "challenges": sections.get("challenges", []),
                "strategies": sections.get("strategies", []),
                "projects": sections.get("projects", []),
                "risks": profile.get("risks", []),
                "updated_at": profile.get("updated_at"),
            })
        except Exception:
            pass

    def load(self) -> Dict[str, Any]:
        with self._lock:
            self._ensure_initialized()
            data = atomic_read_json(self.profile_path, default=None)
            return data if isinstance(data, dict) else self._default_profile()

    def add_section_item(self, section: str, item_text: str) -> Dict[str, Any]:
        sec = (section or "goals").strip().lower().replace("-", "_").replace(" ", "_")
        if sec not in _TELOS_SECTIONS:
            raise ValueError(f"Unsupported TELOS section '{section}'. Valid: {', '.join(_TELOS_SECTIONS)}")
        clean_text = _redact_inline_secrets((item_text or "").strip())
        if not clean_text:
            raise ValueError("TELOS item text cannot be empty.")
        with self._lock:
            profile = self.load()
            backup = self._backup_before_write(f"sec_{sec}")
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            profile.setdefault("sections", {}).setdefault(sec, [])
            existing_texts = {
                (x.get("text") if isinstance(x, dict) else str(x)).strip().lower()
                for x in profile["sections"][sec]
            }
            if clean_text.lower() not in existing_texts:
                profile["sections"][sec].append({"text": clean_text, "added_at": now})
            profile["updated_at"] = now
            atomic_write_json(self.profile_path, profile)
            self._render_markdown(profile)
            self._append_changelog(f"Added item to `{sec}`: {clean_text[:120]}")
            self._sync_to_sip10(profile)
            return {"section": sec, "count": len(profile["sections"][sec]), "backup": backup, "updated_at": now}

    def update_dimension(
        self,
        dimension: str,
        current_pct: int = -1,
        ideal_pct: int = -1,
        current_summary: str = "",
        ideal_summary: str = "",
    ) -> Dict[str, Any]:
        dim = (dimension or "").strip().lower()
        if dim not in _TELOS_DIMENSIONS:
            raise ValueError(f"Unsupported TELOS dimension '{dimension}'. Valid: {', '.join(_TELOS_DIMENSIONS)}")
        with self._lock:
            profile = self.load()
            backup = self._backup_before_write(f"dim_{dim}")
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            entry = profile.setdefault("dimensions", {}).setdefault(dim, {
                "current_pct": 50, "ideal_pct": 100, "current_summary": "", "ideal_summary": "", "updated_at": now
            })
            if 0 <= current_pct <= 100:
                entry["current_pct"] = int(current_pct)
            if 0 <= ideal_pct <= 100:
                entry["ideal_pct"] = int(ideal_pct)
            if current_summary.strip():
                entry["current_summary"] = _redact_inline_secrets(current_summary.strip())
            if ideal_summary.strip():
                entry["ideal_summary"] = _redact_inline_secrets(ideal_summary.strip())
            entry["updated_at"] = now
            profile["updated_at"] = now
            atomic_write_json(self.profile_path, profile)
            self._render_markdown(profile)
            self._append_changelog(f"Updated dimension `{dim}` (current={entry['current_pct']}%, ideal={entry['ideal_pct']}%).")
            self._sync_to_sip10(profile)
            return {"dimension": dim, "state": entry, "backup": backup}

    def add_risk(
        self,
        scenario: str,
        domain: str = "security",
        likelihood: int = 3,
        impact: int = 4,
        prevent: str = "partial",
        detect: str = "partial",
        respond: str = "none",
    ) -> Dict[str, Any]:
        clean_scen = _redact_inline_secrets((scenario or "").strip())
        if not clean_scen:
            raise ValueError("Risk scenario cannot be empty.")
        lk = max(1, min(5, int(likelihood)))
        im = max(1, min(5, int(impact)))
        score = lk * im
        level = _compute_risk_level(score)
        with self._lock:
            profile = self.load()
            backup = self._backup_before_write("risk")
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            risks = profile.setdefault("risks", [])
            rid = f"R{len(risks):02d}"
            row = {
                "id": rid,
                "domain": (domain or "security").strip().lower(),
                "scenario": clean_scen,
                "likelihood": lk,
                "impact": im,
                "score": score,
                "level": level,
                "prevent": prevent,
                "detect": detect,
                "respond": respond,
                "added_at": now,
            }
            risks.append(row)
            profile["updated_at"] = now
            atomic_write_json(self.profile_path, profile)
            self._render_markdown(profile)
            self._append_changelog(f"Added TELOS risk `{rid}` ({level} {score}/25): {clean_scen[:100]}")
            self._sync_to_sip10(profile)
            return {"risk": row, "backup": backup}

    def gap_analysis(self) -> Dict[str, Any]:
        profile = self.load()
        dims = profile.get("dimensions") or {}
        ranked: List[Dict[str, Any]] = []
        total_cur = 0
        total_ideal = 0
        for dim, info in dims.items():
            cur = int(info.get("current_pct", 0))
            idl = int(info.get("ideal_pct", 100))
            gap = max(0, idl - cur)
            total_cur += cur
            total_ideal += max(1, idl)
            ranked.append({
                "dimension": dim,
                "current_pct": cur,
                "ideal_pct": idl,
                "gap": gap,
                "current_summary": info.get("current_summary", ""),
                "ideal_summary": info.get("ideal_summary", ""),
            })
        ranked.sort(key=lambda x: x["gap"], reverse=True)
        overall_pct = round((total_cur / max(1, total_ideal)) * 100.0, 1)
        sections = profile.get("sections") or {}
        chain_counts = {
            "problems": len(sections.get("problems", [])),
            "goals": len(sections.get("goals", [])),
            "strategies": len(sections.get("strategies", [])),
            "projects": len(sections.get("projects", [])),
        }
        high_risks = [r for r in (profile.get("risks") or []) if int(r.get("score", 0)) >= 10]
        return {
            "overall_alignment_pct": overall_pct,
            "top_gaps": ranked[:3],
            "all_dimensions": ranked,
            "dependency_chain": chain_counts,
            "high_or_critical_risks": high_risks,
        }


TELOS_SPINE = TELOSManager()


@require_hard_rail_clearance("manage_telos_profile", high_impact=False)
def manage_telos_profile(
    action: str = "status",
    section: str = "goals",
    content: str = "",
    dimension: str = "",
    current_pct: int = -1,
    ideal_pct: int = -1,
    likelihood: int = 3,
    impact: int = 4,
) -> str:
    """Manages Bud_Genius's personal TELOS spine (Current State -> Ideal State, Mission,
    Problems, Goals, Challenges, Strategies, Beliefs, Models, Projects, Risks) with
    timestamped pre-write backups, changelog, data-sovereignty guard, and SIP-10 Shard sync.

    Args:
        action: 'status', 'view', 'update', 'dimension', 'add_risk', 'gap_analysis', or 'interview'.
        section: TELOS section for 'update' (mission, current_state, ideal_state, problems, goals, challenges, strategies, beliefs, models, projects, sparks, learned).
        content: Text content to add (for 'update', 'dimension' summary, or 'add_risk' scenario).
        dimension: One of health, money, freedom, creative, relationships, rhythms, infrastructure.
        current_pct: Optional 0-100 Current State percentage for 'dimension'.
        ideal_pct: Optional 0-100 Ideal State percentage for 'dimension'.
        likelihood: 1-5 likelihood score for 'add_risk'.
        impact: 1-5 impact score for 'add_risk'.
    """
    act = (action or "status").strip().lower()
    profile = TELOS_SPINE.load()

    if act == "interview":
        out = (
            "**Bud_Genius TELOS Calibration Interview (Current State -> Ideal State)**\n"
            "Answer any subset with `/telos update <section> <entry>` or `/telos dimension <name> <current%> <summary>`:\n"
            "1. **Mission**: In one sentence, what core outcome are you building toward?\n"
            "2. **Problems -> Goals -> Strategies -> Projects**: Which 2-3 bottlenecks matter most in the next 90 days?\n"
            "3. **7 Dimensions (`0-100%`)**: Rate `health`, `money`, `freedom`, `creative`, `relationships`, `rhythms`, `infrastructure`.\n"
            "4. **Top Risks**: What single point of failure could derail your trajectory (scored 1-5 likelihood x 1-5 impact)?\n"
            f"• **Private Storage**: `{TELOS_SPINE.root_dir}` (mirrored to SIP-10 `Shard_1`, `Shard_2`, `Shard_7`; never committed to workspace git)."
        )
        _record_handover("manage_telos_profile", "manage_telos_profile", out)
        return out

    if act == "update":
        if not content.strip():
            return "TELOS update requires non-empty `content` (example: `/telos update goals Ship Bud_Genius 2.1`)."
        res = TELOS_SPINE.add_section_item(section or "goals", content)
        out = (
            f"**TELOS Updated (`{res['section']}`)**\n"
            f"• **Items in Section**: `{res['count']}`\n"
            f"• **Backup Taken**: `{res['backup']}`\n"
            f"• **Synced**: `TELOS.md`, `updates.md`, and SIP-10 Shards (`Shard_1`/`Shard_2`/`Shard_7`)."
        )
        _record_handover("manage_telos_profile", "manage_telos_profile", out)
        return out

    if act == "dimension":
        dim_target = dimension or section
        res = TELOS_SPINE.update_dimension(
            dim_target,
            current_pct=current_pct,
            ideal_pct=ideal_pct,
            current_summary=content,
        )
        st = res["state"]
        out = (
            f"**TELOS Dimension Updated (`{res['dimension']}`)**\n"
            f"• **Current -> Ideal**: `{st['current_pct']}%` -> `{st['ideal_pct']}%` (Gap: `{max(0, st['ideal_pct'] - st['current_pct'])}%`)\n"
            f"• **Summary**: {st['current_summary']}\n"
            f"• **Backup**: `{res['backup']}`"
        )
        _record_handover("manage_telos_profile", "manage_telos_profile", out)
        return out

    if act == "add_risk":
        res = TELOS_SPINE.add_risk(
            scenario=content or "Unspecified strategic/security risk",
            domain=dimension or section or "security",
            likelihood=likelihood,
            impact=impact,
        )
        r = res["risk"]
        out = (
            f"**TELOS Risk Registered (`{r['id']}` — `{r['level']}` `{r['score']}/25`)**\n"
            f"• **Domain**: `{r['domain']}` | **L x I**: `{r['likelihood']} x {r['impact']}`\n"
            f"• **Scenario**: {r['scenario']}\n"
            f"• **Backup**: `{res['backup']}`"
        )
        _record_handover("manage_telos_profile", "manage_telos_profile", out)
        return out

    if act == "gap_analysis":
        gap = TELOS_SPINE.gap_analysis()
        top_lines = "\n".join(
            f"  - `{d['dimension']}`: `{d['current_pct']}%` -> `{d['ideal_pct']}%` (gap `{d['gap']}%`)"
            for d in gap["top_gaps"]
        )
        ch = gap["dependency_chain"]
        out = (
            f"**TELOS Current -> Ideal Gap Analysis**\n"
            f"• **Overall Alignment**: `{gap['overall_alignment_pct']}%`\n"
            f"• **Largest Gaps**:\n{top_lines}\n"
            f"• **Dependency Chain (`PROBLEMS -> GOALS -> STRATEGIES -> PROJECTS`)**: "
            f"`{ch['problems']} -> {ch['goals']} -> {ch['strategies']} -> {ch['projects']}`\n"
            f"• **High/Critical Risks (`>=10/25`)**: `{len(gap['high_or_critical_risks'])}`"
        )
        _record_handover("manage_telos_profile", "manage_telos_profile", out)
        return out

    if act == "view":
        if os.path.isfile(TELOS_SPINE.markdown_path):
            with open(TELOS_SPINE.markdown_path, "r", encoding="utf-8", errors="ignore") as mf:
                md = mf.read()
            _record_handover("manage_telos_profile", "manage_telos_profile", md)
            return md

    gap = TELOS_SPINE.gap_analysis()
    sec_counts = ", ".join(f"{k}={len(v)}" for k, v in (profile.get("sections") or {}).items() if v) or "empty (run /telos interview)"
    out = (
        f"**Bud_Genius TELOS Spine Status**\n"
        f"• **Principal**: `{profile.get('principal')}` | **Alignment**: `{gap['overall_alignment_pct']}%`\n"
        f"• **Private Store**: `{TELOS_SPINE.root_dir}` (mirrored to SIP-10 `Shard_1`/`Shard_2`/`Shard_7`)\n"
        f"• **Populated Sections**: `{sec_counts}` | **Risks**: `{len(profile.get('risks') or [])}`\n"
        f"• **Commands**: `/telos view`, `/telos interview`, `/telos gap`, `/telos update <section> <text>`, `/telos dimension <dim> <pct>`"
    )
    _record_handover("manage_telos_profile", "manage_telos_profile", out)
    return out


# ==============================================================================
# 2 & 3. Bud_Genius Doctor & Read-Only Conflict Scanner (`_lifeos_doctor_scanner.py`)
# ==============================================================================

try:
    from ._lifeos_doctor_scanner import (  # noqa: F401
        _check_optional_binary,
        _doctor_declined_path,
        _load_declined_capabilities,
        run_bud_genius_doctor_impl,
        scan_bud_genius_conflicts_impl,
    )
except ImportError:
    from _lifeos_doctor_scanner import (  # type: ignore # noqa: F401
        _check_optional_binary,
        _doctor_declined_path,
        _load_declined_capabilities,
        run_bud_genius_doctor_impl,
        scan_bud_genius_conflicts_impl,
    )


@require_hard_rail_clearance("run_bud_genius_doctor", high_impact=False)
def run_bud_genius_doctor(action: str = "audit", capability: str = "") -> str:
    """Live capability, ADK runtime mode, degradation, and Hard-Rail health scorecard for Bud_Genius 2.0
    (inspired by LifeOS Doctor.ts + PulseHealth.ts). Never silently fakes missing capabilities;
    supports explicitly declining optional tools (`action='decline'`) or restoring (`action='restore'`).

    Args:
        action: 'audit' (default), 'decline', 'restore', or 'json'.
        capability: Optional capability ID when action is 'decline' or 'restore'.
    """
    return run_bud_genius_doctor_impl(
        action=action,
        capability=capability,
        telos_spine=TELOS_SPINE,
        check_tcp_port_fn=_check_tcp_port,
        scan_pure_gemini_fn=_scan_pure_gemini_compliance,
    )


@require_hard_rail_clearance("scan_bud_genius_conflicts", high_impact=False)
def scan_bud_genius_conflicts(target: str = "all") -> str:
    """Read-only conflict and invariant scanner (inspired by LifeOS ScanConflicts.ts).
    Audits workspace .agents/skills frontmatter & duplicate slugs, LOCAL_AND_WEB_TOOLS
    duplicates, GEMINI_PRO_SKILLS_REGISTRY integrity, Pure-Gemini compliance, and kernel hashes.

    Args:
        target: 'all' (default), 'skills', 'tools', or 'security'.
    """
    return scan_bud_genius_conflicts_impl(
        target=target,
        telos_spine=TELOS_SPINE,
        scan_pure_gemini_fn=_scan_pure_gemini_compliance,
        assert_private_outside_ws_fn=_assert_private_data_outside_workspace,
    )


# ==============================================================================
# 4. Defensive Estate Threat Modeling & Scored Risk Register (LifeOS ThreatModel)
# ==============================================================================

class EstateThreatModelManager:
    """Defensive-only threat modeling and scored risk register for Bud_Genius (MK-PC).
    Strictly non-offensive, references credentials by env-var name only, stores data outside
    workspace/skills under %LOCALAPPDATA%\\BudGenius\\SECURITY\\threat_register.json.
    """

    def __init__(self, security_dir: Optional[str] = None) -> None:
        self._lock = threading.RLock()
        self.security_dir = os.path.abspath(security_dir or os.path.join(_appdata_dir(), "SECURITY"))
        _assert_private_data_outside_workspace(self.security_dir)
        self.register_path = os.path.join(self.security_dir, "threat_register.json")
        os.makedirs(self.security_dir, exist_ok=True)
        self._ensure_initialized()

    def _baseline_register(self) -> Dict[str, Any]:
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        return {
            "schema": "BUD_GENIUS_THREAT_MODEL_V1",
            "mode": "DEFENSIVE_ONLY_HARD_RAIL",
            "updated_at": now,
            "sensitive_data_map": [
                {"asset": "Workspace & AppData .env", "class": "CREDENTIALS", "env_vars": ["GEMINI_API_KEY", "BUD_SMTP_PASSWORD", "ALPACA_SECRET_KEY"], "impact": 5, "boundary": "Excluded from git & unified_ecosystem_sync"},
                {"asset": "SIP-10 Shards (Shard_0..Shard_7)", "class": "PERSONAL_CONTEXT", "env_vars": [], "impact": 4, "boundary": "Isolated from Shard_9 WhatsApp groups; HMAC provenance"},
                {"asset": "TELOS Private Spine", "class": "PERSONAL_STRATEGY", "env_vars": [], "impact": 4, "boundary": "Outside workspace git; timestamped backups"},
                {"asset": "Mesh Gateway (:9337) & Mobile Bridge (:8765)", "class": "LOCAL_NETWORK_API", "env_vars": ["BUD_MESH_TOKEN"], "impact": 4, "boundary": "Bearer token + loopback/LAN allowlist"},
                {"asset": "Protected Hard-Rail Kernel", "class": "GOVERNANCE_ROOT", "env_vars": [], "impact": 5, "boundary": "assert_target_not_protected + SHA-256/AST daemon audit"},
            ],
            "injection_surfaces": [
                {"surface": "Web search / scraped pages (Shard_5)", "trust": "UNTRUSTED_DATA", "control": "DEF-03 ingress sanitization + data-only quarantine"},
                {"surface": "WhatsApp / Email / Document ingestion (Shard_6/Shard_8)", "trust": "UNTRUSTED_INGRESS", "control": "HMAC server provenance + DEF-02 two-step operator approval"},
                {"surface": "Local workspace files & third-party skills", "trust": "SEMI_TRUSTED", "control": "@require_hard_rail_clearance + scan_bud_genius_conflicts"},
            ],
            "risks": [
                {
                    "id": "TM-01",
                    "scope": "agent_ingress",
                    "scenario": "Indirect prompt injection in external web/email/WhatsApp payload attempts tool privilege escalation.",
                    "likelihood": 3,
                    "impact": 5,
                    "score": 15,
                    "level": "CRITICAL",
                    "status": "MITIGATED_MONITORED",
                    "controls": "DEF-03 sanitize_ingress_def03 + @require_hard_rail_clearance + Shard_5/Shard_9 isolation",
                    "updated_at": now,
                },
                {
                    "id": "TM-02",
                    "scope": "credentials",
                    "scenario": "Accidental commit or cloud sync of .env secrets or HMAC key.",
                    "likelihood": 2,
                    "impact": 5,
                    "score": 10,
                    "level": "HIGH",
                    "status": "MITIGATED_MONITORED",
                    "controls": ".gitignore + _EXCLUDED_FILE_NAMES in unified_ecosystem_sync.py + _redact_inline_secrets",
                    "updated_at": now,
                },
                {
                    "id": "TM-03",
                    "scope": "local_services",
                    "scenario": "Unauthorized LAN client accesses Mobile Bridge (:8765) or Mesh Gateway (:9337).",
                    "likelihood": 2,
                    "impact": 4,
                    "score": 8,
                    "level": "MEDIUM",
                    "status": "MITIGATED_MONITORED",
                    "controls": "Per-session cryptographic Bearer token + CORS origin allowlist",
                    "updated_at": now,
                },
            ],
        }

    def _ensure_initialized(self) -> None:
        with self._lock:
            if not os.path.isfile(self.register_path):
                atomic_write_json(self.register_path, self._baseline_register())

    def load(self) -> Dict[str, Any]:
        with self._lock:
            self._ensure_initialized()
            d = atomic_read_json(self.register_path, default=None)
            return d if isinstance(d, dict) else self._baseline_register()

    def add_risk(self, scenario: str, scope: str = "estate", likelihood: int = 3, impact: int = 4, controls: str = "") -> Dict[str, Any]:
        clean_scen = _redact_inline_secrets((scenario or "").strip())
        if not clean_scen:
            raise ValueError("Threat scenario cannot be empty.")
        lk = max(1, min(5, int(likelihood)))
        im = max(1, min(5, int(impact)))
        score = lk * im
        level = _compute_risk_level(score)
        with self._lock:
            reg = self.load()
            now = time.strftime("%Y-%m-%d %H:%M:%S")
            risks = reg.setdefault("risks", [])
            rid = f"TM-{len(risks) + 1:02d}"
            entry = {
                "id": rid,
                "scope": (scope or "estate").strip().lower(),
                "scenario": clean_scen,
                "likelihood": lk,
                "impact": im,
                "score": score,
                "level": level,
                "status": "OPEN",
                "controls": _redact_inline_secrets(controls.strip() or "Pending remediation design"),
                "updated_at": now,
            }
            risks.append(entry)
            reg["updated_at"] = now
            atomic_write_json(self.register_path, reg)
            try:
                SIP10_SHARDS.write_record("Shard_7", f"threat_risk_{rid}", entry)
            except Exception:
                pass
            return entry


ESTATE_THREAT_MODEL = EstateThreatModelManager()


@require_hard_rail_clearance("manage_estate_threat_model", high_impact=False)
def manage_estate_threat_model(
    action: str = "audit",
    scenario: str = "",
    scope: str = "estate",
    likelihood: int = 3,
    impact: int = 4,
    controls: str = "",
) -> str:
    """Defensive threat modeling & scored risk register (1-5 Likelihood x 1-5 Impact) for Bud_Genius.
    Maps sensitive data assets, prompt-injection trust boundaries, and estate risks without
    active exploitation or storing secret values.

    Args:
        action: 'audit' (full overview), 'data_map', 'injection_surfaces', 'register', or 'add_risk'.
        scenario: Compromise scenario description (used for 'add_risk').
        scope: Asset/trust boundary scope (e.g. 'agent_ingress', 'credentials', 'local_services', 'estate').
        likelihood: 1-5 likelihood score.
        impact: 1-5 impact score.
        controls: Existing or planned defensive controls.
    """
    act = (action or "audit").strip().lower()
    reg = ESTATE_THREAT_MODEL.load()

    if act == "add_risk":
        entry = ESTATE_THREAT_MODEL.add_risk(scenario, scope=scope, likelihood=likelihood, impact=impact, controls=controls)
        out = (
            f"**Estate Threat Risk Added (`{entry['id']}` — `{entry['level']}` `{entry['score']}/25`)**\n"
            f"• **Scope**: `{entry['scope']}` | **Score**: `{entry['likelihood']} x {entry['impact']} = {entry['score']}`\n"
            f"• **Scenario**: {entry['scenario']}\n"
            f"• **Controls**: {entry['controls']}\n"
            f"• **Register**: `{ESTATE_THREAT_MODEL.register_path}`"
        )
        _record_handover("manage_estate_threat_model", "manage_estate_threat_model", out)
        return out

    lines = [
        "**Bud_Genius Defensive Estate Threat Model & Risk Register**",
        f"• **Store**: `{ESTATE_THREAT_MODEL.register_path}` (private, outside workspace, zero secret values)",
        "",
    ]
    if act in ("audit", "data_map"):
        lines.append("### Sensitive Data Map")
        lines.append("| Asset | Class | Impact | Boundary Control |")
        lines.append("|---|---|---:|---|")
        for item in reg.get("sensitive_data_map", []):
            lines.append(f"| {item['asset']} | `{item['class']}` | {item['impact']}/5 | {item['boundary']} |")
        lines.append("")
    if act in ("audit", "injection_surfaces"):
        lines.append("### Agent Prompt-Injection Surfaces")
        for surf in reg.get("injection_surfaces", []):
            lines.append(f"- **{surf['surface']}** (`{surf['trust']}`): {surf['control']}")
        lines.append("")
    if act in ("audit", "register"):
        lines.append("### Scored Risk Register (`Likelihood x Impact`)")
        lines.append("| ID | Level | Score | Scope | Scenario | Status |")
        lines.append("|---|---|---:|---|---|---|")
        for r in reg.get("risks", []):
            lines.append(f"| `{r['id']}` | **{r['level']}** | {r['score']}/25 | `{r['scope']}` | {r['scenario']} | `{r['status']}` |")
    out = "\n".join(lines)
    _record_handover("manage_estate_threat_model", "manage_estate_threat_model", out)
    return out


# ==============================================================================
# 5. Cherry-Picked LifeOS Cognitive Frameworks (Delegated to `_lifeos_frameworks.py`, `C-10`)
# ==============================================================================

try:
    from ._lifeos_frameworks import (
        LIFEOS_CHERRYPICK_SKILLS,
        _COGNITIVE_FRAMEWORK_SPECS,
        _offline_structured_fallback,
        _resolve_optional_source_content,
        run_cognitive_framework_impl,
    )
except ImportError:
    from _lifeos_frameworks import (  # type: ignore
        LIFEOS_CHERRYPICK_SKILLS,
        _COGNITIVE_FRAMEWORK_SPECS,
        _offline_structured_fallback,
        _resolve_optional_source_content,
        run_cognitive_framework_impl,
    )


@require_hard_rail_clearance("execute_cognitive_framework", high_impact=False)
def execute_cognitive_framework(
    framework: str = "first_principles",
    subject: str = "",
    depth: str = "standard",
    alpha_count: int = 12,
) -> str:
    """Executes cherry-picked MIT-licensed LifeOS cognitive & analytical frameworks natively
    on Bud_Genius's Pure-Gemini backbone under Hard-Rail Doctrine.

    Args:
        framework: One of 'first_principles', 'red_team', 'council', 'extract_wisdom', 'extract_alpha', 'root_cause_analysis', 'systems_thinking'.
        subject: Topic, argument, incident description, local @filepath, or YouTube URL to analyze.
        depth: 'quick', 'standard', or 'deep'.
        alpha_count: Number of ranked net-new ideas when framework is 'extract_alpha' (default 12).
    """
    return run_cognitive_framework_impl(
        framework,
        subject,
        depth,
        alpha_count,
        llm_runner=_run_gemini_text,
        handover_recorder=_record_handover,
    )


# ==============================================================================
# 6. Reversible Quarantine Removal (LifeOS Move-Never-Delete Pattern)
# ==============================================================================

@require_hard_rail_clearance("quarantine_remove_asset", high_impact=True)
def quarantine_remove_asset(target_path: str, apply: bool = False) -> str:
    """Reversible asset removal (inspired by LifeOS Uninstall.ts): dry-runs by default
    (`apply=False`); when `apply=True`, moves the target into a timestamped quarantine folder
    under %LOCALAPPDATA%\\BudGenius\\quarantine\\ instead of permanently deleting it.
    Protected Hard-Rail kernel files are strictly blocked.

    Args:
        target_path: File or directory path to quarantine.
        apply: False for dry-run preview (default); True to execute the reversible move.
    """
    clean_p = (target_path or "").strip().strip("\"' ")
    if not clean_p:
        return "Quarantine requires a valid `target_path`."
    assert_target_not_protected(clean_p)
    abs_p = os.path.abspath(clean_p)
    if not os.path.exists(abs_p):
        return f"**Quarantine Dry-Run**: Target `{abs_p}` does not exist."

    # Block dangerous root/home/workspace-root removals
    ws_root = os.path.abspath(resolve_workspace_root())
    home_dir = os.path.abspath(os.path.expanduser("~"))
    if abs_p in (ws_root, home_dir, os.path.dirname(abs_p)):
        raise PermissionError(f"[HARD-RAIL SAFETY] Refusing to quarantine critical root directory: '{abs_p}'.")

    # Block any directory containing protected kernel files
    if os.path.isdir(abs_p):
        for root, _, files in os.walk(abs_p):
            for fn in files:
                if fn in PROTECTED_KERNEL_FILES:
                    raise PermissionError(
                        f"[HARD-RAIL RULE 6 VIOLATION] Directory '{abs_p}' contains protected kernel file '{fn}'."
                    )

    ts = time.strftime("%Y%m%d_%H%M%S")
    q_dir = os.path.join(_appdata_dir(), "quarantine", f"removed_{ts}")
    dest_p = os.path.join(q_dir, os.path.basename(abs_p))

    if not apply:
        return (
            f"**Reversible Quarantine Preview (DRY RUN — No Files Moved)**\n"
            f"• **Source**: `{abs_p}`\n"
            f"• **Quarantine Destination**: `{dest_p}`\n"
            f"• Re-run with `apply=True` to execute reversible move (never permanently deletes)."
        )

    os.makedirs(q_dir, exist_ok=True)
    shutil.move(abs_p, dest_p)
    out = (
        f"**Asset Moved to Reversible Quarantine**\n"
        f"• **Original Path**: `{abs_p}`\n"
        f"• **Quarantined At**: `{dest_p}`\n"
        f"• _Reversible move complete; zero permanent deletion._"
    )
    _record_handover(f"quarantine:{abs_p}", "quarantine_remove_asset", out)
    return out


__all__ = [
    "TELOSManager",
    "TELOS_SPINE",
    "EstateThreatModelManager",
    "ESTATE_THREAT_MODEL",
    "LIFEOS_CHERRYPICK_SKILLS",
    "manage_telos_profile",
    "run_bud_genius_doctor",
    "scan_bud_genius_conflicts",
    "manage_estate_threat_model",
    "execute_cognitive_framework",
    "quarantine_remove_asset",
]
