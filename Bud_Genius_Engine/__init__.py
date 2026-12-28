"""
Bud_Genius 2.0 Package Initializer (Zero-Eager PEP 562 Lazy Re-Export Layer)
Allows daemons & gateways to import lightweight submodules (`a2a_protocol`, `host_vitals`,
`sqlite_state_store`, `hard_rail_kernel`) with ZERO loading of `Bud_Genius_Engine.py` or `tools/*`,
while delegating `from Bud_Genius_Engine import <symbol>` seamlessly via PEP 562 `__getattr__`.
"""

from __future__ import annotations

import importlib
from typing import Any

_BRAIN_MOD: Any = None


def __getattr__(name: str) -> Any:
    global _BRAIN_MOD
    if _BRAIN_MOD is None:
        _BRAIN_MOD = importlib.import_module(".Bud_Genius_Engine", __name__)
    return getattr(_BRAIN_MOD, name)


__all__ = [
    "BudGenius", "AgentState", "GEMINI_PRO_MODEL", "resolve_gemini_api_key", "main",
    "LOCAL_AND_WEB_TOOLS", "GEMINI_PRO_SKILLS_REGISTRY", "DRIVE_SHARDS", "TASK_HANDOVER", "TaskHandoverManager",
    "BUD_DEFAULT_MODEL", "ANTIGRAVITY_SDK_AVAILABLE",
    "RESILIENT_INTELLIGENCE_HARD_RAIL_DOCTRINE", "ResilientGovernanceEngine", "RESILIENT_GOVERNANCE",
    "PROTECTED_KERNEL_FILES", "require_hard_rail_clearance", "assert_target_not_protected",
    "verify_kernel_integrity", "compute_file_sha256",
    "atomic_write_json", "atomic_read_json", "resolve_workspace_root",
    "DEFAULT_TOOL_OUTPUT_ROOT", "resolve_tool_output_root", "resolve_tool_output_dir", "UI_WORKER_POOL", "shutdown_ui_worker_pool",
    "SQLITE_STATE_STORE", "DRIVE_SNAPSHOT_SCHEDULER", "SQLiteStateStore", "DriveSnapshotScheduler",
    "connect_sqlite_wal", "close_thread_connections", "run_with_sqlite_retry", "resolve_local_sqlite_db_path",
    "STORAGE_PARTITION_GUARD", "StoragePartitionGuard", "StoragePartitionQuotaError",
    "HARD_PARTITION_CEILING_BYTES", "WARNING_THRESHOLD_BYTES", "LOGICAL_SHARD_QUOTA_BYTES", "resolve_gdrive_partition_dir",
    "get_local_machine_idle_seconds", "check_live_internet_connectivity",
    "HerdrAgentReporter", "HERDR_REPORTER", "HERDR_BRIDGE_SKILL", "resolve_herdr_binary", "manage_herdr_workspace",
    "SKILL_STREAMLINER", "DEFAULT_FAST_MODEL", "DEPTH_0_DEFAULT_MODEL", "GEMINI_HELIUM_MODEL", "UI_SELECTABLE_MODELS",
    "GEMINI_4_ITERATIONS", "GEMINI_4_PRODUCTION_MODEL", "GEMINI_4_FLAGSHIP_MODEL",
    "normalize_model_name", "clear_model_cooldowns", "prune_restore_points",
    "MCP_BRIDGE", "MCP_SDK_AVAILABLE", "HardRailMCPBridge",
    "ADK_AVAILABLE", "DEFAULT_ADK_MODE", "VALID_ADK_MODES", "resolve_adk_mode", "get_active_adk_runtime_info",
    "execute_via_native_adk_runner", "probe_upstream_google_adk", "SQLITE_SESSION_SERVICE", "SQLiteWALSessionService",
    "GEAR_SEQUENTIAL_AGENT", "GearSequentialAgent", "GearParallelAgent", "GearSpecialistSpec", "GearHardRailCallbacks",
    "A2A_PROTOCOL_VERSION", "A2ATaskRouter", "build_agent_card", "fetch_agent_card", "is_local_or_lan_a2a_host", "send_a2a_task",
    "UNTRUSTED_DATA_SYSTEM_INVARIANT", "UNTRUSTED_DATA_READER_TOOLS", "normalize_untrusted_text",
    "fold_confusables_for_scan", "neutralize_closing_tags", "frame_untrusted_payload",
    "inspect_and_frame_untrusted_input", "wrap_tool_output_as_untrusted_data",
    "verify_python_sandbox_ast", "build_scrubbed_subprocess_env", "assert_path_not_secret_or_restricted",
    "safe_zlib_decompress", "safe_zip_read_member", "validate_safe_external_url", "safe_urlopen",
    "GatewayAuthRateLimiter", "validate_host_header", "ProvenanceReplayGuard", "PROVENANCE_REPLAY_GUARD",
    "scrub_sensitive_egress", "scrub_sensitive_structure", "decode_and_sanitize_email_header",
    "TurnTaintTracker", "validate_plugin_module_name", "read_bounded_http_body", "get_budgenius_logger",
    "LOG_ROTATION_MAX_BYTES", "LOG_ROTATION_BACKUP_COUNT",
    "resolve_budgenius_appdata_root", "enforce_owner_only_file_permissions", "CrossPlatformFileLock",
    "normalize_readable_text", "convert_markdown_tables_for_plain_view", "format_for_chat_display",
    "strip_markdown_for_plain_copy",
    "HUMAN_REVIEW_FLAG", "RULE4_UNGROUNDED_FLAG", "EVIDENCE_VERIFIED_TOOLS", "extract_untrusted_payload_texts",
    "verify_citations_and_claims", "try_parse_invoice_from_text", "verify_structured_document_extraction",
    "verify_tool_output_evidence", "batch_inspect_files",
    "ALLOWED_OSS_LICENSE_TOKENS", "DISALLOWED_THIRD_PARTY_AI_PACKAGES", "is_acceptable_oss_license",
    "normalize_and_validate_digest", "check_local_software_presence", "discover_oss_candidates",
    "install_oss_package", "oss_discover_software", "oss_install_software",
    "PROTECTED_SECURITY_MODULE_FILES", "resolve_whatsapp_verify_token", "build_whatsapp_webhook_server",
    "is_mic_requested", "is_tts_speaking", "_map_wpm_to_sapi_rate", "_sanitize_text_for_speech",
    "TIER_0_LOCAL_FREE", "TIER_1_ROUTINE", "TIER_2_AGENTIC", "TIER_3_FRONTIER", "TIER_1_ROUTINE_MODEL", "TIER_2_AGENTIC_MODELS",
    "TIER_3_FRONTIER_MODEL", "MODEL_PRICING_PER_1M_USD", "STATIC_CONSTITUTIONAL_SYSTEM_PREFIX",
    "DYNAMIC_CONTEXT_DELIMITER", "GeminiSpendCircuitBreaker", "GEMINI_SPEND_BREAKER",
    "should_route_tier0_local_ollama", "is_local_ollama_available", "try_execute_tier0_local_background",
    "classify_directive_cost_tier", "select_tiered_models_for_directive",
    "build_prefix_locked_system_instruction", "stabilize_tool_declarations_for_cache",
    "extract_thought_and_call_parts", "preserve_thought_signatures_in_history",
    "apply_strict_json_schema_if_required", "classify_gemini_failure_detailed",
    "execute_with_deterministic_retry", "resolve_production_api_version",
    "set_background_learning_paused", "is_background_learning_paused",
    "IMPLICIT_PREFIX_CACHE_MIN_TOKENS", "GEMINI_4_CACHE_WRITE_FEE_MULTIPLIER", "GEMINI_4_CACHE_WRITE_FEE_EFFECTIVE_DATE",
    "estimate_implicit_cache_eligibility", "is_after_january_12_cache_fee_cutoff", "detect_one_off_file_ingestion",
    "evaluate_one_off_ingestion_cache_policy", "apply_one_off_cache_bypass_to_config",
    "FREE_ELIGIBLE_MODEL_CASCADE", "FREE_QUOTA_GOVERNOR", "FreeFirstQuotaGovernor",
    "ensure_local_ollama_serving", "run_free_local_ollama_turn",
    "detect_high_confidence_callback_threats", "truncate_tool_result_preserving_markers",
    "StandaloneDriveMobileClient", "build_mobile_agent_card", "ensure_self_signed_mobile_tls_cert",
    "get_mobile_bridge_status", "start_mobile_bridge", "stop_mobile_bridge",
    "resolve_mobile_drive_sync_dirs", "read_standalone_mobile_drive_state",
    "stage_standalone_mobile_drive_update", "reconcile_pending_mobile_drive_updates",
]
