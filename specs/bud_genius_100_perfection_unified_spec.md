# Specification: Bud_Genius 2.0 — Single-Shot 100/100 Production Hardening, Responsive UI & Independent Mobile Bridge Sync

- **Spec ID**: `bud_genius_100_perfection_unified_spec`
- **Status**: `APPROVED`
- **Date**: `2026-12-19`
- **Units Standard**: Metric SI / IEC (`kg`, `km`, `°C`, `GB` / `GiB`, `ms`, `s`)
- **Pipeline**: `Reconnaissance Batch Audit -> Unified Spec (A-01..E-15) -> Sequential Group Execution -> Ticket Review`

---

## 1. Non-Negotiable Invariants & Exclusions
1. **`DEF-02` Protected Kernel Immutability**:
   - ZERO edits to `Bud_Genius_Engine/hard_rail_kernel.py` (`sha256=ee2b3af6c033f60a230129a09176e914ef9398cb94003b8c15bd4872338a94aa`) or `bud_genius_daemon.py` (`sha256=4b7cdd3865d9e3e8be1e7d2cbc2f2bf9679e6dad3d44dd426db183f6688554b8`).
2. **`DEF-01` Light-Brain & Registry Parity**:
   - `Bud_Genius_Engine/Bud_Genius_Engine.py` `<= 700` lines; root `Bud_Genius_Engine.py` `<= 130` lines; 100% singleton object-ID parity across root shim, package `__init__.py`, and Light Brain.
   - Preserve all `102` registered tools in `MCP_BRIDGE` and all `103` skills in `GEMINI_PRO_SKILLS_REGISTRY`.
3. **SQLite WAL & Google Drive Isolation**:
   - Live SQLite WAL files (`bud_genius_state.db`, `.db-wal`, `.db-shm`) remain strictly local on the host machine; Google Drive receives only atomic JSON state/mobile sync envelopes (`mobile_sync_queue/*.json`, `mobile_status_state.json`) and verified self-contained `VACUUM INTO` snapshots (`snapshots/*.db`).
4. **Pure-Gemini & Fail-Closed Quality**:
   - Zero third-party non-Google LLM SDKs, zero silent `except Exception: pass` on security/persistence/routing/network/sync paths, `use_json_schema=True` on callable schema generation, `0` `ResourceWarning`s, and 100% pass rate across all 5 verification suites.

---

## 2. Detailed Contracts (`A-01` through `E-15`)

### Group 1 — Security, A2A & Light-Brain Hardening (`A-01`..`A-05`, `B-06`)
- **`A-01` (`Bud_Genius_Engine/adk_orchestrator.py` — Callback Injection & Exfiltration Escalation)**:
  - In `GearHardRailCallbacks.before_model_callback`, in addition to `RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails`, run `inspect_and_frame_untrusted_input(..., block_on_hijack=True)` plus explicit high-confidence credential-exfiltration detection (e.g., exfiltrating `.env`, `GEMINI_API_KEY`, `daemon_control.token`, `credentials.json`, or webhook/curl exfil commands), returning an explicit `DEF03_CALLBACK_SECURITY_ESCALATION` halt verdict (`allowed=False`, `weight_pct=80.0`) and logging to `RESILIENT_GOVERNANCE.asrs_near_miss_registry` & `_ADK_LOGGER.warning(...)`.
  - In `GearHardRailCallbacks.after_tool_callback`, inspect external/reader tool outputs for high-confidence prompt-injection or credential-exfiltration directives; when detected, mark `taint_tracker` high-risk, prepend an explicit `[SECURITY ALERT — DEF-03 HIGH-CONFIDENCE INJECTION/EXFILTRATION QUARANTINED]` warning banner, redact/neutralize active hijack directives inside the `<UNTRUSTED_DATA_PAYLOAD>` frame, and record a structured security event in `SQLITE_SESSION_SERVICE` / `RESILIENT_GOVERNANCE`.
- **`A-02` (`Bud_Genius_Engine/Bud_Genius_Engine.py` & `adk_orchestrator.py` — Marker-Safe Tool Truncation)**:
  - Add `truncate_tool_result_preserving_markers(text: str, max_chars: int = 12000) -> str` and wire it into `Bud_Genius_Engine.py`'s ReAct tool-response builder so results `> 12000` chars preserve `[HUMAN_REVIEW_REQUIRED]`, `[RULE4_UNGROUNDED_CLAIM_WARNING]`, `[RULE4_UNGROUNDED]`, `[SECURITY ALERT`, opening `<UNTRUSTED_DATA_PAYLOAD ...>` headers, and closing `</UNTRUSTED_DATA_PAYLOAD>` boundary tags intact without slicing security delimiters or Rule-4 audit flags.
