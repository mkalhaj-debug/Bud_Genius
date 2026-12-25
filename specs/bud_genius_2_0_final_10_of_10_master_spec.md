# Bud_Genius 2.0 • Master 10/10 Closure, EGM Drift Governance, Tier-0 Local Ollama & Release-Hygiene Specification

- **Spec Path**: `specs/bud_genius_2_0_final_10_of_10_master_spec.md`
- **Status**: `APPROVED`
- **Governance Gate**: `.agents/rules/spec_driven_gate.md`, `.agents/workflows/egm-goldfish-review.md`, and `.agents/workflows/ticket-review.md`
- **Measurement Standard**: Metric SI / IEC units (`kg`, `km`, `°C`, `GB` / `GiB`, `MiB`, `ms`, `s`)

---

## 1. Approved Goal, Non-Goals & Hard-Rail Invariants

### Approved Goal
Deliver the unified 10/10 closure across sandbox reflection/sub-interpreter hardening (`SEC-01`/`SEC-02`), native `google.adk` leaf model/instruction binding + Mobile Bridge CSRF Origin validation, neutral domain runtime helpers + unified `BUD_APPDATA_DIR` resolution, thread-local SQLite WAL connection reuse + pre-snapshot WAL checkpointing + Rule-4 simulation disclosures, the EGM stateless 3-stage "Goldfish" review workflow, an automated read-only Spec-vs-Code drift reporter, Tier-0 `$0.00` local Ollama routing for non-tool background turns, and release-hygiene / public-export zero-leak verification.

### Non-Negotiable Hard-Rail Invariants & Exclusions
1. **DEF-02 Protected Kernel Immutability**:
   - ZERO edits to `Bud_Genius_Engine/hard_rail_kernel.py` (`ee2b3af6c033f60a230129a09176e914ef9398cb94003b8c15bd4872338a94aa`) or `bud_genius_daemon.py` (`4b7cdd3865d9e3e8be1e7d2cbc2f2bf9679e6dad3d44dd426db183f6688554b8`).
   - `verify_kernel_integrity()["verified"]` MUST remain `True`.
