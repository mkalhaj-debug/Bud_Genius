# Bud_Genius 2.0 — Final 98.5 -> 100.0 Perfection Sweep Specification (`F-01`..`F-04`)

- **Status:** `APPROVED`
- **Date:** `2026-12-20`
- **Metric Standard:** SI / Metric (`kg`, `km`, `°C`, `GB` / `GiB`, `MiB`, `ms`, `s`)

---

## 1. Goal & Scope
Close the final three polish items identified in the `98.5 -> 100.0` grading sweep (`F-01` through `F-03`) and verify `100%` pass rates with `0` `ResourceWarning`s and `0` third-party `langsmith` `DeprecationWarning`s across all seven verification suites (`F-04`).

### Explicit Non-Goals / Exclusions
- **Zero Protected Kernel Edits (`DEF-02`):** Do NOT modify `Bud_Genius_Engine/hard_rail_kernel.py` (`sha256=ee2b3af6c033f60a230129a09176e914ef9398cb94003b8c15bd4872338a94aa`) or `bud_genius_daemon.py` (`sha256=4b7cdd3865d9e3e8be1e7d2cbc2f2bf9679e6dad3d44dd426db183f6688554b8`).
- **Zero Registry / Tool Bypass (`DEF-01`):** Preserve all `102` `MCP_BRIDGE` tools and `103` `GEMINI_PRO_SKILLS_REGISTRY` skills, Pure-Gemini reasoning, and strictly local SQLite WAL isolation (`0` `.db-wal` / `.db-shm` files on Google Drive).

---

## 2. Atomic Ticket Breakdown

### Ticket `F-01` — Trim `adk_orchestrator.py` `<= 700` Lines & Retire Legacy `argon` Exports
- **Target Files:** `Bud_Genius_Engine/_adk_payload_guards.py` (new), `Bud_Genius_Engine/adk_orchestrator.py`, `Bud_Genius_Engine/runtime_security_shields.py`, `Bud_Genius_Engine/Bud_Genius_Engine.py`, `Bud_Genius_Engine/__init__.py`
- **Contract:**
  1. Extract `_HIGH_CONFIDENCE_EXFIL_RE`, `_PRESERVED_AUDIT_MARKER_PATTERNS`, `_deobfuscate_projection_variants`, `detect_high_confidence_callback_threats`, and `truncate_tool_result_preserving_markers` into `Bud_Genius_Engine/_adk_payload_guards.py` and re-export them from `Bud_Genius_Engine/adk_orchestrator.py` so `Bud_Genius_Engine/adk_orchestrator.py` stays comfortably `<= 700` lines.
  2. Add `"_adk_payload_guards.py"` to `PROTECTED_SECURITY_MODULE_FILES` in `Bud_Genius_Engine/runtime_security_shields.py` to enforce `SEC-02` write-lock protection.
  3. Confirm `BUD_ARGON_MODEL` and `GEMINI_4_ARGON_MODEL` remain absent from active exports in `Bud_Genius_Engine/Bud_Genius_Engine.py` (`<= 700` lines) and `Bud_Genius_Engine/__init__.py`, while `normalize_model_name()` safely maps legacy `"argon"` / `"gemini-4-argon"` strings to `"gemini-4-hydrogen"`.

### Ticket `F-02` — Unify Mobile Bridge Module Surface
- **Target Files:** `bud_genius_mobile_bridge.py`, `Bud_Genius_Engine/bud_genius_mobile_bridge.py`, `Bud_Genius_Engine/Bud_Genius_Engine.py`, `Bud_Genius_Engine/__init__.py`, `Bud_Genius_Engine.py`
- **Contract:**
  1. Define an explicit canonical `__all__` surface on root `bud_genius_mobile_bridge.py` (`StandaloneDriveMobileClient`, `_get_lan_ip`, `build_mobile_agent_card`, `ensure_self_signed_mobile_tls_cert`, `get_mobile_bridge_status`, `read_standalone_mobile_drive_state`, `reconcile_pending_mobile_drive_updates`, `resolve_mobile_drive_sync_dirs`, `stage_standalone_mobile_drive_update`, `start_mobile_bridge`, `stop_mobile_bridge`).
  2. Align `Bud_Genius_Engine/bud_genius_mobile_bridge.py` with identical `__all__` exports and PEP 562 `__getattr__` delegation to root `bud_genius_mobile_bridge.py` so both entrypoints expose identical object identities with zero duplicated or conflicting logic.

### Ticket `F-03` — Clean Up `langsmith` Deprecation Warning in Test Suites
- **Target Files:** `test_gear_eval_suite.py`, `test_langgraph_agent.py`
- **Contract:**
  1. Add a narrowly scoped `warnings.filterwarnings("ignore", message=r".*asyncio\.iscoroutinefunction.*", category=DeprecationWarning, module=r"langsmith.*")` prior to `langgraph` / engine imports so Python 3.14 runs with `-W default` emit `0` third-party `langsmith` `DeprecationWarning`s while keeping `ResourceWarning`s strictly visible (`0` `ResourceWarning`s).

### Ticket `F-04` — Full `py_compile` & Seven-Suite Regression Verification
- **Verification Gate:**
  1. `py_compile` across all active `.py` files (`100%` pass, `0` workspace `.pyc` files).
  2. Execute `test_gear_eval_suite.py`, `test_bud_genius_100_final_polish.py`, `test_final_100_polish.py`, `test_sqlite_500gb_partition.py`, `test_herdr_bridge.py`, `test_lifeos_cherrypick.py`, and `test_langgraph_agent.py` with `python -B -W default`, verifying `100%` pass rates, `0` `ResourceWarning`s, `0` `DeprecationWarning`s, and `verify_kernel_integrity()["verified"] == True`.
