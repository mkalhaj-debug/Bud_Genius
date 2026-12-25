# Specification: Bud_Genius 2.0 — GEAR 10/10 Principal Architecture Hardening

- **Spec ID**: `gear_10_of_10_hardening_spec`
- **Status**: `APPROVED`
- **Date**: `2026-12-13`
- **Pipeline**: `Spec-Driven Build Gate (Batch Audit -> Approved Spec -> Atomic Tickets T-01..T-05 -> Fresh Build -> Review)`

---

## 1. Goal & Scope
Close the five Principal Architecture Review audit gaps across security perimeters, Rule 4 visual/portal honesty, `intent_fastpath.py` proxy deduplication + non-destructive IDE rule synchronization, persistent SQLite A2A task state + stdio MCP server support, and zero-`ResourceWarning` test hygiene.

## 2. Explicit Non-Goals & Strict Invariants
1. **`DEF-02` Protected Kernel Immutability**: ZERO edits to `Bud_Genius_Engine/hard_rail_kernel.py` (`sha256=ee2b3af6c033f60a230129a09176e914ef9398cb94003b8c15bd4872338a94aa`) or `bud_genius_daemon.py` (`sha256=4b7cdd3865d9e3e8be1e7d2cbc2f2bf9679e6dad3d44dd426db183f6688554b8`). `verify_kernel_integrity()` must remain `{"verified": True}` with identical SHA-256 digests.
2. **`DEF-01` Light-Brain & Registry Preservation**:
   - `Bud_Genius_Engine/Bud_Genius_Engine.py` must remain `<= 700` lines.
   - Root `Bud_Genius_Engine.py` must remain `<= 130` lines with 100% singleton object-ID parity.
   - All `102` `MCP_BRIDGE` registered tools and `102` `GEMINI_PRO_SKILLS_REGISTRY` skills must remain intact.
3. **Pure-Gemini & Fail-Closed Security**:
   - Zero non-Google LLM SDKs (no OpenAI/Anthropic/Kimi packages).
   - Zero silent fail-open `except Exception: pass` on security, persistence, or verification paths.
   - 100% pass rate and `0` `ResourceWarning`s across verification suites.

---

## 3. Atomic Tickets (`T-01` through `T-05`)

### Ticket `T-01` — Zero-Trust Symlink (`realpath`), Shell Perimeter Write-Lock & YouTube/HTTP `DEF-03` Framing
- **Target Files**:
  - `Bud_Genius_Engine/runtime_security_shields.py`
  - `tools/os_filesystem.py`
  - `Bud_Genius_Engine/video_capabilities.py`
  - `Bud_Genius_Engine/Bud_Genius_Engine.py`
- **Input / Output Contract**:
  1. `assert_path_not_secret_or_restricted(target_path, mode)` evaluates **both** `os.path.abspath` and `os.path.realpath` (canonicalized normcase/basename/path segments) so symlinks and Windows directory junctions pointing to `.env`, `*.token`, `*.key`, `*.pem`, credentials, or protected modules raise `PermissionError` on both `"read"` and `"write"`.
  2. `PROTECTED_SECURITY_MODULE_FILES` is expanded to also write-lock `bud_genius_engine.py`, `intent_fastpath.py`, `sqlite_state_store.py`, `storage_partition_guard.py`, `instinct_whatsapp_hardrail.py`, `spec_driven_gate.md`, and `budgenius_ide_rules.md` when `mode == "write"`.
  3. `tools/os_filesystem.py` (`execute_local_command`) blocks shell write/redirection/delete/copy/move/set-content/out-file/tee operations targeting any filename in `PROTECTED_SECURITY_MODULE_FILES`, matching the existing `PROTECTED_KERNEL_FILES` shell guard.
  4. `Bud_Genius_Engine/video_capabilities.py` (`_probe_http_json`) routes all non-loopback external URLs (`http`/`https` outside `127.0.0.1`, `localhost`, `::1`) through `safe_urlopen` (`SEC-03`).
  5. `Bud_Genius_Engine/Bud_Genius_Engine.py` wraps `_sync_fetch_youtube_transcript` transcript text in `frame_untrusted_payload(..., source="youtube_transcript")` (`DEF-03`), and replaces root `logging.getLogger().setLevel(logging.CRITICAL)` with targeted `WARNING`/`ERROR` quieting on noisy third-party loggers (`httpx`, `httpcore`, `google_genai`) plus `_ENGINE_LOGGER = get_budgenius_logger("engine")` while staying `<= 700` lines.
- **Isolated Verification**: `run_batch_audit.py` on the 4 files + symlink `.env` read/write block + shell write-lock block on `PROTECTED_SECURITY_MODULE_FILES`.

### Ticket `T-02` — Honest Rule 4 Grounding for Vision & Workspace Portal Tools
- **Target Files**:
  - `tools/creative_media_suite.py`
  - `tools/workspace_comms.py`
