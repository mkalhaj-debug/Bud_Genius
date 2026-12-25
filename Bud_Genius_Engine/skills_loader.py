"""
Bud_Genius 2.0 — Two-Tier Lazy Markdown Skills Registry & Loader (`skills/`)
Implements:
  1. Startup loading ONLY from lightweight `skills/skills_index.json` (zero `.md` disk reads at boot).
  2. On-demand lazy disk parsing of `skills/core/<slug>.md` and `skills/learned/<slug>.md` with a
     zero-dependency stdlib YAML frontmatter parser (`name`, `category`, `triggers`, `required_tools`,
     `hard_rail_tier`) only when a skill is explicitly inspected or injected into an active turn.
  3. Full `dict` subclass (`LazySkillsRegistry(dict)`) so `isinstance(GEMINI_PRO_SKILLS_REGISTRY, dict)`
     and existing callers (`skill_router.py`, `google_creative_suite.py`, `test_lifeos_cherrypick.py`)
     work with 100% compatibility.
  4. Non-destructive learned-skill persistence: `write_learned_skill_markdown(...)` writes standalone
     `.md` files under `skills/learned/` and updates `skills/skills_index.json` without mutating `.py` files.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    from .atomic_io import atomic_read_json, atomic_write_json, resolve_workspace_root
    from .untrusted_ingress_guard import inspect_and_frame_untrusted_input
except ImportError:
    from atomic_io import atomic_read_json, atomic_write_json, resolve_workspace_root
    from untrusted_ingress_guard import inspect_and_frame_untrusted_input


def resolve_skills_root(workspace_root: Optional[str] = None) -> str:
    ws = workspace_root or resolve_workspace_root()
    root = os.path.join(ws, "skills")
    os.makedirs(os.path.join(root, "core"), exist_ok=True)
    os.makedirs(os.path.join(root, "learned"), exist_ok=True)
    return root


def resolve_skills_index_path(workspace_root: Optional[str] = None) -> str:
    return os.path.join(resolve_skills_root(workspace_root), "skills_index.json")


def parse_markdown_frontmatter(md_text: str) -> Tuple[Dict[str, Any], str]:
    """Zero-dependency parser for YAML frontmatter (`--- ... ---`) + Markdown body."""
    if not md_text:
        return {}, ""
    text = md_text.lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text.strip()

    lines = text.splitlines()
    end_idx = -1
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx == -1:
        return {}, text.strip()

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1:]).strip()
    meta: Dict[str, Any] = {}
    current_list_key: Optional[str] = None

    for raw_ln in fm_lines:
        ln = raw_ln.rstrip()
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        if ln.startswith(("  - ", "- ")) and current_list_key:
            item_val = ln.split("-", 1)[1].strip().strip("\"'")
            meta.setdefault(current_list_key, []).append(item_val)
            continue
        current_list_key = None
        if ":" not in ln:
            continue
        k, v = ln.split(":", 1)
        key = k.strip()
        val_str = v.strip()
        if not val_str:
            meta[key] = []
            current_list_key = key
            continue
        if val_str.startswith("[") and val_str.endswith("]"):
            try:
                meta[key] = json.loads(val_str)
                continue
            except Exception:
                inner = val_str[1:-1].strip()
                meta[key] = [x.strip().strip("\"'") for x in inner.split(",") if x.strip()] if inner else []
                continue
        if val_str.startswith(("\"", "'")) and val_str.endswith(("\"", "'")) and len(val_str) >= 2:
            try:
                meta[key] = json.loads(val_str) if val_str.startswith('"') else val_str[1:-1]
            except Exception:
                meta[key] = val_str[1:-1]
            continue
        if val_str.lower() in ("true", "false"):
            meta[key] = val_str.lower() == "true"
            continue
        if val_str.isdigit():
            meta[key] = int(val_str)
            continue
        meta[key] = val_str

    return meta, body


def render_skill_markdown(slug: str, entry: Dict[str, Any]) -> str:
    """Formats a skill dictionary into a standalone Markdown file with structured YAML frontmatter."""
    title = str(entry.get("title") or slug)
    category = str(entry.get("category") or "General Intelligence")
    summary = str(entry.get("summary") or entry.get("description") or "").strip()
    commands = [str(c) for c in (entry.get("commands") or entry.get("required_tools") or []) if c]
    raw_triggers = entry.get("triggers")
    if isinstance(raw_triggers, list):
        triggers = [str(t) for t in raw_triggers if t]
    elif isinstance(raw_triggers, str) and raw_triggers.strip():
        triggers = [t.strip() for t in raw_triggers.split(",") if t.strip()]
    else:
        triggers = list(dict.fromkeys([slug, slug.replace("-", " ")] + commands[:3]))
    tier = int(entry.get("hard_rail_tier") or 1)
    learned_at = str(entry.get("learned_at") or "").strip()

    fm = [
        "---",
        f"name: {slug}",
        f"title: {json.dumps(title, ensure_ascii=False)}",
        f"category: {json.dumps(category, ensure_ascii=False)}",
        f"triggers: {json.dumps(triggers, ensure_ascii=False)}",
        f"required_tools: {json.dumps(commands, ensure_ascii=False)}",
        f"hard_rail_tier: {tier}",
    ]
    if learned_at:
        fm.append(f"learned_at: {json.dumps(learned_at, ensure_ascii=False)}")
    if entry.get("nested_under"):
        fm.append(f"nested_under: {json.dumps(str(entry['nested_under']), ensure_ascii=False)}")
    fm.append("---")

    cmd_bullets = "\n".join(f"- `{c}`" for c in commands) if commands else "- `query_gemini_skills`"
    trig_bullets = ", ".join(f"`{t}`" for t in triggers) if triggers else f"`{slug}`"

    body_lines = [
        f"# {title}",
        "",
        f"- **Skill Identifier**: `{slug}`",
        f"- **Domain Category**: {category}",
        f"- **Hard-Rail Operational Tier**: Tier {tier}",
        f"- **Trigger Keywords**: {trig_bullets}",
    ]
    if learned_at:
        body_lines.append(f"- **Learned Timestamp**: `{learned_at}`")
    body_lines.extend([
        "",
        "## Summary & Architectural Blueprint",
        summary or f"Verified Bud_Genius capability for {title}.",
        "",
        "## Required Tools & Entrypoints",
        cmd_bullets,
        "",
        "## Hard-Rail Governance",
        "- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.",
        "- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.",
        "",
    ])
    return "\n".join(fm) + "\n\n" + "\n".join(body_lines)


class LazySkillsRegistry(dict):
    """Two-tier `dict`-compatible Skills Registry:
    - Boot: loads ONLY `skills/skills_index.json` into RAM (zero `.md` disk reads).
    - Runtime activation: lazily reads & parses `skills/core/<slug>.md` or `skills/learned/<slug>.md`
      on demand via `get_full_skill(slug)` / `load_markdown(slug)` and caches the parsed body.
    """

    def __init__(self, workspace_root: Optional[str] = None) -> None:
        super().__init__()
        self._lock = threading.RLock()
        self._ws_root = workspace_root or resolve_workspace_root()
        self._md_cache: Dict[str, Dict[str, Any]] = {}
        self.md_files_loaded_count: int = 0
        self.reload_index()

    @property
    def skills_root(self) -> str:
        return resolve_skills_root(self._ws_root)

    @property
    def index_path(self) -> str:
        return resolve_skills_index_path(self._ws_root)

    def reload_index(self) -> int:
        """Loads lightweight metadata strictly from `skills/skills_index.json` (zero `.md` reads)."""
        with self._lock:
            idx_doc = atomic_read_json(self.index_path, default={})
            skills_map = idx_doc.get("skills", idx_doc) if isinstance(idx_doc, dict) else {}
            if not isinstance(skills_map, dict):
                skills_map = {}
            super().clear()
            for slug, meta in skills_map.items():
                if not isinstance(meta, dict):
                    continue
                entry = {
                    "title": meta.get("title", slug),
                    "category": meta.get("category", "General Intelligence"),
                    "summary": meta.get("summary", meta.get("description", "")),
                    "commands": list(meta.get("commands") or meta.get("required_tools") or []),
                    "triggers": list(meta.get("triggers") or []),
                    "hard_rail_tier": int(meta.get("hard_rail_tier") or 1),
                    "md_path": meta.get("md_path", f"skills/core/{slug}.md"),
                }
                if meta.get("learned_at"):
                    entry["learned_at"] = meta["learned_at"]
                if meta.get("nested_under"):
                    entry["nested_under"] = meta["nested_under"]
                if meta.get("restore_point_id"):
                    entry["restore_point_id"] = meta["restore_point_id"]
                if meta.get("hard_rail_verified") is not None:
                    entry["hard_rail_verified"] = meta["hard_rail_verified"]
                super().__setitem__(slug, entry)
            return len(self)

    def load_markdown(self, slug: str) -> Dict[str, Any]:
        """Lazily reads and parses the `.md` file for `slug` on demand."""
        with self._lock:
            if slug in self._md_cache:
                return self._md_cache[slug]
            meta = super().get(slug) or {}
            rel_path = str(meta.get("md_path") or f"skills/core/{slug}.md")
            abs_path = (
                rel_path
                if os.path.isabs(rel_path)
                else os.path.join(self._ws_root, rel_path.replace("/", os.sep))
            )
            if not os.path.isfile(abs_path):
                alt_learned = os.path.join(self.skills_root, "learned", f"{slug}.md")
                alt_core = os.path.join(self.skills_root, "core", f"{slug}.md")
                abs_path = alt_learned if os.path.isfile(alt_learned) else alt_core

            parsed_fm: Dict[str, Any] = {}
            body = ""
            if os.path.isfile(abs_path):
                try:
                    with open(abs_path, "r", encoding="utf-8") as mf:
                        raw_md = mf.read()
                    parsed_fm, raw_body = parse_markdown_frontmatter(raw_md)
                    body = str(
                        inspect_and_frame_untrusted_input(
                            raw_body,
                            source=f"skill_md:{slug}",
                            block_on_hijack=False,
                        )["sanitized_text"]
                    )
                    self.md_files_loaded_count += 1
                except Exception:
                    pass

            enriched = {
                **meta,
                "frontmatter": parsed_fm,
                "markdown_body": body,
                "abs_md_path": abs_path,
            }
            self._md_cache[slug] = enriched
            return enriched

    def get_full_skill(self, slug: str) -> Optional[Dict[str, Any]]:
        if slug not in self:
            return None
        return self.load_markdown(slug)

    def register_and_persist_skill(
        self,
        slug: str,
        entry: Dict[str, Any],
        *,
        is_learned: bool = True,
    ) -> str:
        """Writes `skills/learned/<slug>.md` (or `skills/core/<slug>.md`) and updates `skills_index.json`."""
        subdir = "learned" if is_learned else "core"
        rel_md = f"skills/{subdir}/{slug}.md"
        abs_md = os.path.join(self.skills_root, subdir, f"{slug}.md")
        os.makedirs(os.path.dirname(abs_md), exist_ok=True)

        normalized = dict(entry)
        normalized["md_path"] = rel_md
        normalized.setdefault("hard_rail_tier", 1)
        if not normalized.get("triggers"):
            cmds = list(normalized.get("commands") or [])
            normalized["triggers"] = list(dict.fromkeys([slug, slug.replace("-", " ")] + cmds[:3]))

        md_content = render_skill_markdown(slug, normalized)
        with open(abs_md, "w", encoding="utf-8") as mf:
            mf.write(md_content)

        with self._lock:
            super().__setitem__(slug, normalized)
            self._md_cache.pop(slug, None)
            self._persist_index_locked()

        return abs_md

    def _persist_index_locked(self) -> None:
        skills_out: Dict[str, Any] = {}
        for slug, meta in self.items():
            if not isinstance(meta, dict):
                continue
            rec = {
                "title": meta.get("title", slug),
                "category": meta.get("category", "General Intelligence"),
                "summary": meta.get("summary", ""),
                "commands": list(meta.get("commands") or []),
                "triggers": list(meta.get("triggers") or []),
                "hard_rail_tier": int(meta.get("hard_rail_tier") or 1),
                "md_path": meta.get(
                    "md_path",
                    f"skills/{'learned' if meta.get('learned_at') else 'core'}/{slug}.md",
                ),
            }
            if meta.get("learned_at"):
                rec["learned_at"] = meta["learned_at"]
            if meta.get("nested_under"):
                rec["nested_under"] = meta["nested_under"]
            skills_out[slug] = rec

        payload = {
            "schema_version": "2.0-GEAR-LAZY-SKILLS",
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "total_skills": len(skills_out),
            "skills": skills_out,
        }
        atomic_write_json(self.index_path, payload)
