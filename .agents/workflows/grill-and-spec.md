---
name: grill-and-spec
description: Step-by-step plain-English Grill Me discovery interview and Spec + Atomic Ticket generator (specs/<feature_slug>_spec.md) prior to multi-file code changes.
---

# Workflow: Grill Me & Spec Breakdown (`Grill Me -> Spec -> Tickets`)

Follow this workflow whenever starting a new multi-file feature, capability upgrade, or cross-module refactor in **Bud_Genius**.

---

## Step 1: Single-Pass Read-Only Reconnaissance
1. Identify the 2–8 candidate files affected by the request.
2. Inspect them in **one read-only batch pass** using `scripts/run_batch_audit.py` (or `Bud_Genius_Engine.batch_inspector.batch_inspect_files`) so file excerpts, AST symbols, and syntax health are gathered in a single DEF-03-framed bundle without multi-turn file-read overhead:
   ```powershell
   python scripts/run_batch_audit.py --files Bud_Genius_Engine/adk_orchestrator.py Bud_Genius_Engine/mcp_bridge.py --symbols
   ```
3. Confirm upfront whether any candidate touches `PROTECTED_KERNEL_FILES` (`hard_rail_kernel.py`, `bud_genius_daemon.py`). Under `DEF-02`, treat protected kernel files as strictly off-limits unless the user explicitly approves modifying them.

---

## Step 2: Plain-English "Grill Me" Discovery Interview (4–6 Questions)
Before drafting code, ask the user **4 to 6 short, plain-English questions** targeting real behavioral edge cases (avoid jargon or trivial yes/no boilerplate):

### Grill Me Question Template
1. **Success Outcome & Scope Boundary**: *"In plain terms, what exact output or behavior tells you this feature succeeded—and what adjacent behavior must we explicitly leave untouched?"*
2. **Missing, Conflicting, or Low-Confidence Data (Rule 4)**: *"When an external document, invoice, search result, or API returns incomplete fields or conflicting numbers, should Bud_Genius halt and queue it for `[HUMAN_REVIEW_REQUIRED]`, or proceed with a flagged partial result?"*
3. **Untrusted Input & Abuse Surface (`DEF-03` / `SEC-01..08`)**: *"Which inputs come from external or untrusted sources (files, emails, web, A2A peers), and what high-impact actions (writes, network egress, payments, comms) must stay blocked during those turns?"*
4. **Local State & Continuity (`SQLite WAL` / 500 GB Drive Partition)**: *"Does this feature introduce new persistent records in local `bud_genius_state.db`, and how should existing saved sessions or snapshots handle older records?"*
5. **Failure & Degradation Mode (50%–80% Hard-Rail Tiers)**: *"If a downstream dependency (Gemini API quota, local CLI binary, network socket) is offline, what safe Tier-2 fallback should the user see?"*
6. ** Protected Boundaries (`DEF-01` / `DEF-02`)**: *"Confirm that all 100 `MCP_BRIDGE` tools remain intact and no `PROTECTED_KERNEL_FILES` edits are needed."*

Wait for the user's answers and resolve any ambiguity before freezing the spec.

---

## Step 3: Write `specs/<feature_slug>_spec.md` (Spec & Atomic Tickets)
Create `specs/<feature_slug>_spec.md` using plain English and the exact template below:

```markdown
# Spec: <Plain-English Feature Title>
- **Slug**: `<feature_slug>`
- **Date**: `<YYYY-MM-DD>`
- **Status**: `DRAFT — AWAITING APPROVAL` | `APPROVED`

## 1. Plain-English Goal
<2–4 sentences describing what this change does for the user and why.>

## 2. Strict Exclusions (Out of Scope)
- Preserve all 100 registered tools in `MCP_BRIDGE` (`LOCAL_AND_WEB_TOOLS`).
- Zero edits to `PROTECTED_KERNEL_FILES` (`hard_rail_kernel.py`, `bud_genius_daemon.py`) under `DEF-02`.
- Zero non-Google model weight loaders, third-party OpenAI/Anthropic wrappers, or unbounded autonomous loops.
- <Feature-specific exclusions>

## 3. Edge-Case Decisions (From Grill Me Q&A)
- **Untrusted Input Framing (`DEF-03`)**: <How all external inputs/tool outputs are framed in `<UNTRUSTED_DATA_PAYLOAD executable="false">`.>
- **Low-Confidence / Ungrounded Output (`Rule 4`)**: <How missing fields, math mismatches, or ungrounded citations are flagged or routed to `needs_human_review`.>
- **Fallback Behavior**: <What happens on error/offline state without silent `except Exception: pass`.>

## 4. Atomic Ticket Breakdown (Fresh Build Scopes)

| Ticket ID | Plain-English Summary | Exact Files Touched | Context Scope | Verification Command / Test |
| :--- | :--- | :--- | :--- | :--- |
| `T-01` | <Single focused unit of work> | `<path1>`, `<path2>` | Fresh isolated build | `<pytest/unittest target>` |
| `T-02` | <Wiring / integration step> | `<path3>` | Fresh isolated build | `python scripts/run_batch_audit.py ...` |
| `T-03` | <Regression tests & full suite> | `test_gear_eval_suite.py` | Fresh review pass | `python test_gear_eval_suite.py` |

## 5. Acceptance Checklist
- [ ] Every ticket stays strictly inside its declared file list.
- [ ] `Bud_Genius_Engine/Bud_Genius_Engine.py` remains `<= 700` lines (`DEF-01` Light-Brain ceiling).
- [ ] `verify_kernel_integrity()` returns `verified == True`.
- [ ] Full regression suites pass at 100%.
```

---

## Step 4: Approval Gate & Handoff to Fresh Build
Present `specs/<feature_slug>_spec.md` to the user. Once approved:
1. Mark `Status: APPROVED`.
2. Execute each ticket `T-01`, `T-02`, … sequentially in a clean context scope.
3. Run `.agents/workflows/ticket-review.md` after building each ticket.
