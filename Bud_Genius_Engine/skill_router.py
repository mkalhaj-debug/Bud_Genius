"""
Bud_Genius 2.0 — Streamlined Dynamic Skill & Tool Router
Solves two critical architectural bottlenecks:
1. Replaces dumping all 100+ tool schemas (74+ KB) + untruncated 100+ message chat histories
   into every Gemini request with BM25/token-weighted Top-K dynamic skill & tool narrowing
   (Core essentials + top domain-matched tools, <= 18 tools per turn).
2. Implements true Stage-3 semantic intent resolution & active learned-skill injection so
   skills actually execute and synthesize answers instead of printing static metadata cards
   or being silently stripped on fallback.
"""

import math
import re
import threading
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_\-]{1,}")

_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "into", "your", "you", "are",
    "was", "were", "have", "has", "had", "not", "but", "what", "when", "where", "which",
    "who", "how", "why", "can", "could", "would", "should", "will", "just", "please",
    "about", "make", "want", "need", "help", "give", "tell", "also", "then", "than",
    "here", "there", "some", "more", "very", "like", "good", "new", "use", "using",
})

# Core general-purpose tools ALWAYS available to Gemini so written/verbal queries never lose file/web/code/skill access
CORE_ESSENTIAL_TOOL_NAMES: Tuple[str, ...] = (
    "read_local_file",
    "write_local_file",
    "list_local_directory",
    "search_local_files",
    "web_search_gemini_grounded",
    "search_google_web",
    "run_local_python_sandbox",
    "create_interactive_artifact",
    "execute_local_command",
    "query_gemini_skills",
)

# High-value domain keyword boosts ensuring accurate tool narrowing for common user intents
_DOMAIN_TOOL_BOOSTS: Tuple[Tuple[Tuple[str, ...], Tuple[str, ...]], ...] = (
    (("pdf", "pptx", "docx", "profile", "portfolio", "document", "report", "redesign", "brochure", "proposal", "deck", "slide"),
     ("read_local_file", "search_local_files", "run_local_python_sandbox", "create_inkscape_vector_graphic", "convert_or_process_with_inkscape", "create_sozi_presentation", "design_with_hallmark_themes", "create_interactive_artifact")),
    (("cad", "freecad", "stl", "3d", "bracket", "flange", "dxf", "step", "drawing", "blueprint", "print"),
     ("create_cad_drawing", "convert_cad_to_pdf", "query_freecad_knowledge", "export_cad_to_3d_print_stl", "render_jarvis_holographic_hud", "query_or_optimize_3d_sim_assets")),
    (("svg", "vector", "inkscape", "sozi", "presentation", "diagram", "logo", "poster"),
     ("create_inkscape_vector_graphic", "convert_or_process_with_inkscape", "create_sozi_presentation", "launch_inkscape_or_sozi")),
    (("image", "picture", "photo", "draw", "illustrate", "banana", "imagen", "visual"),
     ("generate_nano_banana_pro_image", "generate_gemini_image", "design_with_hallmark_themes")),
    (("video", "veo", "omni", "movie", "film", "storyboard", "clip", "flow"),
     ("generate_veo_omni_flash_video", "orchestrate_google_flow_studio")),
    (("music", "song", "audio", "lyria", "soundtrack", "voice", "speak", "mic", "transcribe"),
     ("compose_lyria_music", "record_microphone_sample", "transcribe_audio_sample", "synthesize_voice_speech", "audio_voice_reasoning_pipeline")),
    (("trade", "trading", "stock", "stocks", "crypto", "portfolio", "var", "cvar", "kelly", "markowitz", "alpaca", "visa", "kem", "fund", "funds"),
     ("execute_online_trading_strategy", "query_trading_portfolio_and_risk", "transfer_trading_funds")),
    (("code", "python", "debug", "refactor", "git", "diff", "symbol", "ide", "antigravity", "vibe", "app", "website", "html", "dashboard", "ui", "widget", "flutter", "wcag", "a11y"),
     ("map_workspace_symbols", "edit_local_file_diff", "git_workspace_status_diff", "run_local_python_sandbox", "vibe_code_application", "render_generative_ui", "design_with_hallmark_themes", "audit_code_and_a11y", "manage_flutter_architecture", "launch_antigravity_ide", "execute_antigravity_ide_action")),
    (("science", "scientific", "paper", "arxiv", "pubmed", "protein", "alphafold", "gene", "genomic", "chembl", "drug", "molecule", "biology"),
     ("execute_scientific_research", "web_search_gemini_grounded", "manage_gemini_notebooklm")),
    (("bigquery", "airflow", "spark", "dataflow", "dbt", "dataform", "firebase", "firestore", "pipeline", "sql", "gcp"),
     ("build_cloud_data_pipeline",)),
    (("flight", "flights", "ticket", "airline", "travel", "kuwait", "amman", "office", "rent", "gmail", "email", "tasks"),
     ("book_and_search_flights", "search_commercial_offices", "read_and_audit_gmail_tasks")),
    (("memory", "remember", "forget", "cache", "shard", "shards", "sip10", "telos", "goal", "goals", "mission", "backup", "sync", "drive"),
     ("manage_gemini_context_and_memory", "manage_sip10_shards", "manage_telos_profile", "confirm_identity_and_shards", "synchronize_unified_bud_genius_ecosystem", "sync_google_cloud_storage_continuity")),
    (("security", "threat", "risk", "doctor", "conflict", "hard-rail", "doctrine", "audit", "quarantine", "rollback", "restore", "whatsapp", "instinct"),
     ("run_bud_genius_doctor", "scan_bud_genius_conflicts", "manage_estate_threat_model", "inspect_resilient_doctrine_and_governance", "run_resilience_and_antipsychopathy_audit", "quarantine_remove_asset", "orchestrate_instinct_whatsapp_hardrail")),
    (("first", "principles", "redteam", "council", "debate", "wisdom", "alpha", "rca", "root", "cause", "systems", "thinking", "brainstorm", "peermind", "politics", "astrophysics"),
     ("execute_cognitive_framework", "peer_mind_brainstorm", "manage_dormant_online_learning")),
    (("notebook", "notebooklm", "podcast", "study", "mindmap"),
     ("manage_gemini_notebooklm",)),
    (("screen", "webcam", "camera", "look", "see", "mobile", "android", "phone", "mesh", "ollama", "gemma", "local", "daemon", "startup", "herdr", "coworker", "swarm", "briefing"),
     ("perceive_visual_environment", "manage_mobile_bridge", "orchestrate_distributed_mesh_cluster", "run_local_or_gemma_inference", "manage_persistent_background_daemon", "manage_local_startup_app", "manage_herdr_workspace", "manage_proactive_coworker_agent", "execute_house_party_swarm", "generate_proactive_situational_briefing", "get_system_info")),
    (("winget", "pypi", "oss", "opensource", "open-source", "provision", "installer"),
     ("oss_discover_software", "oss_install_software")),
)


