# Bud_Genius 2.0 — Complete Final 100/100 Hardening, Consecutive Module Splitting & Native `google.adk` Mode Switch Specification

- **Status:** `APPROVED`
- **Date:** `2026-12-20`
- **Units Standard:** SI / Metric (`kg`, `km`, `°C`, `GB` / `GiB`, `MiB`, `ms`, `s`)

---

## 1. Strict Non-Negotiable Invariants
1. **`DEF-02` Protected Kernel Immutability:** ZERO edits to `Bud_Genius_Engine/hard_rail_kernel.py` (`sha256=ee2b3af6c033f60a230129a09176e914ef9398cb94003b8c15bd4872338a94aa`) or `bud_genius_daemon.py` (`sha256=4b7cdd3865d9e3e8be1e7d2cbc2f2bf9679e6dad3d44dd426db183f6688554b8`).
2. **`DEF-01` Light-Brain & Registry Parity:** `Bud_Genius_Engine/Bud_Genius_Engine.py <= 700` lines, `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines, root `Bud_Genius_Engine.py <= 130` lines, `100%` singleton parity, `102` `MCP_BRIDGE` tools, and `103` active `GEMINI_PRO_SKILLS_REGISTRY` skills.
3. **SQLite WAL & Google Drive Isolation:** Live SQLite WAL files (`bud_genius_state.db`, `.db-wal`, `.db-shm`) stay strictly local (`0` `.db-wal`/`.db-shm` files on Google Drive).
4. **Pure-Gemini & Zero-Warning Quality:** Zero non-Google LLM SDKs, zero silent `except Exception: pass` on security/persistence/routing/network/sync paths, `use_json_schema=True` on callable schema generation, `0` `ResourceWarning`s, `0` third-party `DeprecationWarning`s, and `100%` pass rate across all seven verification suites.

---

## 2. Step-by-Step Contracts

### Step 2 — Native `google.adk` Default + Antigravity-Style `"adk"` / `"adk-runner"` Switch
- **Files:** `Bud_Genius_Engine/_adk_native_runtime.py` (new), `Bud_Genius_Engine/adk_orchestrator.py`, `Bud_Genius_Engine/lifeos_cherrypick.py`, `bud_genius_ui_dialogs.py`
- **Contract:**
  - `VALID_ADK_MODES = ("adk", "adk-runner")`; default requested mode is `"adk"` (native upstream `google.adk`).
  - `resolve_adk_mode(explicit_mode=None, runtime_context=None, settings_path=None) -> str`: resolves requested mode in precedence order: `explicit_mode` -> `runtime_context["adk_mode"]` -> `os.environ["BUD_ADK_MODE"]` -> `settings.json["adk_mode"]` -> `"adk"`, normalizing aliases (`"native"`, `"google.adk"` -> `"adk"`; `"runner"`, `"local"`, `"custom"`, `"user"` -> `"adk-runner"`).
  - `get_active_adk_runtime_info(...) -> Dict[str, Any]`: probes upstream `google.adk` (`Agent` / `LlmAgent`, `SequentialAgent`, `ParallelAgent`, `Runner`); when `requested_mode == "adk"` and `google.adk` is installed, returns `effective_mode="adk"`, `native_adk_active=True`, `fallback_engaged=False`; when `google.adk` is unavailable, safely falls back to `effective_mode="adk-runner"`, `fallback_engaged=True` without failing open. When `requested_mode == "adk-runner"`, explicitly pins `effective_mode="adk-runner"`.
  - Wire native `google.adk` adapter hooks into `GearSequentialAgent` and `GearParallelAgent` (keeping `DEF-03` `<UNTRUSTED_DATA_PAYLOAD>` framing, `SEC-05` `scrub_sensitive_egress`, `SEC-07` `TurnTaintTracker`, and local `SQLiteWALSessionService` active across BOTH `"adk"` and `"adk-runner"` modes!), and expose the `"adk"` / `"adk-runner"` switch in `SettingsDialog` (`bud_genius_ui_dialogs.py`) and `run_bud_genius_doctor()`.

### Step 3 — Consecutive Module Splitting (Verified with `py_compile` After Every Split)
1. **Consecutive Split 1 (`bud_genius_ui.py` -> `_ui_layout_and_services.py`):** Extract responsive breakpoint metrics (`< 1,040 px` compact, `1,040–1,360 px` split, `> 1,360 px` wide), shared context-menu / persistence / lazy-proxy / daemon-probe helpers, and `BackgroundProcessOrchestrator` into `_ui_layout_and_services.py`, re-exported seamlessly from `bud_genius_ui.py` (`py_compile` verified immediately).
2. **Consecutive Split 2 (`bud_genius_ui_dialogs.py` -> `_ui_studio_dialogs.py`):** Extract creative, IDE, Peer-Mind, and Android Pocket Node studio dialogs into `_ui_studio_dialogs.py`, re-exported seamlessly from `bud_genius_ui_dialogs.py` (`py_compile` verified immediately).
3. **Consecutive Split 3 (`sqlite_state_store.py` -> `_sqlite_mobile_and_ledgers.py` & `unified_ecosystem_sync.py` -> `_mobile_drive_sync_engine.py`):** Extract ledger/mobile reconciliation helpers and standalone Google Drive mobile continuity engine into companion modules while preserving all `13` SQLite tables, `15` indexes, `max_retained=2000`, `500.00 GiB` Drive guard, and startup catch-up (`py_compile` verified immediately).
4. **Consecutive Split 4 (`evidence_verifier.py`, `oss_provisioner.py`, `lifeos_cherrypick.py`, `intent_fastpath.py`, `instinct_whatsapp_hardrail.py`, `google_creative_suite.py`, `video_capabilities.py`):** Extract cohesive companion helper modules (`_evidence_invoice_parser.py`, `_oss_discovery_backends.py`, `_lifeos_doctor_scanner.py`, `_fastpath_builtin_tools.py`, `_instinct_companion_html.py`, `_video_local_hardware_helpers.py`) while preserving 100% of public exports and Hard-Rail / `DEF-03` / `--require-hashes` / `Rule 4` invariants (`py_compile` verified immediately).
5. **Consecutive Split 5 (`tools/creative_media_suite.py`, `tools/lifeos_cognition.py`, `tools/mesh_cluster.py`):** Extract cohesive companion modules (`tools/_inkscape_svg_helpers.py`, `tools/_dormant_peermind_curriculum.py`, `tools/_antigravity_ide_helpers.py`), preserve all `102` `MCP_BRIDGE` tools, and register all new companion modules in `PROTECTED_SECURITY_MODULE_FILES` (`py_compile` verified immediately).

### Step 4 — Portability, `5 MiB x 3` Log Rotation, `main.py --doctor` & `scripts/export_public_repo.py`
- Update `get_budgenius_logger()` (`runtime_security_shields.py` & `bud_genius_ui.py` fallback) to `LOG_ROTATION_MAX_BYTES = 5 * 1024 * 1024` (`5 MiB`) x `LOG_ROTATION_BACKUP_COUNT = 3`.
- Add `--doctor` (and `--json` optional modifier) to `main.py` running `run_bud_genius_doctor()` + `verify_kernel_integrity()` + `get_active_adk_runtime_info()` non-destructively from the CLI.
- Create `scripts/export_public_repo.py` (`PROTECTED_SECURITY_MODULE_FILES` write-locked) staging a clean, secret-scanned, `.db`/`.token`/`.env`-free public repository bundle with `--dry-run` default and automatic `SEC-05` leak verification.

### Step 5 — Full Verification & Reporting
- Add comprehensive regression tests for native `"adk"` vs `"adk-runner"` mode resolution/fallback (including simulated upstream `google.adk` module presence), consecutive split module imports & `SEC-02` write-locks, `5 MiB x 3` log rotation, `main.py --doctor`, and `scripts/export_public_repo.py` dry-run leak check.
- Execute `py_compile` across all active `.py` files and run all seven verification suites with `0` `ResourceWarning`s, `0` `DeprecationWarning`s, and `100%` pass rate.
