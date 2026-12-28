"""
Bud_Genius 2.0 Root Compatibility Re-Export Shim (DEF-01 Final Polish).

Entrypoint & Invocation Role:
- Kept at repository root for backward compatibility with existing scripts,
  manifests, and imports while delegating canonical singletons (`RESILIENT_GOVERNANCE`,
  `DRIVE_SHARDS`, `SQLITE_STATE_STORE`, `MCP_BRIDGE`) to `Bud_Genius_Engine`.
"""

from __future__ import annotations

import asyncio
import os
import sys
from typing import Any

_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from Bud_Genius_Engine.Bud_Genius_Engine import *  # noqa: F401,F403
from Bud_Genius_Engine.Bud_Genius_Engine import (  # noqa: F401
    BudGenius, AgentState, RESILIENT_GOVERNANCE, RESILIENT_INTELLIGENCE_HARD_RAIL_DOCTRINE,
    ResilientGovernanceEngine, DRIVE_SHARDS, GEMINI_PRO_SKILLS_REGISTRY, PROTECTED_KERNEL_FILES,
    require_hard_rail_clearance, assert_target_not_protected, verify_kernel_integrity,
    atomic_write_json, atomic_read_json, resolve_workspace_root,
    DEFAULT_TOOL_OUTPUT_ROOT, resolve_tool_output_root, resolve_tool_output_dir,
    SQLITE_STATE_STORE, DRIVE_SNAPSHOT_SCHEDULER, STORAGE_PARTITION_GUARD,
    HARD_PARTITION_CEILING_BYTES, WARNING_THRESHOLD_BYTES, LOGICAL_SHARD_QUOTA_BYTES,
    connect_sqlite_wal, close_thread_connections, run_with_sqlite_retry, resolve_local_sqlite_db_path, resolve_gdrive_partition_dir,
    UI_WORKER_POOL, audit_code_and_a11y, audit_code_and_ally,
    get_local_machine_idle_seconds, check_live_internet_connectivity,
    PEER_MIND_POLYMATH_CURRICULUM, DormantPeerMindLearningManager, DORMANT_PEER_MIND,
    manage_dormant_online_learning, peer_mind_brainstorm, manage_ambient_wake_word,
    perceive_visual_environment, render_jarvis_holographic_hud, execute_house_party_swarm,
    generate_proactive_situational_briefing, export_cad_to_3d_print_stl,
    dispatch_iot_smart_environment, manage_mobile_bridge,
    AMBIENT_WAKE_WORD, WIN32_SAPI_AVAILABLE, TASK_HANDOVER, TaskHandoverManager,
    edit_local_file_diff, map_workspace_symbols, git_workspace_status_diff, run_local_python_sandbox,
    web_search_gemini_grounded, generate_gemini_image, manage_gemini_context_and_memory, create_interactive_artifact,
    MCP_BRIDGE, MCP_SDK_AVAILABLE, HardRailMCPBridge,
    ADK_AVAILABLE, DEFAULT_ADK_MODE, VALID_ADK_MODES, resolve_adk_mode, get_active_adk_runtime_info,
    execute_via_native_adk_runner, probe_upstream_google_adk, SQLITE_SESSION_SERVICE, SQLiteWALSessionService,
    GEAR_SEQUENTIAL_AGENT, GearSequentialAgent, GearParallelAgent,
    GearSpecialistSpec, GearHardRailCallbacks,
    UNTRUSTED_DATA_SYSTEM_INVARIANT, UNTRUSTED_DATA_READER_TOOLS, normalize_untrusted_text,
    fold_confusables_for_scan, neutralize_closing_tags, frame_untrusted_payload,
    inspect_and_frame_untrusted_input, wrap_tool_output_as_untrusted_data,
    verify_python_sandbox_ast, build_scrubbed_subprocess_env, assert_path_not_secret_or_restricted,
    safe_zlib_decompress, safe_zip_read_member, validate_safe_external_url, safe_urlopen,
    GatewayAuthRateLimiter, validate_host_header, ProvenanceReplayGuard, PROVENANCE_REPLAY_GUARD,
    scrub_sensitive_egress, scrub_sensitive_structure, decode_and_sanitize_email_header,
    TurnTaintTracker, validate_plugin_module_name, read_bounded_http_body, get_budgenius_logger,
    LOG_ROTATION_MAX_BYTES, LOG_ROTATION_BACKUP_COUNT,
    resolve_budgenius_appdata_root, enforce_owner_only_file_permissions, CrossPlatformFileLock,
    normalize_readable_text, convert_markdown_tables_for_plain_view, format_for_chat_display, strip_markdown_for_plain_copy,
    HUMAN_REVIEW_FLAG, RULE4_UNGROUNDED_FLAG, EVIDENCE_VERIFIED_TOOLS, extract_untrusted_payload_texts,
    verify_citations_and_claims, try_parse_invoice_from_text, verify_structured_document_extraction,
    verify_tool_output_evidence, batch_inspect_files,
    ALLOWED_OSS_LICENSE_TOKENS, DISALLOWED_THIRD_PARTY_AI_PACKAGES, is_acceptable_oss_license,
    normalize_and_validate_digest, check_local_software_presence, discover_oss_candidates,
    install_oss_package, oss_discover_software, oss_install_software,
    PROTECTED_SECURITY_MODULE_FILES, resolve_whatsapp_verify_token, build_whatsapp_webhook_server,
    is_mic_requested, is_tts_speaking, _map_wpm_to_sapi_rate, _sanitize_text_for_speech,
    TIER_0_LOCAL_FREE, TIER_1_ROUTINE, TIER_2_AGENTIC, TIER_3_FRONTIER, TIER_1_ROUTINE_MODEL, TIER_2_AGENTIC_MODELS, TIER_3_FRONTIER_MODEL,
    MODEL_PRICING_PER_1M_USD, STATIC_CONSTITUTIONAL_SYSTEM_PREFIX, DYNAMIC_CONTEXT_DELIMITER,
    GeminiSpendCircuitBreaker, GEMINI_SPEND_BREAKER, should_route_tier0_local_ollama, is_local_ollama_available,
    classify_directive_cost_tier, select_tiered_models_for_directive,
    build_prefix_locked_system_instruction, stabilize_tool_declarations_for_cache, extract_thought_and_call_parts,
    preserve_thought_signatures_in_history, apply_strict_json_schema_if_required, classify_gemini_failure_detailed,
    execute_with_deterministic_retry, resolve_production_api_version, set_background_learning_paused, is_background_learning_paused,
    IMPLICIT_PREFIX_CACHE_MIN_TOKENS, GEMINI_4_CACHE_WRITE_FEE_MULTIPLIER, DEPTH_0_DEFAULT_MODEL, GEMINI_HELIUM_MODEL,
    estimate_implicit_cache_eligibility, evaluate_one_off_ingestion_cache_policy, apply_one_off_cache_bypass_to_config,
    FREE_ELIGIBLE_MODEL_CASCADE, FREE_QUOTA_GOVERNOR, FreeFirstQuotaGovernor,
    ensure_local_ollama_serving, run_free_local_ollama_turn,
    detect_high_confidence_callback_threats, truncate_tool_result_preserving_markers,
    StandaloneDriveMobileClient, build_mobile_agent_card, ensure_self_signed_mobile_tls_cert,
    get_mobile_bridge_status, start_mobile_bridge, stop_mobile_bridge, resolve_mobile_drive_sync_dirs,
    read_standalone_mobile_drive_state, stage_standalone_mobile_drive_update, reconcile_pending_mobile_drive_updates,
    main,
)
from Bud_Genius_Engine.a2a_protocol import (  # noqa: F401
    A2A_PROTOCOL_VERSION,
    A2ATaskRouter,
    build_agent_card,
    fetch_agent_card,
    is_local_or_lan_a2a_host,
    send_a2a_task,
)
from Bud_Genius_Engine import Bud_Genius_Engine as _CANONICAL_BRAIN


def __getattr__(name: str) -> Any:
    return getattr(_CANONICAL_BRAIN, name)


if __name__ == "__main__":
    asyncio.run(main())