2. **DEF-01 Ceilings & Pure-Gemini Compliance**:
   - `Bud_Genius_Engine/Bud_Genius_Engine.py <= 700` lines, `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines, root `Bud_Genius_Engine.py <= 130` lines, `100%` singleton parity, all `102` `MCP_BRIDGE` tools, and all `104` `skills_index.json` skills preserved.
   - ZERO third-party non-Google cloud LLM SDKs/APIs (no NVIDIA Build, Groq, OpenRouter, Kimi, GLM, OpenAI, or Anthropic), ZERO multi-VM harnesses, and ZERO gated-platform scrapers.
3. **Storage & Runtime Hygiene**:
   - Live SQLite WAL files (`bud_genius_state.db`, `.db-wal`, `.db-shm`) remain strictly local (`0` live DB/WAL/SHM files on Google Drive).
   - `0` `ResourceWarning`s, `0` third-party `DeprecationWarning`s, and `100%` pass rate across all 7 verification suites.

---

## 2. Atomic Ticket Plan (`U-01` .. `U-09`)

### Ticket `U-01` — Sandbox `globals()`/`vars()` + `ipv4_mapped` + Shell Sub-Interpreter Hardening (`SEC-01` / `SEC-02`)
- **Files**: `specs/bud_genius_2_0_final_10_of_10_master_spec.md`, `Bud_Genius_Engine/runtime_security_shields.py`, `Bud_Genius_Engine/a2a_protocol.py`, `tools/os_filesystem.py`, `comms_daemon.py`
- **Acceptance Criteria**:
  1. Block `"globals"`, `"locals"`, `"vars"`, and `"dir"` in `_FORBIDDEN_SANDBOX_CALLS` and `_NON_ALIASABLE_SANDBOX_BUILTINS`.
  2. Unwrap `getattr(ip_obj, "ipv4_mapped", None)` in `_is_forbidden_ip`, `validate_host_header`, and `is_local_or_lan_a2a_host`.
  3. Execute `del builtins` at the end of the `run_local_python_sandbox` prelude (keeping `_safe_open` via closure) and forcefully terminate timed-out child process trees.
  4. Block sub-interpreter launches (`python`, `pythonw`, `py `, `powershell`, `pwsh`, `cmd `, `cmd.exe`, `start-process`, `wscript`, `cscript`, `mshta`) in `execute_local_command` whenever referencing `PROTECTED_KERNEL_FILES`, `PROTECTED_SECURITY_MODULE_FILES`, `Bud_Genius_Engine`, or `tools`.
  5. Filter secret files via `assert_path_not_secret_or_restricted(..., mode="read")` in `search_local_files`, and enforce `enforce_owner_only_file_permissions(path)` in `comms_daemon.save_comms_credentials`.

### Ticket `U-02` — Native `google.adk` Leaf Binding, CSRF Origin Guard & Cross-Step Taint
- **Files**: `Bud_Genius_Engine/_adk_native_runtime.py`, `Bud_Genius_Engine/adk_orchestrator.py`, `bud_genius_mobile_bridge.py`
- **Acceptance Criteria**:
  1. Pass `model` (defaulting to `DEFAULT_FAST_MODEL`) and hardened `instruction` to upstream `LlmAgent`/`Agent` leaf constructors when supported by `inspect.signature(leaf_cls)`, falling back cleanly for minimal constructors.
  2. Propagate a shared `TurnTaintTracker` across sequential steps in `GearSequentialAgent.run_steps` while keeping `adk_orchestrator.py <= 700` lines.
  3. Validate `Origin` headers on `_MobileBridgeHandler.do_POST` against `127.0.0.1`, `localhost`, or active LAN IP (`validate_host_header`), returning HTTP `403` on cross-origin CSRF attempts.

### Ticket `U-03` — Neutral Domain Runtime Helpers & Unified AppData Path Resolution
- **Files**: `Bud_Genius_Engine/_domain_runtime_helpers.py`, `Bud_Genius_Engine/video_capabilities.py`, `Bud_Genius_Engine/host_vitals.py`, `Bud_Genius_Engine/runtime_security_shields.py`
- **Acceptance Criteria**:
  1. Centralize `_appdata_dir`, `_engine_attr`, `_record_handover`, `_publish_canvas_artifact`, and `_run_gemini_text` in `Bud_Genius_Engine/_domain_runtime_helpers.py` and re-export from `video_capabilities.py`.
  2. Honor `BUD_APPDATA_DIR` uniformly across `resolve_budgenius_appdata_root()`, `_get_budgenius_appdata_dir()`, and `_appdata_dir()`, and add `"_domain_runtime_helpers.py"` to `PROTECTED_SECURITY_MODULE_FILES`.

### Ticket `U-04` — SQLite WAL Connection Reuse, Pre-Snapshot Checkpoint & Rule-4 Tool Honesty
- **Files**: `Bud_Genius_Engine/sqlite_state_store.py`, `Bud_Genius_Engine/_sqlite_ledger_helpers.py`, `tools/cad_3d_engineering.py`, `tools/quant_trading.py`, `tools/workspace_comms.py`, `tools/os_filesystem.py`
- **Acceptance Criteria**:
  1. Add thread-local WAL connection caching in `sqlite_state_store.py` (with `close_thread_connections()` and closed-connection recovery) so `run_with_sqlite_retry` reuses configured connections with `0` `ResourceWarning`s.
  2. Execute `PRAGMA wal_checkpoint(PASSIVE);` immediately prior to `VACUUM INTO` in `export_hot_snapshot_to_gdrive`.
  3. Generate a closed watertight 12-facet manifold box STL when FreeCAD is offline; add explicit Rule-4 simulation/dry-run banners in `query_trading_portfolio_and_risk` and `dispatch_iot_smart_environment` when live credentials/endpoints are unconfigured; and detect empty `<button>`, skipped HTML heading levels, and `subprocess.*(..., shell=True)` in `audit_code_and_a11y`.

### Ticket `U-05` — EGM Stateless "Goldfish" Pre-Build Review Workflow
- **Files**: `.agents/workflows/egm-goldfish-review.md`, `.agents/rules/spec_driven_gate.md`
- **Acceptance Criteria**:
  1. Author the 3-stage stateless Goldfish review workflow (Stage 1 Comprehension Check, Stage 2 Antagonistic Critique, Stage 3 Implementation Readiness Go/No-Go).
  2. Reference `.agents/workflows/egm-goldfish-review.md` in `.agents/rules/spec_driven_gate.md` while preserving existing frontmatter and rule invariants.

### Ticket `U-06` — Automated Read-Only Spec-vs-Code Drift Reporter
- **Files**: `scripts/run_drift_report.py`, `Bud_Genius_Engine/runtime_security_shields.py`
- **Acceptance Criteria**:
  1. Implement `scripts/run_drift_report.py` checking `DEF-01` line ceilings, `DEF-02` kernel SHA-256 hashes, `MCP_BRIDGE` vs `tools_manifest.json` parity, `skills_index.json` vs `skills/**/*.md` parity, and deprecated model identifiers in active rules/docs, applying `SEC-05` scrubbing and `DEF-03` framing, supporting `--stdout` and `--output`, and never mutating source files.
  2. Lock `"run_drift_report.py"` in `PROTECTED_SECURITY_MODULE_FILES`.

### Ticket `U-07` — Tier-0 Free Local Ollama Background Routing
- **Files**: `Bud_Genius_Engine/gemini_cost_router.py`, `Bud_Genius_Engine/Bud_Genius_Engine.py`
- **Acceptance Criteria**:
  1. Add `TIER_0_LOCAL_FREE = "tier_0_local_free"`, `should_route_tier0_local_ollama(...)`, and `is_local_ollama_available(timeout=0.25)` (`127.0.0.1:11434`, proxy-bypassed) in `gemini_cost_router.py`.
  2. Route qualifying non-critical background turns (`is_background=True`, `has_tools=False`, `requires_grounding=False`, `explicit_model_selected=False`) through `GearHardRailCallbacks.run_local_ollama_fallback` first (`DEF-03` + `SEC-05`, `$0.00` cloud spend) with automatic Tier-1 `gemini-3.5-flash-lite` fallthrough when offline, keeping `Bud_Genius_Engine.py <= 700` lines and leaving interactive/tool/grounded turns on cloud Gemini.

### Ticket `U-08` — Release Hygiene, `.env.example` Sync & Public Export Leak Scan
- **Files**: `.agents/rules/BUDGENIUS_IDE_RULES.md`, `.env.example`, `scripts/export_public_repo.py`
- **Acceptance Criteria**:
  1. Update `.agents/rules/BUDGENIUS_IDE_RULES.md` to reference active pinned Gemini 4 models (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`).
  2. Document `BUD_ADK_MODE`, `BUD_APPDATA_DIR`, `BUD_TOOL_OUTPUT_DIR`, `BUD_GDRIVE_PARTITION_DIR`, `BUD_SQLITE_DB_PATH`, and `BUD_TIER0_LOCAL_BACKGROUND=1` in `.env.example`.
  3. Confirm `python -B scripts/export_public_repo.py --dry-run` reports `0` secret or private path leaks.

### Ticket `U-09` — Unit Tests, Manifest Parity, Doctor CLI & Full 7-Suite Regression Gate
- **Files**: `test_bud_genius_100_final_polish.py`
- **Acceptance Criteria**:
  1. Add comprehensive unit tests covering `U-01`..`U-08` and `tools_manifest.json` parameter parity.
  2. Pass `python -B main.py --doctor`, `python -B scripts/run_drift_report.py --stdout`, `py_compile` across all active `.py` modules, and all 7 verification suites with `0` `ResourceWarning`s and `0` `DeprecationWarning`s.
