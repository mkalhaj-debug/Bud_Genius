"""
Shared lightweight imports for lazy-loaded `tools/*.py` domain plugins.
Imports zero sibling `tools/*.py` modules so each domain loads independently on demand.
"""

import ast
import asyncio
import ctypes
import difflib
import hashlib
import html
import json
import logging
import math
import os
import platform
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from typing import Any, Callable, Dict, List, Optional, Tuple, TypedDict

_WS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _WS_ROOT not in sys.path:
    sys.path.insert(0, _WS_ROOT)

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None  # type: ignore
    types = None  # type: ignore

from Bud_Genius_Engine.atomic_io import (
    DEFAULT_TOOL_OUTPUT_ROOT,
    UI_WORKER_POOL,
    atomic_read_json,
    atomic_write_json,
    dispatch_ui_background_task,
    resolve_tool_output_dir,
    resolve_tool_output_root,
    resolve_workspace_root,
    shutdown_ui_worker_pool,
)
from Bud_Genius_Engine.core_context import (
    ANTIGRAVITY_SDK_AVAILABLE,
    BUD_DEFAULT_MODEL,
    DRIVE_SHARDS,
    GEMINI_PRO_MODEL,
    GEMINI_PRO_SKILLS_REGISTRY,
    LANGGRAPH_AVAILABLE,
    TASK_HANDOVER,
    YOUTUBE_AVAILABLE,
    TaskHandoverManager,
    _create_genai_client,
    _get_latest_artifact_state_path,
    _get_persistent_memory_path,
    _load_persisted_learned_skills,
    _load_project_and_memory_context,
    _select_gemini_thinking_config,
    resolve_gemini_api_key,
)
from Bud_Genius_Engine.hard_rail_kernel import (
    DIAGNOSTIC_FLOOR_SCORE,
    MAX_ROLLBACK_ATTEMPTS,
    PROTECTED_KERNEL_FILES,
    RED_LINE_TERMINATION_SCORE,
    RESILIENT_GOVERNANCE,
    RESILIENT_INTELLIGENCE_HARD_RAIL_DOCTRINE,
    TIER_2_SAFE_HALT_SCORE,
    ResilientGovernanceEngine,
    assert_target_not_protected,
    compute_file_sha256,
    require_hard_rail_clearance,
    verify_kernel_integrity,
)
from Bud_Genius_Engine.host_vitals import (
    _LASTINPUTINFO,
    _get_budgenius_appdata_dir,
    check_live_internet_connectivity,
    get_local_machine_idle_seconds,
)
from Bud_Genius_Engine.mcp_bridge import MCP_BRIDGE, MCP_SDK_AVAILABLE, HardRailMCPBridge
from Bud_Genius_Engine.adk_orchestrator import (
    ADK_AVAILABLE,
    GEAR_SEQUENTIAL_AGENT,
    SQLITE_SESSION_SERVICE,
    GearHardRailCallbacks,
    GearParallelAgent,
    GearSequentialAgent,
    GearSpecialistSpec,
    SQLiteWALSessionService,
)
from Bud_Genius_Engine.model_router import (
    DEFAULT_FAST_MODEL,
    GEMINI_4_FLAGSHIP_MODEL,
    GEMINI_4_ITERATIONS,
    GEMINI_4_PRODUCTION_MODEL,
    GENAI_AVAILABLE,
    VERIFIED_AUDIO_STT_MODELS,
    VERIFIED_CHAT_FALLBACK_SEQUENCE,
    VERIFIED_GROUNDED_SEARCH_MODELS,
    VERIFIED_MULTIMODAL_MODELS,
    _MODEL_QUOTA_COOLDOWN,
    classify_and_cooldown_error,
    get_cached_genai_client,
    get_model_cooldown_file as _get_model_cooldown_file,
    get_ordered_candidate_models,
    get_recommended_timeout_ms,
    is_model_unhealthy as _is_model_unhealthy,
    mark_model_unhealthy as _mark_model_unhealthy,
    normalize_model_name,
    select_adaptive_thinking_config,
)
from Bud_Genius_Engine.shard_storage import (
    MAX_RESTORE_POINTS,
    GoogleDriveMemoryShardManager,
    prune_restore_points,
)
from Bud_Genius_Engine.sqlite_state_store import (
    DRIVE_SNAPSHOT_SCHEDULER,
    SQLITE_STATE_STORE,
    DriveSnapshotScheduler,
    SQLiteStateStore,
    connect_sqlite_wal,
    resolve_local_sqlite_db_path,
    run_with_sqlite_retry,
)
from Bud_Genius_Engine.storage_partition_guard import (
    HARD_PARTITION_CEILING_BYTES,
    LOGICAL_SHARD_QUOTA_BYTES,
    STORAGE_PARTITION_GUARD,
    WARNING_THRESHOLD_BYTES,
    StoragePartitionGuard,
    StoragePartitionQuotaError,
    resolve_gdrive_partition_dir,
)

__all__ = [name for name in list(globals().keys()) if not name.startswith("__")]
