# Bud_Genius 2.0 • `v2.0.0-gear-certified` Final Release-Prep Specification (`R-01`..`R-04`)

- **Spec Path**: `specs/bud_genius_2_0_v2_0_0_gear_certified_release_spec.md`
- **Status**: `APPROVED`
- **Governance Gate**: `.agents/rules/spec_driven_gate.md` and `.agents/workflows/ticket-review.md`
- **Measurement Standard**: Metric SI / IEC units (`kg`, `km`, `°C`, `GB` / `GiB`, `MiB`, `ms`, `s`)

---

## 1. Non-Negotiable Hard-Rail Invariants

1. **DEF-02 Protected Kernel Immutability**:
   - ZERO edits to `Bud_Genius_Engine/hard_rail_kernel.py` or `bud_genius_daemon.py`; `verify_kernel_integrity()["verified"] == True`.
2. **DEF-01 Ceilings & Registry Preservation**:
   - `Bud_Genius_Engine/Bud_Genius_Engine.py <= 650` lines (`>= 50` lines of headroom below the `700`-line hard ceiling).
   - `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines, root `Bud_Genius_Engine.py <= 130` lines, `bud_genius_ui.py <= 250` lines (`0` Tkinter imports), and all `102` `MCP_BRIDGE` tools intact.
3. **Zero Warnings & Zero Drift**:
   - `0` `ResourceWarning`s, `0` third-party `DeprecationWarning`s, `drift_count == 0`, and `100%` pass rate across all 7 verification suites.

---

## 2. Atomic Ticket Contracts (`R-01` .. `R-04`)

### Ticket `R-01` — Give `Bud_Genius_Engine.py` `>= 50` Lines of Headroom Below `700`
- **Target Files**: `Bud_Genius_Engine/gemini_cost_router.py`, `Bud_Genius_Engine/Bud_Genius_Engine.py`, `Bud_Genius_Engine/__init__.py`
- **Contract**:
  - Extract the Tier-0 local Ollama background pre-check execution block from `BudGenius._execute_directive_core` into `async def try_execute_tier0_local_background(...)` in `Bud_Genius_Engine/gemini_cost_router.py` (accepting injectable probe/callback callables so existing `unittest.mock.patch` targets on `Bud_Genius_Engine` continue working with zero behavioral change) and compact `Bud_Genius_Engine/Bud_Genius_Engine.py` to `<= 650` lines.

### Ticket `R-02` — Clean Synthetic Test Skill, Retire Stale Model Docstring & Tighten UI CSP
- **Target Files**: `skills/skills_index.json`, `tools/lifeos_cognition.py`, `tools/tools_manifest.json`, `ui_web/index.html`, `ui_web/app.js`, `scripts/run_drift_report.py`
- **Contract**:
  1. Remove synthetic test skill `stress-gemini-telemetry-probe` from `skills/skills_index.json` and quarantine `skills/learned/stress-gemini-telemetry-probe.md` into `%LOCALAPPDATA%\BudGenius\quarantine\synthetic_test_skills\` (`103` clean production skills).
  2. Remove stale deprecated model docstring mention in `distill_teacher_agent_trajectory` (`tools/lifeos_cognition.py` and `tools/tools_manifest.json`), updating it to `'gemini-4-hydrogen'`.
  3. Tighten `ui_web/index.html` `Content-Security-Policy` `style-src` from `'self' 'unsafe-inline'` to `'self'`.

### Ticket `R-03` — Public Release Documentation (`README.md`, `LICENSE`) & Zero-Leak Export Audit
- **Target Files**: `README.md` (new), `LICENSE` (new)
- **Contract**:
  1. Author concise plain-English `README.md` (architecture overview, `python main.py --ui`, `python main.py --doctor`, `python scripts/run_drift_report.py`, `BUD_ADK_MODE`, Hard-Rail `DEF-01`..`DEF-03` & `SEC-01`..`SEC-08` invariants, local SQLite WAL vs `500.00 GiB` Drive isolation, and metric SI/IEC units) and MIT `LICENSE`.
  2. Execute `python -B scripts/export_public_repo.py --dry-run` confirming `zero_leaks_verified == True` (`leak_count == 0`).

### Ticket `R-04` — Final 7-Suite, Doctor & Drift Certification Gate (`v2.0.0-gear-certified`)
- **Verification**:
  - Run `python -B main.py --doctor`, `python -B scripts/run_drift_report.py --stdout` (`drift_count=0`), `py_compile` across all active `.py` files, and all 7 regression suites under `python -B -W error::ResourceWarning` (`100%` pass rate, `0` `ResourceWarning`s, `0` `DeprecationWarning`s, `verify_kernel_integrity()["verified"] == True`).
