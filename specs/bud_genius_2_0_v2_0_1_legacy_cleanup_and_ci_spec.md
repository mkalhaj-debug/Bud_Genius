# Bud_Genius 2.0 • `v2.0.1` Legacy Symbol Cleanup & GitHub Actions CI Specification (`P-01`..`P-03`)

- **Spec Path**: `specs/bud_genius_2_0_v2_0_1_legacy_cleanup_and_ci_spec.md`
- **Status**: `APPROVED`
- **Governance Gate**: `.agents/rules/spec_driven_gate.md` and `.agents/workflows/ticket-review.md`
- **Measurement Standard**: Metric SI / IEC units (`kg`, `km`, `mm`, `°C`, `GB` / `GiB`, `MiB`, `ms`, `s`)

---

## 1. Non-Negotiable Hard-Rail Invariants

1. **DEF-02 Protected Kernel Immutability**:
   - ZERO edits to `Bud_Genius_Engine/hard_rail_kernel.py` or `bud_genius_daemon.py`; `verify_kernel_integrity()["verified"] == True`.
2. **DEF-01 Ceilings & Registry Preservation**:
   - `Bud_Genius_Engine/Bud_Genius_Engine.py <= 650` lines, `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines, root `Bud_Genius_Engine.py <= 130` lines, `bud_genius_ui.py <= 250` lines (`0` Tkinter imports), and all `102` `MCP_BRIDGE` tools intact.
3. **Zero Warnings, Zero Leaks & Zero Drift**:
   - `0` `ResourceWarning`s, `0` third-party `DeprecationWarning`s, `drift_count == 0`, `leak_count == 0`, and `100%` pass rate across all 7 verification suites.

---

## 2. Atomic Ticket Contracts (`P-01` .. `P-03`)

### Ticket `P-01` — Retire Legacy Tkinter Export & `antigravity-argon-platform` Alias
- **Target Files**: `Bud_Genius_Engine/Bud_Genius_Engine.py`, `Bud_Genius_Engine/__init__.py`, `Bud_Genius_Engine.py`, `skills/skills_index.json`, `test_gear_eval_suite.py`, `test_bud_genius_100_final_polish.py`, `scripts/run_drift_report.py`, `ui_web/index.html`, `ui_web/app.js`
- **Contract**:
  1. Remove `insert_rich_markdown_into_tk_text` from `Bud_Genius_Engine.py` (root shim), `Bud_Genius_Engine/__init__.py` (`__all__`), and `Bud_Genius_Engine/Bud_Genius_Engine.py` (`_LAZY_DOMAIN_GROUPS`), while keeping `Bud_Genius_Engine/text_presentation.py` clean and importing directly from `Bud_Genius_Engine.text_presentation` in `test_gear_eval_suite.py`.
  2. Remove the retired `antigravity-argon-platform` skill entry from `skills/skills_index.json` (`102` clean production skills matching `102` `MCP_BRIDGE` tools) and reversibly quarantine `skills/core/antigravity-argon-platform.md` into `%LOCALAPPDATA%\BudGenius\quarantine\retired_skills\`.

### Ticket `P-02` — Add GitHub Actions CI & Release Docs (`SECURITY.md`, `CHANGELOG.md`)
- **Target Files**: `.github/workflows/ci.yml` (new), `SECURITY.md` (new), `CHANGELOG.md` (new), `README.md`, `scripts/export_public_repo.py`
- **Contract**:
  1. Create `.github/workflows/ci.yml` running `py_compile`, `python -B scripts/run_drift_report.py --stdout`, `python -B scripts/export_public_repo.py --dry-run`, and all 7 verification suites under `-B -W error::ResourceWarning` on `push` and `pull_request` (and allow `.github/` through `scripts/export_public_repo.py`).
  2. Add concise `SECURITY.md` (Hard-Rail `DEF-01`..`DEF-03`, `SEC-01`..`SEC-08`, Rules 4–6, local SQLite WAL isolation, vulnerability reporting) and `CHANGELOG.md` (`v2.0.1` & `v2.0.0-gear-certified` release notes in metric units).

### Ticket `P-03` — Final Certification Gate
- **Verification**:
  - Run `python -B main.py --doctor`, `python -B scripts/run_drift_report.py --stdout` (`drift_count=0`), `python -B scripts/export_public_repo.py --dry-run` (`leak_count=0`), `py_compile` across all active `.py` files, and all 7 verification suites under `python -B -W error::ResourceWarning` (`100%` pass rate, `0` warnings).
