"""
Bud_Genius 2.0 — Extracted Declarative Fast-Path Slash & Proxy Tables (`_fastpath_trigger_tables.py`)
Companion helper module for `intent_fastpath.py` (`C-10` modularization) housing the 80+ lazy tool
proxy targets, MCP tool mapping table, and Stage-1 slash/@filepath attachment matcher.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

from .mcp_bridge import MCP_BRIDGE

_FASTPATH_TO_MCP_TOOL_MAP: Dict[str, str] = {
    "tool_read_file": "read_local_file",
    "tool_read_directory": "list_local_directory",
    "tool_gmail_tasks": "read_and_audit_gmail_tasks",
    "tool_scientific_research": "execute_scientific_research",
    "tool_book_flights": "book_and_search_flights",
    "tool_office_space": "search_commercial_offices",
    "tool_access_live_internet": "access_live_internet",
    "tool_web_search_gemini_grounded": "web_search_gemini_grounded",
    "tool_perceive_visual_environment": "perceive_visual_environment",
    "tool_audio_voice_reasoning": "audio_voice_reasoning_pipeline",
    "tool_record_microphone": "transcribe_audio_sample",
    "tool_gemini_notebooklm": "manage_gemini_notebooklm",
    "tool_instinct_whatsapp_hardrail": "orchestrate_instinct_whatsapp_hardrail",
    "tool_download_romeo_juliet": "access_live_internet",
    "tool_antigravity_ide_action": "read_local_file",
}

_FASTPATH_LAZY_TOOL_TARGETS: Dict[str, str] = {
    "_launch_browser_url": "tools.os_filesystem",
    "access_live_internet": "tools.workspace_comms",
    "assimilate_new_tool_capability": "tools.lifeos_cognition",
    "audio_voice_reasoning_pipeline": "tools.creative_media_suite",
    "audit_code_and_a11y": "tools.os_filesystem",
    "autonomous_rollback_to_restore_point": "tools.lifeos_cognition",
    "autonomously_learn_and_add_skill": "tools.lifeos_cognition",
    "book_and_search_flights": "tools.workspace_comms",
    "build_cloud_data_pipeline": "tools.workspace_comms",
    "compose_lyria_music": "tools.creative_media_suite",
    "confirm_identity_and_shards": "tools.workspace_comms",
    "convert_cad_to_pdf": "tools.cad_3d_engineering",
    "convert_or_process_with_inkscape": "tools.creative_media_suite",
    "create_cad_drawing": "tools.cad_3d_engineering",
    "create_inkscape_vector_graphic": "tools.creative_media_suite",
    "create_interactive_artifact": "tools.creative_media_suite",
    "create_sozi_presentation": "tools.creative_media_suite",
    "design_with_hallmark_themes": "tools.creative_media_suite",
    "dispatch_iot_smart_environment": "tools.workspace_comms",
    "distill_teacher_agent_trajectory": "tools.lifeos_cognition",
    "execute_antigravity_ide_action": "tools.mesh_cluster",
    "execute_cognitive_framework": "tools.lifeos_cognition",
    "execute_house_party_swarm": "tools.mesh_cluster",
    "execute_online_trading_strategy": "tools.quant_trading",
    "execute_scientific_research": "tools.workspace_comms",
    "export_cad_to_3d_print_stl": "tools.cad_3d_engineering",
    "generate_gemini_image": "tools.creative_media_suite",
    "generate_nano_banana_pro_image": "tools.creative_media_suite",
    "generate_proactive_situational_briefing": "tools.mesh_cluster",
    "generate_veo_omni_flash_video": "tools.creative_media_suite",
    "get_antigravity_ide_status": "tools.mesh_cluster",
    "get_system_info": "tools.os_filesystem",
    "git_workspace_status_diff": "tools.os_filesystem",
    "inspect_resilient_doctrine_and_governance": "tools.lifeos_cognition",
    "launch_antigravity_ide": "tools.mesh_cluster",
    "launch_inkscape_or_sozi": "tools.creative_media_suite",
    "list_local_directory": "tools.os_filesystem",
    "manage_ambient_wake_word": "tools.creative_media_suite",
    "manage_dormant_online_learning": "tools.lifeos_cognition",
    "manage_estate_threat_model": "tools.lifeos_cognition",
    "manage_flutter_architecture": "tools.os_filesystem",
    "manage_gemini_context_and_memory": "tools.workspace_comms",
    "manage_gemini_notebooklm": "tools.workspace_comms",
    "manage_herdr_workspace": "tools.lifeos_cognition",
    "manage_local_startup_app": "tools.mesh_cluster",
    "manage_mobile_bridge": "tools.mesh_cluster",
    "manage_persistent_background_daemon": "tools.mesh_cluster",
    "manage_proactive_coworker_agent": "tools.mesh_cluster",
    "manage_sip10_shards": "tools.workspace_comms",
    "manage_telos_profile": "tools.lifeos_cognition",
    "map_workspace_symbols": "tools.os_filesystem",
    "orchestrate_distributed_mesh_cluster": "tools.mesh_cluster",
    "orchestrate_gemini_multimodal": "tools.creative_media_suite",
    "orchestrate_google_flow_studio": "tools.creative_media_suite",
    "orchestrate_instinct_whatsapp_hardrail": "tools.workspace_comms",
    "peer_mind_brainstorm": "tools.lifeos_cognition",
    "perceive_visual_environment": "tools.creative_media_suite",
    "query_freecad_knowledge": "tools.cad_3d_engineering",
    "query_gemini_skills": "tools.lifeos_cognition",
    "query_or_optimize_3d_sim_assets": "tools.cad_3d_engineering",
    "query_trading_portfolio_and_risk": "tools.quant_trading",
    "read_and_audit_gmail_tasks": "tools.workspace_comms",
    "read_local_file": "tools.os_filesystem",
    "record_microphone_sample": "tools.creative_media_suite",
    "render_generative_ui": "tools.creative_media_suite",
    "render_jarvis_holographic_hud": "tools.cad_3d_engineering",
    "run_bud_genius_doctor": "tools.lifeos_cognition",
    "run_local_or_gemma_inference": "tools.mesh_cluster",
    "run_local_python_sandbox": "tools.os_filesystem",
    "run_resilience_and_antipsychopathy_audit": "tools.lifeos_cognition",
    "scan_bud_genius_conflicts": "tools.lifeos_cognition",
    "search_commercial_offices": "tools.workspace_comms",
    "self_update_agent": "tools.lifeos_cognition",
    "sync_antigravity_ide_workspace": "tools.mesh_cluster",
    "sync_google_cloud_storage_continuity": "tools.mesh_cluster",
    "synchronize_unified_bud_genius_ecosystem": "tools.workspace_comms",
    "synthesize_voice_speech": "tools.creative_media_suite",
    "transcribe_audio_sample": "tools.creative_media_suite",
    "transfer_trading_funds": "tools.quant_trading",
    "vibe_code_application": "tools.creative_media_suite",
    "web_search_gemini_grounded": "tools.workspace_comms",
}


def _make_fastpath_lazy_proxy(tool_name: str, module_path: str) -> Any:
    """Table-driven lazy dispatcher backed by MCP_BRIDGE (0ms import overhead, zero repetitive boilerplate)."""
    def _fastpath_proxy(*args: Any, **kwargs: Any) -> Any:
        fn = MCP_BRIDGE.get_tool_callable(tool_name)
        if fn is None:
            fn = MCP_BRIDGE.resolve_lazy_callable(tool_name, module_path, tool_name)
        if not callable(fn):
            raise RuntimeError(f"Fast-path lazy callable '{module_path}.{tool_name}' could not be resolved.")
        return fn(*args, **kwargs)

    _fastpath_proxy.__name__ = tool_name
    _fastpath_proxy.__qualname__ = tool_name
    return _fastpath_proxy


def match_stage1_slash_or_attachment(prompt: str) -> Optional[Tuple[str, Any]]:
    """Stage 1: Exact UI slash-commands (/ide, /inkscape, /sozi, /codelens, etc.) and @filepath attachments."""
    p = prompt.strip().lower()

    if p.startswith("/sozi"):
        return ("tool_create_sozi_presentation", prompt)
    if p.startswith("/inkscape"):
        return ("tool_create_inkscape_vector", prompt)
    if p.startswith("/ide"):
        return ("tool_launch_antigravity_ide", prompt[4:].strip())
    if p.startswith("/codelens"):
        return ("tool_antigravity_ide_action", prompt[9:].strip() or prompt)
    if p.startswith("/skills"):
        return ("tool_query_gemini_skills", prompt[7:].strip() or "all")
    if p.startswith("/doctrine"):
        return ("tool_inspect_resilient_doctrine", prompt[9:].strip() or "full")
    if p.startswith("/audit"):
        return ("tool_resilience_audit", prompt[6:].strip() or "all")
    if p.startswith("/update"):
        return ("tool_self_update_agent", prompt[7:].strip() or prompt)
    if p.startswith("/rollback"):
        return ("tool_rollback_restore_point", prompt[9:].strip() or "latest")
    if p.startswith("/peermind") or p.startswith("/brainstorm"):
        return ("tool_peer_mind_brainstorm", prompt)
    if p.startswith("/dormant"):
        return ("tool_manage_dormant_learning", prompt[8:].strip() or "status")
    if p.startswith("/ground"):
        return ("tool_web_search_gemini_grounded", prompt[7:].strip() or prompt)
    if p.startswith("/python"):
        return ("tool_run_local_python_sandbox", prompt[7:].strip() or "print('Python sandbox ready')")
    if p.startswith("/image"):
        return ("tool_generate_gemini_image", prompt[6:].strip() or prompt)
    if p.startswith("/canvas") or p.startswith("/artifact"):
        arg_txt = prompt.split(" ", 1)[1].strip() if " " in prompt else "BudGenius Canvas Artifact"
        return ("tool_create_interactive_artifact", arg_txt)
    if p.startswith("/memory"):
        return ("tool_manage_gemini_context_and_memory", prompt[7:].strip() or "status")
    if p.startswith("/symbols"):
        return ("tool_map_workspace_symbols", prompt[8:].strip())
    if p.startswith("/git"):
        return ("tool_git_workspace_status_diff", prompt[4:].strip() or "status")
    if p.startswith("/coworker"):
        return ("tool_proactive_coworker", prompt[9:].strip() or "brief")
    if p.startswith("/webai"):
        return ("tool_local_or_gemma_inference", prompt[6:].strip() or prompt)
    if p.startswith("/hallmark"):
        return ("tool_design_with_hallmark", prompt[9:].strip() or prompt)
    if p.startswith("/simready"):
        return ("tool_simready_3d_assets", prompt[9:].strip() or prompt)
    if p.startswith("/mesh"):
        return ("tool_distributed_mesh_cluster", prompt[5:].strip() or prompt)
    if p.startswith("/distill"):
        return ("tool_distill_teacher_student", prompt[8:].strip() or prompt)
    if p.startswith("/flow"):
        return ("tool_google_flow_studio", prompt[5:].strip() or prompt)
    if p.startswith("/notebooklm"):
        return ("tool_gemini_notebooklm", prompt[11:].strip() or prompt)
    if p.startswith("/notebook"):
        return ("tool_gemini_notebooklm", prompt[9:].strip() or prompt)
    if p.startswith("/nanobanana"):
        return ("tool_nano_banana_pro", prompt[11:].strip() or prompt)
    if p.startswith("/veo"):
        return ("tool_veo_omni_flash", prompt[4:].strip() or prompt)
    if p.startswith("/omni"):
        return ("tool_veo_omni_flash", prompt[5:].strip() or prompt)
    if p.startswith("/lyria"):
        return ("tool_lyria_music", prompt[6:].strip() or prompt)
    if p.startswith("/vibe"):
        return ("tool_vibe_coding", prompt[5:].strip() or prompt)
    if p.startswith("/assimilate"):
        return ("tool_assimilate_new_tool", prompt[11:].strip() or "discover")
    if p.startswith("/sync"):
        return ("tool_unified_ecosystem_sync", prompt[5:].strip() or "full_sync")
    if p.startswith("/unify"):
        return ("tool_unified_ecosystem_sync", prompt[6:].strip() or "full_sync")
    if p.startswith("/ecosystem"):
        return ("tool_unified_ecosystem_sync", prompt[10:].strip() or "status")
    if p.startswith("/instinct"):
        return ("tool_instinct_whatsapp_hardrail", prompt[9:].strip() or "status")
    if p.startswith("/whatsapp"):
        return ("tool_instinct_whatsapp_hardrail", prompt[9:].strip() or "status")
    if p.startswith("/sip10"):
        return ("tool_manage_sip10_shards", prompt[6:].strip() or "status")
    if p == "/new" or p.startswith("/new "):
        return ("tool_instinct_whatsapp_hardrail", "new_session " + prompt[4:].strip())
    if p == "/telos" or p.startswith("/telos "):
        return ("tool_manage_telos_profile", prompt[6:].strip() or "status")
    if p == "/doctor" or p.startswith("/doctor "):
        return ("tool_run_bud_genius_doctor", prompt[7:].strip() or "audit")
    if p == "/scan-conflicts" or p.startswith("/scan-conflicts "):
        return ("tool_scan_bud_genius_conflicts", prompt[15:].strip() or "all")
    if p == "/threatmodel" or p.startswith("/threatmodel "):
        return ("tool_manage_estate_threat_model", prompt[12:].strip() or "audit")
    if p == "/firstprinciples" or p.startswith("/firstprinciples "):
        return ("tool_cognitive_framework", ("first_principles", prompt[16:].strip()))
    if p == "/redteam" or p.startswith("/redteam "):
        return ("tool_cognitive_framework", ("red_team", prompt[8:].strip()))
    if p == "/council" or p.startswith("/council "):
        return ("tool_cognitive_framework", ("council", prompt[8:].strip()))
    if p == "/extractwisdom" or p.startswith("/extractwisdom "):
        return ("tool_cognitive_framework", ("extract_wisdom", prompt[14:].strip()))
    if p == "/ew" or p.startswith("/ew "):
        return ("tool_cognitive_framework", ("extract_wisdom", prompt[3:].strip()))
    if p == "/ea" or p.startswith("/ea "):
        return ("tool_cognitive_framework", ("extract_alpha", prompt[3:].strip()))
    if p == "/rca" or p.startswith("/rca "):
        return ("tool_cognitive_framework", ("root_cause_analysis", prompt[4:].strip()))
    if p == "/systemsthinking" or p.startswith("/systemsthinking "):
        return ("tool_cognitive_framework", ("systems_thinking", prompt[16:].strip()))
    if p == "/herdr" or p.startswith("/herdr "):
        return ("tool_manage_herdr_workspace", prompt[6:].strip() or "status")

    is_cad_or_inkscape_conv = ("convert" in p or "export" in p) and any(
        ext in p for ext in [".fcstd", ".dxf", ".step", ".stp", ".svg", ".eps", ".emf"]
    )
    if not is_cad_or_inkscape_conv:
        full_path_match = re.search(
            r'@?((?:[A-Za-z]:[\\/]|/)[^\n\r"\'<>|*?]+?\.(?:pdf|pptx|docx|xlsx|txt|py|json|csv|log|md|html|xml))',
            prompt,
            re.IGNORECASE,
        )
        if full_path_match and (
            "@" in prompt or any(w in p for w in [
                "inspect", "read", "analyze", "analyse", "summarize", "summarise",
                "review", "view", "open", "show", "cat", "lines", "content",
                "presentation", "document", "report", "profile", "file", "slides",
            ])
        ):
            extracted_path = full_path_match.group(1).strip()
            lines_match = re.search(r'(?:first\s+)?(\d+)\s+lines', p)
            max_l = int(lines_match.group(1)) if lines_match else 250
            return ("tool_read_file", (extracted_path, max_l, prompt))

    return None
