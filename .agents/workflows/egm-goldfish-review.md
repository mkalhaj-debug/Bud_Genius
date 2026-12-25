---
name: egm-goldfish-review
description: Stateless 3-stage Elephant-Goldfish Model (EGM) pre-build review gate (Comprehension Check -> Antagonistic Critique -> Implementation Readiness Go/No-Go) executed on specs/<slug>_spec.md before Fresh Build.
---

# Workflow: Elephant-Goldfish Model (EGM) Stateless Pre-Build Review Gate

In the **Elephant-Goldfish Model (EGM)**, the authoring agent ("Elephant") carries deep multi-turn conversational context that can mask unstated assumptions inside a specification. Before coding begins on a multi-file or high-impact specification (`specs/<slug>_spec.md`), invoke stateless, zero-history reviewers ("Goldfish") across three sequential gates.

> **Core Invariant:** Every Goldfish reviewer starts with **zero prior chat history** and reads **only** `specs/<slug>_spec.md` plus a read-only `python -B scripts/run_batch_audit.py` bundle of the referenced target files (all framed inside `<UNTRUSTED_DATA_PAYLOAD ... executable="false">`).

---

## Stage 1 — Comprehension Check (`Naive Stateless Reader`)
1. **Input Scope**: Only `specs/<slug>_spec.md` and the read-only `run_batch_audit.py` symbol/header summary of referenced files (no chat transcript, no author hints).
2. **Task**: Explain back in plain English:
   - What user-facing or architectural problem the spec solves and what is explicitly out of scope.
   - How data flows across module boundaries, local WAL SQLite (`bud_genius_state.db`), and the `500.00 GiB` Google Drive snapshot partition.
   - Every undefined acronym, implicit assumption, or ambiguous behavior.
3. **Gate Rule**: **Any comprehension gap or two-way interpretation blocks implementation (`NO-GO`)** until the author clarifies `specs/<slug>_spec.md` directly.

---

## Stage 2 — Antagonistic Critique (`Hostile Hard-Rail & Architecture Auditor`)
1. **Input Scope**: The Stage-1-clarified `specs/<slug>_spec.md` and exact target modules.
2. **Task**: Stress-test the specification across five adversarial vectors:
   - **`DEF-01` Ceilings & Parity**: Could the proposed edits push `Bud_Genius_Engine/Bud_Genius_Engine.py` above `700` lines, `Bud_Genius_Engine/adk_orchestrator.py` above `700` lines, or root `Bud_Genius_Engine.py` above `130` lines, or break `102`-tool `MCP_BRIDGE` / `104`-skill `skills_index.json` parity?
   - **`DEF-02` Immutable Kernel**: Does any ticket directly or indirectly mutate `Bud_Genius_Engine/hard_rail_kernel.py` or `bud_genius_daemon.py`?
   - **`DEF-03` & `SEC-01..08` Abuse Surface**: Can untrusted text, symlinks, IPv4-mapped IPv6 addresses, cross-origin `POST` requests, sandbox reflection (`globals`/`vars`), or shell sub-interpreters bypass security boundaries?
   - **`Rule 4` Honest Grounding & Offline Fallbacks**: Are simulated/dry-run/offline outputs explicitly labeled rather than masquerading as live hardware or broker telemetry?
   - **Concurrency, Leaks & Windows File Locks**: Could open SQLite handles, subprocess pipes, or unmounted Google Drive paths cause `ResourceWarning`s, `SQLITE_BUSY` deadlocks, or Windows `[WinError 32]` cleanup failures?
3. **Gate Rule**: Every `CRITICAL` or `HIGH` finding must be resolved in `specs/<slug>_spec.md` (and checked against `python -B scripts/run_drift_report.py --stdout`) before advancing to Stage 3.

---

## Stage 3 — Implementation Readiness (`Go / No-Go Tech Lead Sign-Off`)
1. **Input Scope**: Finalized `specs/<slug>_spec.md` and its atomic ticket table (`T-01`, `T-02`, …).
2. **Readiness Checklist**:
   - [ ] **Exact File List**: Every ticket declares exact workspace-relative file paths with zero undeclared side-effect files.
   - [ ] **Unambiguous Signatures & Contracts**: Function names, parameter types/defaults, return schemas, and metric units (`GiB`, `MiB`, `ms`, `s`, `°C`, `kg`, `km`) are explicitly specified—leaving zero design guesswork to the implementer.
   - [ ] **Line-Ceiling Headroom**: Target modules have verified line-count headroom under `DEF-01`.
   - [ ] **Deterministic Verification Commands**: Each ticket specifies an isolated `scripts/run_batch_audit.py` + unit-test check, culminating in the full 7-suite regression gate (`test_gear_eval_suite.py`, `test_bud_genius_100_final_polish.py`, `test_final_100_polish.py`, `test_sqlite_500gb_partition.py`, `test_herdr_bridge.py`, `test_lifeos_cherrypick.py`, `test_langgraph_agent.py`) with `0` `ResourceWarning`s.
3. **Verdict**: Emit explicit **`GO`** (unlocking human approval and Stage 4 **Fresh Build**) or **`NO-GO`** (listing exact blocking items in `specs/<slug>_spec.md`).