def tokenize_text(text: str) -> List[str]:
    if not text:
        return []
    raw = _TOKEN_RE.findall(text.lower())
    out: List[str] = []
    for tok in raw:
        if tok in _STOPWORDS:
            continue
        out.append(tok)
        if "_" in tok or "-" in tok:
            for sub in re.split(r"[_\-]+", tok):
                if len(sub) >= 2 and sub not in _STOPWORDS:
                    out.append(sub)
    return out


def is_skill_metadata_inspection_query(prompt: str) -> bool:
    """Distinguishes 'list/show/inspect skill X' from substantive user questions that should APPLY skill X."""
    p = (prompt or "").strip().lower()
    if p.startswith("/skills"):
        return True
    inspect_phrases = (
        "list skill", "list skills", "show skill", "show skills", "what skills",
        "available skills", "skills registry", "describe skill", "inspect skill",
        "skill blueprint", "skill info", "what can you do", "list capabilities",
        "show capabilities", "your capabilities",
    )
    return any(ph in p for ph in inspect_phrases)


class SkillToolStreamliner:
    """In-memory indexed selector that streamlines 100+ skills and tools into a crisp,
    high-precision subset per user inquiry (written or verbal)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._signature: Tuple[int, int] = (-1, -1)
        self._tool_tokens: Dict[str, Set[str]] = {}
        self._tool_idf: Dict[str, float] = {}
        self._skill_tokens: Dict[str, Set[str]] = {}
        self._skill_commands: Dict[str, List[str]] = {}

    def _rebuild_if_needed(
        self,
        all_tools: Sequence[Callable[..., Any]],
        skills_registry: Dict[str, Any],
    ) -> None:
        sig = (len(all_tools), len(skills_registry))
        if self._signature == sig:
            return
        with self._lock:
            if self._signature == sig:
                return
            tool_toks: Dict[str, Set[str]] = {}
            df: Dict[str, int] = {}

            for fn in all_tools:
                name = getattr(fn, "__name__", "")
                if not name:
                    continue
                doc = (getattr(fn, "__doc__", "") or "")[:500]
                toks = set(tokenize_text(f"{name} {doc}"))
                tool_toks[name] = toks
                for t in toks:
                    df[t] = df.get(t, 0) + 1

            skill_toks: Dict[str, Set[str]] = {}
            skill_cmds: Dict[str, List[str]] = {}
            for slug, meta in skills_registry.items():
                if not isinstance(meta, dict):
                    continue
                text_blob = " ".join([
                    str(slug),
                    str(meta.get("title", "")),
                    str(meta.get("category", "")),
                    str(meta.get("summary", ""))[:400],
                    " ".join(str(c) for c in (meta.get("commands") or [])),
                ])
                toks = set(tokenize_text(text_blob))
                skill_toks[slug] = toks
                cmds = [str(c) for c in (meta.get("commands") or []) if c]
                skill_cmds[slug] = cmds
                # Enrich bound tool tokens with skill metadata so skill queries pull the right callable
                for cmd in cmds:
                    if cmd in tool_toks:
                        tool_toks[cmd].update(toks)

            n_docs = max(1, len(tool_toks))
            idf = {t: math.log(1.0 + (n_docs / (1.0 + cnt))) for t, cnt in df.items()}

            self._tool_tokens = tool_toks
            self._tool_idf = idf
            self._skill_tokens = skill_toks
            self._skill_commands = skill_cmds
            self._signature = sig

    def select_for_turn(
        self,
        prompt: str,
        recent_history: Optional[Sequence[Dict[str, Any]]],
        all_tools: Sequence[Callable[..., Any]],
        skills_registry: Dict[str, Any],
        max_tools: int = 18,
    ) -> Tuple[List[Callable[..., Any]], List[Dict[str, Any]], str]:
        """Returns (streamlined_tools, top_matched_skills, concise_skill_guidance_prompt)."""
        self._rebuild_if_needed(all_tools, skills_registry)

        # Combine current prompt (weighted 3x) with the last 2 user turns for multi-turn context continuity
        query_parts = [prompt or ""]
        if recent_history:
            prev_user = [
                str(h.get("content", ""))[:260]
                for h in recent_history[-4:]
                if isinstance(h, dict) and h.get("role") == "user"
            ]
            query_parts.extend(prev_user[-2:])

        q_primary = set(tokenize_text(prompt or ""))
        q_context = set(tokenize_text(" ".join(query_parts)))
        q_all = q_primary | q_context

        # 1. Score skills
        skill_scores: List[Tuple[float, str]] = []
        for slug, toks in self._skill_tokens.items():
            if not toks:
                continue
            ov_primary = q_primary & toks
            ov_ctx = (q_context - q_primary) & toks
            if not ov_primary and not ov_ctx:
                continue
            score = sum(self._tool_idf.get(t, 1.5) * 2.4 for t in ov_primary)
            score += sum(self._tool_idf.get(t, 1.2) * 0.7 for t in ov_ctx)
            # Slight bonus if skill slug words appear directly
            slug_parts = set(tokenize_text(slug))
            if slug_parts and (q_primary & slug_parts):
                score += 2.2 * len(q_primary & slug_parts)
            if score >= 2.2:
                skill_scores.append((score, slug))

        skill_scores.sort(key=lambda x: x[0], reverse=True)
        top_skill_slugs = [slug for _, slug in skill_scores[:3]]
        top_skills: List[Dict[str, Any]] = []
        boosted_tool_names: Dict[str, float] = {}

        for rank, slug in enumerate(top_skill_slugs):
            full_loader = getattr(skills_registry, "get_full_skill", None)
            meta = full_loader(slug) if callable(full_loader) else skills_registry.get(slug)
            if isinstance(meta, dict):
                top_skills.append({"slug": slug, **meta})
                req_tools = (meta.get("frontmatter") or {}).get("required_tools") or self._skill_commands.get(slug, [])
                for cmd in req_tools:
                    boosted_tool_names[str(cmd)] = max(boosted_tool_names.get(str(cmd), 0.0), 6.0 - rank * 1.2)

        # 2. Apply curated domain boosts (handles natural phrasing like "examine, redesign, make a new PDF")
        for kw_tuple, tool_tuple in _DOMAIN_TOOL_BOOSTS:
            hits = sum(1 for kw in kw_tuple if kw in q_all)
            if hits > 0:
                for tn in tool_tuple:
                    boosted_tool_names[tn] = boosted_tool_names.get(tn, 0.0) + (3.2 * min(hits, 3))

        # 3. Score all tools
        tool_map: Dict[str, Callable[..., Any]] = {
            getattr(fn, "__name__", ""): fn for fn in all_tools if getattr(fn, "__name__", "")
        }
        tool_scores: List[Tuple[float, str]] = []
        for name, fn in tool_map.items():
            toks = self._tool_tokens.get(name, set())
            ov_primary = q_primary & toks
            ov_ctx = (q_context - q_primary) & toks
            score = sum(self._tool_idf.get(t, 1.4) * 2.0 for t in ov_primary)
            score += sum(self._tool_idf.get(t, 1.0) * 0.6 for t in ov_ctx)
            score += boosted_tool_names.get(name, 0.0)
            if score > 0.0:
                tool_scores.append((score, name))

        tool_scores.sort(key=lambda x: x[0], reverse=True)

        # 4. Assemble final streamlined tool list: Core essentials + top scored domain tools (deduplicated, bounded)
        selected_names: List[str] = []
        seen: Set[str] = set()

        # First add highest-scoring domain tools (up to 10) so domain skills ALWAYS win slots
        for _, name in tool_scores:
            if len(selected_names) >= max(6, max_tools - len(CORE_ESSENTIAL_TOOL_NAMES)):
                break
            if name in tool_map and name not in seen:
                selected_names.append(name)
                seen.add(name)

        # Ensure core essential tools are always present
        for core_name in CORE_ESSENTIAL_TOOL_NAMES:
            if len(selected_names) >= max_tools:
                break
            if core_name in tool_map and core_name not in seen:
                selected_names.append(core_name)
                seen.add(core_name)

        # Fill any remaining slots up to max_tools with next-highest domain tools
        for _, name in tool_scores:
            if len(selected_names) >= max_tools:
                break
            if name in tool_map and name not in seen:
                selected_names.append(name)
                seen.add(name)

        selected_tools = [tool_map[n] for n in selected_names if n in tool_map]

        # 5. Build concise active skill guidance prompt
        guidance_lines: List[str] = []
        if top_skills:
            guidance_lines.append("Streamlined Active Skills Selected for This Turn:")
            for sk in top_skills:
                cmds = ", ".join(sk.get("commands", [])[:3])
                summary = str(sk.get("summary", "")).replace("\n", " ")[:220]
                guidance_lines.append(f"- [{sk['slug']}] {sk.get('title', sk['slug'])} (tools: {cmds}): {summary}")
        guidance_prompt = "\n".join(guidance_lines)
        return selected_tools, top_skills, guidance_prompt

    def resolve_stage3_intent(
        self,
        prompt: str,
        all_tools: Sequence[Callable[..., Any]],
        skills_registry: Dict[str, Any],
    ) -> Optional[Tuple[str, Any]]:
        """Stage 3 semantic intent resolver for unambiguous natural-language tool invocations
        that Stage 1/2 static rules did not capture (replaces legacy no-op stub)."""
        p = (prompt or "").strip().lower()
        if not p or len(p) < 6:
            return None
        # Only fast-route unambiguous explicit imperative commands; let nuanced reasoning go to Gemini with narrowed tools
        if p.startswith(("run ", "execute ", "open ", "launch ", "check ", "list ", "show ", "audit ", "scan ")):
            if "doctor" in p and ("health" in p or "capability" in p or "bud" in p or "diagnostic" in p):
                return ("tool_run_bud_genius_doctor", prompt)
            if "conflict" in p and ("skill" in p or "tool" in p or "scan" in p):
                return ("tool_scan_bud_genius_conflicts", prompt)
            if "git " in p and any(w in p for w in ("status", "diff", "log")):
                return ("tool_git_workspace_status_diff", prompt)
            if "symbol" in p and ("map" in p or "workspace" in p or "code" in p):
                return ("tool_map_workspace_symbols", "")
        return None


def trim_chat_history_for_gemini(
    history: Optional[Sequence[Dict[str, Any]]],
    max_turns: int = 16,
    max_msg_chars: int = 2400,
    max_total_chars: int = 18000,
) -> List[Dict[str, Any]]:
    """Windows and bounds conversation history sent to Gemini so giant past tool outputs
    (e.g., 43 KB /skills listings) never bloat latency or degrade tool-calling precision."""
    if not history:
        return []
    recent = list(history)[-max_turns:]
    formatted: List[Dict[str, Any]] = []
    total_chars = 0
    # Walk newest-to-oldest so recent turns get full budget, then reverse back to chronological order
    for idx_from_end, h in enumerate(reversed(recent)):
        if not isinstance(h, dict):
            continue
        role = "user" if h.get("role") == "user" else "model"
        content = str(h.get("content", "") or "").strip()
        if not content:
            continue
        # Preserve more detail for the 4 most recent messages; tightly cap giant older dumps
        cap = 4000 if idx_from_end < 4 else max_msg_chars
        if len(content) > cap:
            content = content[:cap] + "\n...[truncated older turn for responsiveness]..."
        if total_chars + len(content) > max_total_chars and formatted:
            break
        formatted.append({"role": role, "parts": [{"text": content}]})
        total_chars += len(content)
    formatted.reverse()
    return formatted


SKILL_STREAMLINER = SkillToolStreamliner()