- **`A-03` (`Bud_Genius_Engine/a2a_protocol.py` — Strict `ipaddress` LAN/Loopback Validation)**:
  - Replace `host.startswith(("192.168.", "10.", "172."))` in `_open_a2a_url` (which erroneously matched public `172.1.x.x`–`172.15.x.x` / `172.32.x.x` hosts or domains like `10.evil.com`) with `is_local_or_lan_a2a_host(host)` backed by `ipaddress.ip_address(host)` (`ip.is_loopback or ip.is_private or ip.is_link_local`, plus exact `"localhost"`).
- **`A-04` (`Bud_Genius_Engine/a2a_protocol.py`, `Bud_Genius_Engine/Bud_Genius_Engine.py` — Structured Diagnostic Logging)**:
  - Replace silent `except Exception: return None` in `fetch_agent_card` / `send_a2a_task` with `_A2A_LOGGER.debug(...)` and replace silent `except Exception: pass` in `_sync_fetch_live_web` and workflow fallback paths in `Bud_Genius_Engine.py` with `_ENGINE_LOGGER.debug(...)` / `_ENGINE_LOGGER.warning(...)`.
- **`A-05` (`test_herdr_bridge.py`, `test_lifeos_cherrypick.py`, `Bud_Genius_Engine.py` — `use_json_schema=True` & Zero Warnings)**:
  - Pass `use_json_schema=True` to `types.FunctionDeclaration.from_callable(...)` where supported across engine and test suites.
- **`B-06` (`Bud_Genius_Engine/Bud_Genius_Engine.py` — Content-Aware `_CACHED_SAFE_TOOLS_KEY`)**:
  - Compute `_CACHED_SAFE_TOOLS_KEY` from `(len(LOCAL_AND_WEB_TOOLS), tuple((getattr(t, "__name__", str(t)), (getattr(t, "__doc__", "") or "")[:80]) for t in LOCAL_AND_WEB_TOOLS))` so hot-swapping or replacing a tool invalidates cached tool declarations immediately even when tool count stays constant.

### Group 2 — Gemini Cost/Model Governance, Storage Retention, Path Decoupling & Modularization (`B-07`..`B-09`, `C-10`)
- **`B-07` (`Bud_Genius_Engine/gemini_cost_router.py`, `model_router.py`)**:
  - Maintain zero `gemini-4-argon` in active/UI pools (remapping legacy `argon` strings to `gemini-4-hydrogen`), enforce `ThinkingLevel.LOW` floor on Gemini 4 (never `MINIMAL`), document and track implicit prefix caching (`IMPLICIT_CACHE_MIN_TOKENS = 4096`) with static constitutional rules at token zero, preserve `thought` / `thought_signature` across turns (including inside `Bud_Genius_Engine.py` tool loops), and enforce `402` / `429` PerDay vs RPM / `503` / `504` retry branching + SQLite `gemini_spend_ledger` circuit breaker.
- **`B-08` (`Bud_Genius_Engine/sqlite_state_store.py`, `Bud_Genius_Engine/storage_partition_guard.py`)**:
  - Enforce automatic bounded rolling retention (`max_retained=2000`, honoring smaller explicit `max_retained >= 1` for deterministic testing and live caps) on both `storage_partition_telemetry` and `drive_snapshots` during normal live writes.
  - Handle unmounted or offline 500 GB (`536,870,912,000` bytes / `500.00 GiB`) Google Drive partition states gracefully in `StoragePartitionGuard` (`handle_unmounted_partition_fallback` / Tier-2 Rule-4 safe fallback returning structured metric status without raising unhandled errors or losing local SQLite WAL writes) and replace silent `except Exception: pass` in `_emit_telemetry` with structured logger diagnostics.
- **`B-09` (`Bud_Genius_Engine/atomic_io.py`, `Bud_Genius_Engine/core_context.py`, `Bud_Genius_Engine/storage_partition_guard.py`, `Bud_Genius_Engine/sqlite_state_store.py`)**:
  - Allow resolving tool output, Google Drive partition, and SQLite DB paths cleanly from environment variables (`BUD_TOOL_OUTPUT_DIR`, `BUD_GDRIVE_PARTITION_DIR`, `BUD_SQLITE_DB_PATH`), `settings.json` (`tool_output_root`, `gdrive_partition_dir`, `sqlite_db_path`), or neutral cross-platform defaults (`~/BudGenius_Outputs` when `./workspace_data/Desktop_Outputs` parent drive does not exist) without breaking existing configured paths on `MK-PC`, while strictly enforcing `assert_not_live_sqlite_in_gdrive` on any custom `sqlite_db_path`.
