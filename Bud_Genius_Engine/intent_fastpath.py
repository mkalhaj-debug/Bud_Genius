"""
Bud_Genius 2.0 — Declarative & Fast-Path Intent Routing Helper (`intent_fastpath.py`)
Extracted from monolithic `Bud_Genius_Engine.py` so the Light Brain stays ~670 lines
while preserving 100% of Stage-1 slash/@filepath routes, Stage-2 dynamic triggers, and
fast-path dispatching — resolving target `tools/*.py` plugins lazily on execution only.
"""

from __future__ import annotations

import os
import platform
import re
import subprocess
import sys
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from .atomic_io import resolve_tool_output_root
from .core_context import (
    GEMINI_PRO_SKILLS_REGISTRY,
    TASK_HANDOVER,
    _load_persisted_learned_skills,
)
from .evidence_verifier import verify_tool_output_evidence
from .hard_rail_kernel import RESILIENT_GOVERNANCE
from .mcp_bridge import MCP_BRIDGE
from .runtime_security_shields import safe_urlopen, scrub_sensitive_egress
from .skill_router import is_skill_metadata_inspection_query
from .untrusted_ingress_guard import frame_untrusted_payload, wrap_tool_output_as_untrusted_data

from ._fastpath_trigger_tables import (
    _FASTPATH_LAZY_TOOL_TARGETS,
    _FASTPATH_TO_MCP_TOOL_MAP,
    _make_fastpath_lazy_proxy,
    match_stage1_slash_or_attachment,
)

for _fp_sym, _fp_mod in _FASTPATH_LAZY_TOOL_TARGETS.items():
    globals()[_fp_sym] = _make_fastpath_lazy_proxy(_fp_sym, _fp_mod)


def __getattr__(name: str) -> Any:
    fn = MCP_BRIDGE.get_tool_callable(name)
    if fn is not None:
        return fn
    mod_path = _FASTPATH_LAZY_TOOL_TARGETS.get(name)
    if mod_path:
        proxy = _make_fastpath_lazy_proxy(name, mod_path)
        globals()[name] = proxy
        return proxy
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _has_multi_intent_conjunctions(self, prompt: str) -> bool:
    """Detects compound multi-tool directives that should be orchestrated by Stage 3."""
    p = (prompt or "").strip().lower()
    return any(conj in p for conj in [" and then ", " followed by ", " after that execute "])


def _match_explicit_command_or_attachment(self, prompt: str) -> Optional[Tuple[str, Any]]:
    """Stage 1: Exact UI slash-commands and @filepath attachments (delegated to `_fastpath_trigger_tables.py`)."""
    return match_stage1_slash_or_attachment(prompt)