- **Input / Output Contract**:
  1. `perceive_visual_environment` in `tools/creative_media_suite.py`: when `GENAI_AVAILABLE`, `resolve_gemini_api_key()`, and real captured `img_bytes` (non-mock PNG/JPEG bytes) are available, sends `types.Part.from_bytes(data=img_bytes, mime_type="image/png")` + `directive` to `get_ordered_candidate_models` with `DEF-03` framing on returned model observations; when offline, missing API key, or using synthetic fallback bytes, explicitly tags output with `[RULE 4 OFFLINE VISUAL DIAGNOSTIC — 80.0% SAFE BOUNDARY]` and reports verified capture metadata without fabricating visual scene claims.
  2. `read_and_audit_gmail_tasks`, `book_and_search_flights`, and `search_commercial_offices` in `tools/workspace_comms.py`: preserve browser portal launches, shard logging, and header phrases for backward compatibility, label any non-API reference estimates as `[OFFLINE REFERENCE BENCHMARK — VERIFY LIVE IN OPENED PORTAL]`, and eliminate fabricated unread-thread counts when live Gmail OAuth/API is not connected.
- **Isolated Verification**: `run_batch_audit.py` on the 2 files + offline fallback output check + `dispatch_test.py` Test 06.

### Ticket `T-03` — `intent_fastpath.py` Dynamic Proxy Deduplication & Non-Destructive IDE Rules Sync
- **Target Files**:
  - `Bud_Genius_Engine/intent_fastpath.py`
  - `tools/mesh_cluster.py`
- **Input / Output Contract**:
  1. Replace the 75 repetitive 3-line wrapper functions in `Bud_Genius_Engine/intent_fastpath.py` with a table-driven lazy dispatcher backed by `MCP_BRIDGE.get_tool_callable` / `MCP_BRIDGE.resolve_lazy_callable`, exposing module-level `__getattr__` (and local dispatch helper) so internal calls inside `intent_fastpath.py` and external `from Bud_Genius_Engine.intent_fastpath import <tool>` imports remain 100% compatible.
  2. Add `overwrite_existing: bool = False` to `sync_antigravity_ide_workspace` in `tools/mesh_cluster.py` (and update `tools/tools_manifest.json` parameter metadata if needed for signature parity) so existing `.agents/rules/BUDGENIUS_IDE_RULES.md` and `.agents/skills/*/SKILL.md` customizations are preserved unless `overwrite_existing=True` is explicitly passed.
- **Isolated Verification**: `run_batch_audit.py` on `intent_fastpath.py` and `tools/mesh_cluster.py` + custom rule preservation test.

### Ticket `T-04` — Persistent SQLite A2A Task Store & Stdio MCP Server Entrypoint
- **Target Files**:
  - `Bud_Genius_Engine/sqlite_state_store.py`
  - `Bud_Genius_Engine/a2a_protocol.py`
  - `scripts/run_mcp_server.py`
- **Input / Output Contract**:
  1. Add indexed `a2a_tasks` table to `SQLiteStateStore` (`task_id PRIMARY KEY`, `session_id`, `skill_id`, `state`, `task_json`, `created_at`, `updated_at`, `updated_epoch`) with `upsert_a2a_task(task_dict)` and `get_a2a_task(task_id)`. Wire `A2ATaskRouter` (`store: Optional[Any] = ...`) to persist and load tasks via `SQLITE_STATE_STORE` (falling back cleanly to in-memory `self._tasks` when `store=None`) so `tasks/get` and `tasks/cancel` survive router/gateway restarts.
  2. Create `scripts/run_mcp_server.py` implementing a stdlib JSON-RPC 2.0 stdio MCP server (`initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`, `audit/batch_inspect`) delegating to `MCP_BRIDGE.handle_mcp_jsonrpc` with `SEC-05` egress scrubbing and `DEF-03` framing on `tools/call` text content.
- **Isolated Verification**: `run_batch_audit.py` on the 3 files + cross-router SQLite A2A persistence test + subprocess stdio MCP `initialize` -> `tools/list` -> `tools/call` round-trip test.

### Ticket `T-05` — Test Hygiene, Real LangGraph Engine Test & Full Regression Review
- **Target Files**:
  - `test_sqlite_500gb_partition.py`
  - `test_langgraph_agent.py`
  - `test_gear_eval_suite.py`
- **Input / Output Contract**:
  1. Replace unclosed `open(abs_k, "rb").read()` calls in `test_sqlite_500gb_partition.py` with `with open(abs_k, "rb") as fh:` context managers (`0` `ResourceWarning`s) and verify SHA-256 parity in memory without mutating `BUD_GENIUS_UNIFIED_MANIFEST.json` on disk.
  2. Extend `test_langgraph_agent.py` to also import and run the real `Bud_Genius_Engine.BudGenius` LangGraph workflow (`depth=0, max_depth=1`) with offline-mocked `_sync_fetch_live_web` / `_sync_fetch_youtube_transcript` / `_sync_fetch_local_repo`, asserting `50.0%` diagnostic floor initialization, sub-agent provisioning, and `100.0%` mastery convergence.
  3. Add unit/integration tests in `test_gear_eval_suite.py` (`TestGear10Of10PrincipalHardening`) covering `T-01`..`T-04`.
  4. Execute `.agents/workflows/ticket-review.md` across `scripts/run_batch_audit.py`, `test_gear_eval_suite.py`, `test_sqlite_500gb_partition.py`, `test_herdr_bridge.py`, `test_lifeos_cherrypick.py`, `test_langgraph_agent.py`, and `dispatch_test.py` with 100% pass rate and `0` `ResourceWarning`s.