- **`C-10` (Modularization of Heavy Non-Kernel Modules)**:
  - Extract cohesive companion sub-modules while preserving 100% of existing public symbols, signatures, and SQLite tables:
    1. `Bud_Genius_Engine/_sqlite_migration_helpers.py` <- legacy JSON-to-SQLite migration & merge helpers extracted from `sqlite_state_store.py`.
    2. `Bud_Genius_Engine/_lifeos_frameworks.py` <- 6 cognitive framework synthesis engines extracted from `lifeos_cherrypick.py`.
    3. `Bud_Genius_Engine/_fastpath_trigger_tables.py` <- declarative slash/phrase routing tables & lazy proxy registry extracted from `intent_fastpath.py`.
    4. `Bud_Genius_Engine/_creative_vibe_assimilator.py` <- Vibe Coding & dynamic tool assimilation helpers extracted from `google_creative_suite.py`.
  - Add all new companion sub-modules to `PROTECTED_SECURITY_MODULE_FILES` write-locks.

### Group 3 — Responsive HTML-Like Desktop UI (`D-12`, `D-13`)
- **`D-12` & `D-13` (`bud_genius_ui.py`, `bud_genius_ui_dialogs.py`)**:
  - Upgrade root window layout to responsive `grid_columnconfigure` / `grid_rowconfigure` weights + debounced `<Configure>` width breakpoints (`compute_responsive_layout_metrics(width_px)`):
    - **Compact (`< 1040 px`)**: auto-collapse sidebar drawer if narrow, compact horizontal chat/composer padding (`16 px`), responsive bubble wraplength (`max(320, canvas_w - 96)`).
    - **Split-Screen (`1040..1360 px`)**: balanced `232 px` sidebar, `28 px` chat padding, adaptive card grid.
    - **Wide Desktop (`> 1360 px`)**: `260 px` sidebar, generous `52 px` centered reading column margins, crisp HTML-like status/project pill bar (`mobile_sync_pill` + `project_status_card`) with WCAG AA contrast (`#E3E3E3` / `#8AB4F8` / `#81C995` on `#131314` / `#1E1F20`).
  - Keep all Drive/mobile sync & tool operations non-blocking on `UI_WORKER_POOL` marshaled back via `self.after(0, ...)`.

### Group 4 — Independent Mobile Bridge via Google Drive + Gemini API & Local PC Catch-Up (`E-14`, `E-15`)
- **`E-14` (`bud_genius_mobile_bridge.py`, `Bud_Genius_Engine/bud_genius_mobile_bridge.py`, `Bud_Genius_Engine/unified_ecosystem_sync.py`)**:
  - Align `Bud_Genius_Engine/bud_genius_mobile_bridge.py` and root `bud_genius_mobile_bridge.py` with full symbol parity (`__all__` exporting both HTTP gateway and standalone Drive/Gemini mobile sync APIs).
  - Implement `StandaloneDriveMobileClient` / `stage_standalone_mobile_drive_update(...)`, `read_standalone_mobile_drive_state(...)`, and `execute_standalone_mobile_gemini_turn(...)`:
    - Operates directly against a Google Drive sync folder (`<Partition>/mobile_sync_queue/` and `<Partition>/mobile_state/project_status_card.json`) + Google Gemini API (`GEMINI_API_KEY`) **even when the local PC is completely offline or powered off**.
    - Every mobile update envelope carries an idempotent `op_id` (`mob_op_<uuid>`), monotonic `version` / `updated_epoch`, `device_id`, `project_slug`, `status_summary`, and `DEF-03` `<UNTRUSTED_DATA_PAYLOAD>` framed text (`inspect_and_frame_untrusted_input`), written atomically (`atomic_write_json`) with zero live SQLite WAL/SHM files ever touching Google Drive.
- **`E-15` (`Bud_Genius_Engine/sqlite_state_store.py`, `Bud_Genius_Engine/unified_ecosystem_sync.py`, `bud_genius_ui.py`)**:
  - Implement `reconcile_pending_mobile_drive_updates(partition_dir=None, store=None)` in `unified_ecosystem_sync.py` + `SQLiteStateStore` tracking (`runtime_state` namespace `'mobile_drive_sync'`, processed `op_id` ledger, and conflict-safe timestamp/version comparison so older mobile envelopes never overwrite newer local state; displaced or conflicting records are preserved in `conflict_history` rather than lost).
  - Automatically invoke `reconcile_pending_mobile_drive_updates()` asynchronously on local PC / Engine / Desktop UI startup (`_init_background_services` -> `ui_queue.put(("mobile_drive_synced", sync_report))`), logging every reconciled `op_id` into local SQLite WAL (`bud_genius_state.db`) and refreshing the Desktop UI project/mobile status pill and sidebar automatically!

---

## 3. Verification Gate (`C-11`, `A-05`)
1. Add `TestBudGeniusUnified100Perfection` to `test_gear_eval_suite.py` testing `A-01`..`E-15` end-to-end.
2. Run `scripts/run_batch_audit.py` + `py_compile` across all active `.py` files.
3. Run `test_gear_eval_suite.py`, `test_sqlite_500gb_partition.py`, `test_herdr_bridge.py`, `test_lifeos_cherrypick.py`, and `test_langgraph_agent.py` with `-B -W default`, confirming 100% pass rate and `0` `ResourceWarning`s.