def _match_registered_and_learned_triggers(self, prompt: str) -> Optional[Tuple[str, Any]]:
    """Stage 2: Dynamic lookup across built-in tools + hot-registered learned_skills.json triggers."""
    p = prompt.strip().lower()

    # Dynamic hot-registered learned skills lookup (Task 1 / DEF-04) — mtime-cached.
    # Only dump static metadata card when explicitly inspecting/listing skills; substantive
    # questions flow to Gemini with the learned skill dynamically injected by SKILL_STREAMLINER.
    _load_persisted_learned_skills()
    if is_skill_metadata_inspection_query(prompt) and not any(
        kw in p for kw in ["learn new skill", "learn skill", "add new skill", "add skill", "autonomously learn"]
    ):
        for slug, skill_info in GEMINI_PRO_SKILLS_REGISTRY.items():
            if not isinstance(skill_info, dict) or not skill_info.get("learned_at"):
                continue
            cmds = [str(c).lower() for c in skill_info.get("commands", []) if c]
            title_clean = re.sub(r"\s*\(autonomously learned skill\)\s*", "", str(skill_info.get("title", "")).lower()).strip()
            if (
                slug in p
                or (title_clean and len(title_clean) >= 4 and title_clean in p)
                or any(c in p for c in cmds if c not in ["query_gemini_skills", "autonomously_learn_and_add_skill"])
            ):
                return ("tool_query_gemini_skills", slug)

    # J.A.R.V.I.S. Upgrades & Android Mobile Bridge Routing (JRV-01 .. JRV-06)
    if any(kw in p for kw in [
        "wake word", "ambient listening", "ambient voice", "jarvis voice",
        "barge in", "barge-in", "listen ambiently", "hey bud", "wake-word"
    ]):
        return ("tool_ambient_wake_word", prompt)

    if any(kw in p for kw in [
        "look at my screen", "perceive screen", "look at screen", "screen vision",
        "webcam vision", "look at webcam", "scan with camera", "visual perception",
        "see my screen", "what is on my screen", "screen capture", "optical sensor"
    ]):
        src = "webcam" if any(w in p for w in ["webcam", "camera", "optical"]) else "screen"
        return ("tool_perceive_visual_environment", (src, prompt))

    if any(kw in p for kw in [
        "holographic hud", "render holographic", "jarvis hud", "stark workshop hud",
        "3d cad hud", "holographic cad", "holographic"
    ]):
        return ("tool_render_jarvis_holographic_hud", prompt)

    if any(kw in p for kw in [
        "house party protocol", "activate swarm", "deploy swarm", "house party",
        "/swarm", "multi-agent swarm", "swarm protocol"
    ]):
        return ("tool_house_party_swarm", prompt)

    if any(kw in p for kw in [
        "situational briefing", "welcome back briefing", "proactive briefing",
        "jarvis briefing", "system status briefing", "morning briefing"
    ]):
        return ("tool_situational_briefing", prompt)

    if any(kw in p for kw in [
        "export 3d print stl", "slice cad", "3d print stl", "export stl",
        "send to 3d printer", "stl file", "3d print blueprint"
    ]):
        return ("tool_export_cad_to_3d_print_stl", prompt)

    if any(kw in p for kw in [
        "iot control", "smart lab", "home assistant", "smart environment", "lab lighting"
    ]):
        return ("tool_dispatch_iot_smart_environment", prompt)

    if any(kw in p for kw in [
        "mobile bridge", "android bridge", "start mobile bridge", "stop mobile bridge",
        "mobile status", "connect phone", "pair phone", "pocket node", "android app", "android pwa"
    ]):
        return ("tool_manage_mobile_bridge", prompt)

    if any(kw in p for kw in [
        "proactive coworker", "coworker brief", "human-in-the-loop approval",
        "approve coworker", "reject coworker", "schedule coworker", "openduet"
    ]):
        return ("tool_proactive_coworker", prompt)

    if any(kw in p for kw in [
        "opera webai", "webai runner", "local gemma 4", "gemma 4 inference",
        "run on-device model", "webgpu ai"
    ]):
        return ("tool_local_or_gemma_inference", prompt)

    if any(kw in p for kw in [
        "hallmark theme", "hallmark design", "anti-slop", "50 themes",
        "list hallmark", "design with hallmark"
    ]):
        return ("tool_design_with_hallmark", prompt)

    if any(kw in p for kw in [
        "simready", "sim ready", "openusd physics", "generate usda",
        "compress glb", "optimize 3d", "webgl lod", "nvidia 3d"
    ]):
        return ("tool_simready_3d_assets", prompt)

    if any(kw in p for kw in [
        "mesh llm", "skippy stage", "stage split", "split 70b",
        "distributed mesh", "pool gpu", "mesh cluster"
    ]):
        return ("tool_distributed_mesh_cluster", prompt)

    if any(kw in p for kw in [
        "teacher-student", "teacher agent", "distill trajectory",
        "distill skill", "nanbeige", "preserve thinking", "512k context"
    ]):
        return ("tool_distill_teacher_student", prompt)

    if any(kw in p for kw in [
        "google flow", "flow storyboard", "scenebuilder", "ai filmmaking",
        "create storyboard", "assemble film timeline"
    ]):
        return ("tool_google_flow_studio", prompt)

    if any(kw in p for kw in [
        "notebooklm", "gemini notebook", "audio overview", "podcast overview",
        "notebook study guide", "notebook mindmap", "notebook mind map", "video overview"
    ]):
        return ("tool_gemini_notebooklm", prompt)

    if any(kw in p for kw in [
        "nano banana", "nanobanana", "gemini-3-pro-image", "nano-banana-2.1",
        "multi-image fusion"
    ]):
        return ("tool_nano_banana_pro", prompt)

    if any(kw in p for kw in [
        "veo video", "veo 3", "omni flash", "omni-1.2-flash", "generate video",
        "text to video", "first frame to video", "extend video", "keyframe transition"
    ]):
        return ("tool_veo_omni_flash", prompt)

    if any(kw in p for kw in [
        "lyria", "lyria 3.5", "compose music", "generate music", "create soundtrack",
        "compose a song", "generate a song"
    ]):
        return ("tool_lyria_music", prompt)

    if any(kw in p for kw in [
        "vibe code", "vibe coding", "vibe-code", "vibe build", "vibe app",
        "refine vibe"
    ]):
        return ("tool_vibe_coding", prompt)

    if any(kw in p for kw in [
        "assimilate new tool", "assimilate tool", "discover new tools",
        "incorporate new tools", "auto assimilate", "tool assimilation"
    ]):
        return ("tool_assimilate_new_tool", prompt)

    if any(kw in p for kw in [
        "unify bud genius", "unified ecosystem", "sync all instances",
        "align repositories", "sync google drive repository", "augment drive instances"
    ]):
        return ("tool_unified_ecosystem_sync", prompt)

    if any(kw in p for kw in [
        "instinct whatsapp", "whatsapp hard-rail", "whatsapp hardrail",
        "companion control plane", "ephemeral virtual card", "whatsapp group sandbox",
        "sovereign purge", "whatsapp webhook"
    ]):
        return ("tool_instinct_whatsapp_hardrail", prompt)

    if any(kw in p for kw in [
        "sip-10", "sip10", "sip-10 shard", "sip10 shard", "ten-shard", "master_index.json"
    ]):
        return ("tool_manage_sip10_shards", prompt)

    if any(kw in p for kw in [
        "my telos", "telos profile", "telos gap", "update telos", "telos interview", "ideal state gap",
        "manage_telos_profile", "manage_telos_context",
    ]):
        return ("tool_manage_telos_profile", prompt)

    if any(kw in p for kw in [
        "bud_genius doctor", "run doctor", "capability doctor", "degradation table", "health scorecard"
    ]):
        return ("tool_run_bud_genius_doctor", prompt)

    if any(kw in p for kw in [
        "scan conflicts", "conflict scanner", "audit skill conflicts", "check skill collisions"
    ]):
        return ("tool_scan_bud_genius_conflicts", prompt)

    if any(kw in p for kw in [
        "threat model", "estate risk register", "injection surfaces", "sensitive data map"
    ]):
        return ("tool_manage_estate_threat_model", prompt)

    if any(kw in p for kw in ["first principles", "challenge assumptions", "deconstruct from fundamentals"]):
        return ("tool_cognitive_framework", ("first_principles", prompt))
    if any(kw in p for kw in ["red team this", "red-team this", "devil's advocate", "stress test this idea"]):
        return ("tool_cognitive_framework", ("red_team", prompt))
    if any(kw in p for kw in ["convene council", "specialist council", "multi-perspective debate"]):
        return ("tool_cognitive_framework", ("council", prompt))
    if any(kw in p for kw in ["extract wisdom", "extract alpha", "highest-alpha ideas"]):
        fw_mode = "extract_alpha" if "alpha" in p else "extract_wisdom"
        return ("tool_cognitive_framework", (fw_mode, prompt))
    if any(kw in p for kw in ["root cause analysis", "five whys", "5 whys", "blameless postmortem", "fishbone analysis"]):
        return ("tool_cognitive_framework", ("root_cause_analysis", prompt))
    if any(kw in p for kw in ["systems thinking", "causal loop", "meadows leverage", "feedback loops analysis"]):
        return ("tool_cognitive_framework", ("systems_thinking", prompt))
    if any(kw in p for kw in ["herdr workspace", "herdr status", "herdr panes", "herdr agents", "herdr config", "herdr bridge"]):
        return ("tool_manage_herdr_workspace", prompt)

    # 1. Identity & Google Drive Memory Shards (500 GB Dedicated Allocation)
    if any(kw in p for kw in [
        "shard", "shards", "google drive shards", "drive shards", "connectivity",
        "confirm identity", "who are you", "what is your identity", 
        "show identity", "tell me about yourself", "your framework", "identify yourself",
        "define yourself", "introduce yourself", "describe yourself",
    ]):
        return ("tool_confirm_identity_and_shards", None)

    # 2. Travel & Flight Booking (Auto-extracts origin, dest, dates & opens Google Flights)
    if any(kw in p for kw in [
        "flight", "flights", "book a return ticket", "book return ticket", "book ticket",
        "return ticket", "airline", "kuwait-amman", "kuwait to amman", "kwi to amm", 
        "fly to", "booking online", "round trip"
    ]) and any(w in p for w in ["book", "ticket", "flight", "flights", "kuwait", "amman", "travel", "return"]):
        return ("tool_book_flights", prompt)

    # 3. Commercial Real Estate & Office Space in Kuwait
    if any(kw in p for kw in [
        "office space", "office for rent", "offices for rent", "commercial space",
        "rent in kuwait", "office in kuwait", "commercial for rent", "space for rent", "target area"
    ]):
        return ("tool_office_space", prompt)

    # 4. Gmail & Google Tasks Audit
    if any(kw in p for kw in [
        "read my gmail", "read gmail", "opened tasks", "open tasks", 
        "tasks in gmail", "gmail tasks", "tasks are available since"
    ]) or ("gmail" in p and ("task" in p or "report" in p or "open" in p)):
        return ("tool_gmail_tasks", prompt)

    # 5. CAD Drawings Creation, PDF Conversion & FreeCAD Integration
    if any(kw in p for kw in [
        "cad drawing", "cad drawings", "create cad", "draw cad", "make cad",
        "freecad", "technical drawing", "engineering drawing", "convert cad to pdf",
        "convert to pdf", "convert cad", "cad to pdf", "dxf to pdf", "fcstd to pdf",
        "generate drawing", "mechanical drawing", "blueprint", "cad model", "cad file"
    ]) or (("cad" in p or "freecad" in p or "drawing" in p) and any(w in p for w in ["pdf", "dxf", "create", "convert", "model", "draw", "generate"])):
        if any(w in p for w in ["convert", "to pdf"]) and any(ext in p for ext in [".fcstd", ".dxf", ".step", ".stp", ".svg"]):
            for tok in prompt.split():
                clean_tok = tok.strip("\"' ,;")
                if any(clean_tok.lower().endswith(ext) for ext in [".fcstd", ".dxf", ".step", ".stp", ".svg"]):
                    return ("tool_convert_cad_to_pdf", clean_tok)
            return ("tool_convert_cad_to_pdf", prompt)
        elif any(w in p for w in ["what is freecad", "knowledge base", "capabilities of freecad", "tell me about freecad", "knowledge base of freecad"]):
            return ("tool_freecad_knowledge", prompt)
        else:
            return ("tool_create_cad_drawing", prompt)

    # 6. Gemini Pro Skills Registry, Capabilities & Tools Directory
    if any(kw in p for kw in [
        "what skills", "list skills", "available skills", "gemini skills",
        "show skills", "all skills", "skills available", "skills registry",
        "skills in budgenius", "available gemini pro tools", "list all available gemini pro",
        "tell me what you can do", "what can you do", "what you can do",
        "what are your capabilities", "your capabilities", "agent capabilities",
        "inspect all agent capabilities", "list capabilities", "show capabilities",
        "list core capabilities", "query_gemini_skills",
    ]):
        return ("tool_query_gemini_skills", prompt)

    # 7. Generative UI Interactive Widgets & Dashboards
    if any(kw in p for kw in [
        "generative ui", "render ui", "create widget", "render dashboard",
        "telemetry dashboard", "interactive widget", "generate ui", "ui widget", "sales dashboard"
    ]):
        return ("tool_render_generative_ui", prompt)

    # 8. Scientific Research, Literature & Bioinformatics
    if any(kw in p for kw in [
        "scientific research", "research paper", "arxiv", "pubmed", "biorxiv",
        "alphafold", "uniprot", "chembl", "pubchem", "protein structure", "genomic variant",
        "crispr research", "medical research", "biomedical research"
    ]):
        return ("tool_scientific_research", prompt)

    # 9. Cloud Data Pipelines (BigQuery ML, Airflow, Dataflow, PySpark, Firestore)
    if any(kw in p for kw in [
        "cloud pipeline", "data pipeline", "bigquery ml", "airflow dag", "composer dag",
        "dataflow pipeline", "apache beam", "pyspark pipeline", "dbt model", "firestore rules",
        "pipeline for bigquery", "pipeline for airflow"
    ]):
        return ("tool_cloud_data_pipeline", prompt)

    # 10. Code Quality, WCAG 2.1 AA Accessibility & CWV Auditing
    if any(kw in p for kw in [
        "accessibility audit", "a11y audit", "wcag", "aria audit", "core web vitals",
        "lcp audit", "memory leak audit", "audit code", "code audit"
    ]):
        return ("tool_audit_code_and_a11y", prompt)

    # 11. Multimodal Gemini SDK Studio
    if any(kw in p for kw in [
        "gemini live", "omni flash", "multimodal pipeline", "gemini streaming",
        "structured output gemini", "google-genai sdk"
    ]):
        return ("tool_gemini_multimodal", prompt)

    # 12. Flutter & Dart Architecture
    if any(kw in p for kw in [
        "flutter architecture", "flutter widget", "responsive flutter",
        "dart ffi", "flutter responsive", "flutter layout"
    ]):
        return ("tool_flutter_architecture", prompt)

    # 13. Quantitative Finance & Algorithmic Trading
    if any(kw in p for kw in [
        "trading strategy", "trading algorithm", "algorithmic trading", "alpaca trading",
        "online trading strategy", "portfolio risk", "markowitz", "mean-variance", "kelly criterion",
        "trade stocks", "trade crypto", "market order with risk", "var risk", "cvar risk"
    ]):
        if any(w in p for w in ["portfolio", "account status", "open positions", "risk audit", "var", "cvar", "risk assessment"]):
            return ("tool_trading_portfolio_and_risk", prompt)
        else:
            return ("tool_online_trading_strategy", prompt)

    # 14. Trading Funds Transfer (KEM Wallet / Visa)
    if any(kw in p for kw in [
        "transfer fund", "transfer funds", "deposit fund", "deposit funds",
        "kem wallet", "visa transfer", "deposit via visa", "transfer via kem",
        "fund trading", "fund account", "add funds", "deposit money", "transfer money to trading"
    ]):
        return ("tool_transfer_trading_funds", prompt)

    # 15. Voice & Audio Reasoning / Speech Synthesis
    if any(kw in p for kw in [
        "record voice", "listen to me", 
        "record audio", "microphone sample", "record mic", "voice input"
    ]):
        return ("tool_record_microphone", prompt)

    if any(kw in p for kw in [
        "voice reasoning", "audio reasoning", "analyze audio", "multimodal audio", "transcribe audio"
    ]):
        return ("tool_audio_voice_reasoning", prompt)

    if any(kw in p for kw in [
        "speak text", "read aloud", "speech synthesis", "synthesize voice", "say aloud"
    ]):
        return ("tool_synthesize_voice", prompt)

    # 16. Google Antigravity IDE Launch, Status & Code Lens Actions
    if any(kw in p for kw in [
        "antigravity ide", "launch ide", "open ide", "start ide",
        "open in antigravity", "launch antigravity ide", "code lens", "codelens",
        "visual diff", "sync antigravity workspace", "antigravity status",
        "ide status", "supercomplete", "inline command ctrl+i"
    ]) or ("antigravity" in p and any(w in p for w in ["ide", "launch", "open", "editor", "status", "codelens", "diff"])):
        if any(w in p for w in ["status", "diagnostic", "version", "check ide", "is antigravity"]):
            return ("tool_antigravity_ide_status", None)
        elif any(w in p for w in ["sync", "rules", "workspace customization"]):
            return ("tool_sync_antigravity_ide_workspace", prompt)
        elif any(w in p for w in ["code lens", "codelens", "explain code", "refactor code", "write tests"]):
            return ("tool_antigravity_ide_action", prompt)
        else:
            return ("tool_launch_antigravity_ide", prompt)

    # 17. Inkscape 1.4.2 Vector Graphics & Sozi 23.7.25 Nonlinear Presentations
    if any(kw in p for kw in [
        "/sozi", "sozi presentation", "create sozi", "make sozi", "generate sozi",
        "zooming presentation", "nonlinear presentation", "open sozi", "launch sozi", "sozi"
    ]):
        if any(w in p for w in ["launch sozi", "open sozi", "start sozi"]) and not any(w in p for w in ["create", "generate", "make", "presentation", "about", "on", "for"]):
            return ("tool_launch_inkscape_or_sozi", ("sozi", ""))
        return ("tool_create_sozi_presentation", prompt)

    if any(kw in p for kw in [
        "/inkscape", "inkscape", "inkview", "vector graphic", "svg diagram",
        "layered svg", "convert svg", "svg to pdf", "svg to png", "svg to dxf", "svg to eps"
    ]):
        if any(w in p for w in ["launch inkscape", "open inkscape", "start inkscape"]) and not any(w in p for w in ["create", "draw", "generate", "make", "convert"]):
            return ("tool_launch_inkscape_or_sozi", ("inkscape", ""))
        if "inkview" in p:
            return ("tool_launch_inkscape_or_sozi", ("inkview", ""))
        if any(w in p for w in ["convert", "export", "object-to-path", "--actions"]) and any(ext in p for ext in [".svg", ".pdf", ".eps", ".emf"]):
            return ("tool_convert_inkscape", prompt)
        return ("tool_create_inkscape_vector", prompt)

    # 18. Local User & Host Introspection
    if any(kw in p for kw in [
        "confirm local user", "who am i", "current user", "local user", 
        "confirm user", "what is the user", "authorized user", "host machine", "who is the user"
    ]):
        return ("tool_confirm_local_user", None)

    # 19. File Download: Romeo and Juliet
    if ("download" in p or "fetch" in p or "get" in p) and ("romeo" in p or "juliet" in p or "juliette" in p):
        return ("tool_download_romeo_juliet", None)

    # 20. Directory & Drive Listing (Only if NOT reading a file)
    is_file_operation = any(ext in p for ext in [".txt", ".py", ".json", ".csv", ".log", ".md", ".pdf", ".pptx", ".docx", ".xlsx", ".html", ".xml"]) or any(w in p for w in ["read the file", "read file", "inspect the", "lines of", "first line", "first 3 lines", "content of file"])

    if not is_file_operation:
        dir_patterns = [
            "file list", "list file", "list files", "give file list",
            "show files", "show directory", "read directory", "list directory",
            "directory contents", "dir c:", "dir c:\\", "ls c:", "ls c:\\",
            "read c:", "read c:\\", "directory c:", "directory c", "c drive contents"
        ]
        has_dir_action = any(kw in p for kw in dir_patterns)
        if has_dir_action:
            if "c:" in p or "c:\\" in p or "directory c" in p or "c drive" in p:
                target_path = "C:\\"
            elif "d:" in p or "d:\\" in p or "directory d" in p or "d drive" in p:
                target_path = "D:\\"
            else:
                target_path = "C:\\"
                for token in prompt.split():
                    clean_token = token.strip("\"' ,;")
                    if os.path.isdir(clean_token):
                        target_path = clean_token
                        break
            return ("tool_read_directory", target_path)

    # 21. Direct File Reading (Fast Path)
    if is_file_operation and any(w in p for w in ["inspect", "read", "show", "cat", "view", "open", "lines", "content", "analyze", "summarize", "review"]):
        for token in prompt.split():
            clean_tok = token.strip("\"' ,;()[]@")
            if any(clean_tok.lower().endswith(ext) for ext in [".txt", ".py", ".json", ".csv", ".log", ".md", ".pdf", ".pptx", ".docx", ".xlsx", ".html", ".xml"]) or os.path.isfile(clean_tok):
                lines_match = re.search(r'(?:first\s+)?(\d+)\s+lines', p)
                max_l = int(lines_match.group(1)) if lines_match else 200
                return ("tool_read_file", (clean_tok, max_l, prompt))

    # 22. System Specs / Hardware Info
    if any(kw in p for kw in [
        "system info", "system specs", "hardware specs", "machine specs",
        "disk space", "storage space", "free disk", "free space on drive", "how much free disk"
    ]):
        return ("tool_system_info", None)

    # 23. Chrome / Web Browser Sessions
    if any(kw in p for kw in [
        "open google chrome", "open chrome", "launch chrome", "start chrome",
        "new session of google chrome", "new session of chrome", "open a new session of google chrome",
        "open browser", "launch browser"
    ]):
        return ("tool_open_chrome", prompt)

    # 24. Engineering Resilient Intelligence Hard-Rail Doctrine, Governance & Anti-Psychopathy Audits (mkalhaj)
    if any(kw in p for kw in [
        "resilience audit", "antipsychopathy audit", "anti-psychopathy audit", "agentic psychopathy",
        "mtsd", "cfup", "ipas", "rpsr", "sentinel swarm", "honeypot sinkhole",
        "audit model algorithms", "existing model algorithms"
    ]):
        return ("tool_resilience_audit", prompt)

    if any(kw in p for kw in [
        "hard-rail doctrine", "hard rail doctrine", "resilient intelligence", "safe degradation",
        "mkalhaj", "mohammed al-haj khalil", "50% baseline", "50% floor", "diagnostic floor",
        "server-level red line", "honest task inability", "governance action list",
        "four pillars of resilient", "decentralized multi-agent defense"
    ]):
        return ("tool_inspect_resilient_doctrine", prompt)

    # 25. Task 1: Autonomously Learn & Add New Skills for Self-Improvement
    if any(kw in p for kw in [
        "learn new skill", "learn skill", "add new skill", "add skill",
        "autonomously learn", "self improvement skill", "self-improvement skill"
    ]):
        return ("tool_learn_new_skill", prompt)

    # 26. Task 2: Autonomous Roll-Back to Confirmed, Safe Restore Point
    if any(kw in p for kw in [
        "restore point", "safe restore", "roll-back to", "rollback to",
        "autonomous rollback", "autonomously roll-back", "autonomously rollback"
    ]):
        return ("tool_rollback_restore_point", prompt)

    # 27. Task 3: Self-Update with Mandatory Full Report
    if any(kw in p for kw in [
        "self update", "self-update", "update yourself", "update agent",
        "run self update", "perform self update"
    ]):
        return ("tool_self_update_agent", prompt)

    # 28. Task 4: Live Internet Access
    if any(kw in p for kw in [
        "access the internet", "access live internet", "live internet",
        "fetch url", "browse url", "search the internet"
    ]) or re.search(r"^https?://", p):
        return ("tool_access_live_internet", prompt)

    # 29. Task 5: Local Machine Windows Startup Apps Integration
    if any(kw in p for kw in [
        "startup app", "startup apps", "windows startup", "local machine startup",
        "include in startup", "remove from startup", "autostart"
    ]):
        return ("tool_manage_startup_app", prompt)

    # 30. Task 6: Persistent Background Execution Until Terminated by User
    if any(kw in p for kw in [
        "background daemon", "run in the background", "persistently run",
        "persistantly run", "stop background", "start background", "daemon status"
    ]):
        return ("tool_manage_background_daemon", prompt)

    # 31. Task 7: Dedicated Google Cloud Storage Continuity (Extended Local Power-Off Failover)
    if any(kw in p for kw in [
        "google cloud storage", "dedicated google cloud", "cloud continuity",
        "extended periods of time", "local machine is off", "gcs continuity", "cloud failover"
    ]):
        return ("tool_sync_gcs_continuity", prompt)

    # 32. Task 8A: Continuous Anytime Online Skill Learning (0s Idle Gate + Online)
    if any(kw in p for kw in [
        "dormant learning", "learn while dormant", "learning while dormant", "dormant online",
        "idle for more than 5 minutes", "idle learning", "dormant status", "trigger dormant",
        "online skill learning", "anytime learning", "continuous learning", "online learning status"
    ]):
        return ("tool_manage_dormant_learning", prompt)

    # 33. Task 8B: Peer-Mind Polymathic Brainstorming (Politics to Astrophysics)
    if any(kw in p for kw in [
        "peer mind", "peermind", "brainstorm new ideas", "politics to astrophysics",
        "polymathic brainstorm", "dialectical brainstorm"
    ]):
        return ("tool_peer_mind_brainstorm", prompt)

    return None


from ._fastpath_dispatch_helpers import (  # noqa: E402,F401
    _dispatch_matched_tool,
    _tool_confirm_identity,
    _tool_confirm_local_user,
    _tool_download_romeo_juliet,
    _tool_read_directory,
)

