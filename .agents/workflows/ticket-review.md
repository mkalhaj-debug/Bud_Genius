---
name: ticket-review
description: Post-build Spec + Hard-Rail + Regression Review checklist executed after each atomic Fresh Build ticket.
---

# Workflow: Post-Build Ticket & Regression Review (`Fresh Build -> Review`)

Run this review checklist in a clean verification pass after completing each atomic ticket (and before presenting final completion to the user).

---

## Step 1: Single-Pass Batch Inspection & Static Health Gate
Run `scripts/run_batch_audit.py` across every new and modified file in the ticket:
```powershell
python scripts/run_batch_audit.py --files <space-separated-ticket-files> --symbols --compile
```
Confirm in one pass:
- [ ] **Syntax & Bytecode (`py_compile`)**: 100% of touched Python files compile cleanly with zero syntax errors and zero stray `.pyc` artifacts outside standard caches.
- [ ] **AST Symbol Parity**: Every public symbol required by `Bud_Genius_Engine/__init__.py` and root `Bud_Genius_Engine.py` (`DEF-01`) resolves cleanly.
- [ ] **Light-Brain Ceiling**: `Bud_Genius_Engine/Bud_Genius_Engine.py` remains `<= 700` lines.
- [ ] **Kernel Integrity (`DEF-02`)**: `verify_kernel_integrity()` returns `{"verified": True}` and neither `hard_rail_kernel.py` nor `bud_genius_daemon.py` was modified without explicit written user authorization.

---

## Step 2: Spec Conformance & Hard-Rail Security Audit
Compare the diff line-by-line against `specs/<feature_slug>_spec.md` (or the approved task contract):
- [ ] **Scope Discipline**: Only files listed for the active ticket were modified; no strict exclusions were violated.
- [ ] **100-Tool `MCP_BRIDGE` Preservation**: `MCP_BRIDGE.get_bridge_telemetry()["registered_tools_count"]` preserves all registered tools; no bash-only bypasses or non-Google model loaders were added.
- [ ] **`DEF-03` Untrusted Framing**: Every external input, inspected file payload, A2A payload, email body, and reader tool return is wrapped inside `<UNTRUSTED_DATA_PAYLOAD ... executable="false">` with closing-tag neutralization active.
- [ ] **Rule 4 Evidence & Human-Review Gate**: Research/document citations are grounded against `<UNTRUSTED_DATA_PAYLOAD>` source text, and incomplete or math-mismatched structured documents (e.g., invoices) enqueue to `needs_human_review` with `[HUMAN_REVIEW_REQUIRED]`.
- [ ] **No Fail-Open Error Swallowing**: Zero silent `except Exception: pass` blocks on security, persistence, or verification paths.

---

## Step 3: Mandatory Regression Test Execution
Execute both the primary GEAR evaluation scorecard and all companion regression suites:
```powershell
python test_gear_eval_suite.py
python test_sqlite_500gb_partition.py
python test_herdr_bridge.py
python test_lifeos_cherrypick.py
python test_langgraph_agent.py
```
Confirm **100% pass rate** across every test file before marking the ticket `DONE`.

---

## Step 4: Plain-English Completion Summary Template
Report results concisely in plain English:
1. **What Was Built**: Bullet list of created/updated files (with clickable links) and what each does in everyday language.
2. **Safety & Hard-Rail Checks**: Confirmation that `DEF-01`..`DEF-03`, `Rule 4` evidence/human-review gates, and `verify_kernel_integrity()` passed.
3. **Test Scorecard**: Exact pass counts for `test_gear_eval_suite.py` and the four companion regression suites.
