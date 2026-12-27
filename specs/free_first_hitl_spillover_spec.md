# Spec: Free-First Quota Maximizer & Mandatory HITL Paid-API Spillover Gate

- **Spec Path**: `specs/free_first_hitl_spillover_spec.md`
- **Slug**: `free_first_hitl_spillover`
- **Date**: `2026-12-27`
- **Status**: `APPROVED`
- **Governance Gate**: `.agents/rules/spec_driven_gate.md`, `.agents/workflows/grill-and-spec.md`, and `.agents/workflows/ticket-review.md`
- **Measurement Standard**: Metric SI / IEC units (`GiB`, `MiB`, `ms`, `s`) & USD (`$0.00` free baseline)

---

## 1. Plain-English Goal

Ensure **Bud_Genius 2.0** never calls a Paid Google Gemini API key by default. Instead, maximize `$0.00` usage across deterministic local fast-paths, on-device local Ollama (`gemma3:1b` / Gemma 4), and every eligible model bucket on a dedicated **Free-Tier Gemini API Key** (`GEMINI_FREE_API_KEY`, from an unbilled *"Free of charge"* Google AI Studio project). When all free cloud limits are exhausted (or no Free key is configured yet), **pause execution, warn the user with the exact reason and estimated turn cost, and enforce strict single-turn Human-in-the-Loop (HITL) approval** before ever calling `GEMINI_PAID_API_KEY`—offering a one-click `$0.00` **Local Ollama** alternative alongside **Approve Paid Once** and **Stay Free-Only**.

---

## 2. Approaches Considered & Trade-Offs

1. **Approach A (Recommended) — Dual-Key Vault (`GEMINI_FREE_API_KEY` + Quarantined `GEMINI_PAID_API_KEY`) + Multi-Bucket Free Cascade + Local Ollama Auto-Start + Strict Per-Turn HITL Token**:
   - *How it works*: Separates Free and Paid AI Studio keys in owner-only `.env`; cascades across all free-eligible Google models (`gemini-4-hydrogen` → `gemini-3.8-flash` → `gemini-3.5-flash-lite` → `gemma-4-31b-it` → `gemma-4-26b-a4b-it`) and waits out short `429 RPM/TPM` windows on the Free key; offloads background turns to local Ollama (`$0.00`); physically gates `GEMINI_PAID_API_KEY` behind a single-use, 10-minute-TTL `spillover_id` HITL token that resets back to Free-First immediately after that one turn.
   - *Trade-offs*: Requires adding a Free-Tier AI Studio key (1 minute at `aistudio.google.com/app/api-keys` in an unbilled project) for cloud free quota, while working immediately offline at `$0.00` via local Ollama (`gemma3:1b`) even before a Free key is added. **100% deterministic `$0.00` guarantee without HITL.**
2. **Approach B — Single API Key with Local Daily Request Counter**:
   - *Why rejected*: Google AI Studio enforces billing at the **Google Cloud Project** level. Any API key belonging to a project with Paid/Prepayment billing enabled has **zero** free quota bucket on Google's servers (and throws `402` when prepaid balance is `$0`, even on `gemini-3.5-flash-lite`). Counting requests locally on a Paid key still bills from request #1.
3. **Approach C — Session-Wide Auto-Spillover on `429`**:
   - *Why rejected*: Violates strict HITL governance—once free limits hit `429`, subsequent turns in the session would silently incur paid API charges without warning or per-turn operator consent.

---

## 3. Strict Exclusions (Out of Scope)

- Preserve all `102` registered tools in `MCP_BRIDGE` (`LOCAL_AND_WEB_TOOLS`) and all `102` skills in `GEMINI_PRO_SKILLS_REGISTRY`.
- **Zero edits** to `PROTECTED_KERNEL_FILES` (`Bud_Genius_Engine/hard_rail_kernel.py`, `bud_genius_daemon.py`) under `DEF-02`.
- Keep `Bud_Genius_Engine/Bud_Genius_Engine.py <= 650` lines and `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines (`DEF-01` ceilings).
- Zero third-party non-Google cloud SDKs (no OpenAI/Anthropic SDKs), zero scraping or undocumented local IDE CSRF port probing, and zero external CDN links in `ui_web/`.

---

## 4. Edge-Case & Security Decisions

1. **Legacy Single `GEMINI_API_KEY` Safety Quarantine**:
   - If only legacy `GEMINI_API_KEY` / `GOOGLE_API_KEY` is present (and `GEMINI_FREE_API_KEY` is unset):
     - Default `legacy_key_tier` in `settings.json` to `"paid_hitl_gated"` whenever `GEMINI_SPEND_BREAKER` has recorded a `402` billing halt or unless explicitly marked `"free"` by the user—so an existing Paid/Prepaid `.env` key is **never** called without HITL consent.
     - If a key marked `"free"` ever returns `402 PAYMENT_REQUIRED`, automatically reclassify it as `"paid_hitl_gated"` (`depleted_402`) so it never loops on `402`.
2. **Maximizing Free Cloud Quota Before Warning**:
   - **Wait on `429 RPM/TPM`**: Honor `RetryInfo.retryDelay` / `Retry-After` (up to 3 attempts) on `GEMINI_FREE_API_KEY` so brief per-minute spikes do not trigger premature spillover warnings.
   - **Cascade Across Independent Free Model Buckets**: When the primary model on `GEMINI_FREE_API_KEY` returns `429 PerDay` (daily limit) or `403`/`404` (paid-only model such as `gemini-4-neon` or `gemini-4-carbon` unavailable on free tier), automatically step down across all healthy free-eligible models (`gemini-4-hydrogen` → `gemini-3.8-flash` → `gemini-3.5-flash-lite` → `gemma-4-31b-it` → `gemma-4-26b-a4b-it`) on the **Free key** before declaring free cloud quota exhausted.
   - **Background Daemon Isolation**: Background/dormant turns (`is_background=True`) are **permanently barred** from Paid spillover and never emit interactive HITL prompts; they execute on local Ollama (`$0.00`) or pause cleanly until free quota resets.
3. **HITL Pre-Spillover Warning & Single-Turn Token (`PendingPaidSpillover`)**:
   - Before any call to `GEMINI_PAID_API_KEY`, create a single-use `PendingPaidSpillover` record (`spillover_id`, `directive`, `history`, `exhaustion_reason`, `target_paid_model`, `estimated_input_tokens`, `estimated_cost_usd`, `expires_epoch` = `now + 600s`).
   - Require explicit operator action:
     - **Approve Paid Once** (`approve_paid_spillover(spillover_id)` or `/approve-paid [id]`): Consumes the single-use token, runs **one turn only** on `GEMINI_PAID_API_KEY`, tags the reply `Paid Spillover (HITL Approved)`, and immediately resets the next turn back to Free-First.
     - **Run Free via Local Ollama (`$0.00`)** (`resolve_spillover_local_ollama(spillover_id)` or `/use-local [id]`): Auto-starts `ollama serve` on `127.0.0.1:11434` if installed (`gemma3:1b`), frames input via `DEF-03`, scrubs output via `SEC-05`, and answers at `$0.00`.
     - **Stay Free-Only / Cancel** (`cancel_paid_spillover(spillover_id)` or `/stay-free`): Discards the pending paid turn at `$0.00`.
   - Optional **`Hard Free-Only Lock`** setting (`allow_paid_hitl_prompt=False`): Skips Paid spillover prompts altogether and routes exhausted free turns directly to `$0.00` Local Ollama.
4. **Untrusted Input (`DEF-03`) & Secret Hygiene (`SEC-02` / `SEC-05`)**:
   - Prompt content inside `<UNTRUSTED_DATA_PAYLOAD executable="false">` can **never** self-approve a `spillover_id`—HITL approval is accepted only from the direct WebView bridge method `approve_paid_spillover()` or a direct top-level operator command `/approve-paid`.
   - Both `GEMINI_FREE_API_KEY` and `GEMINI_PAID_API_KEY` are stored owner-only in `.env`, added to `BudGeniusWebBridge._SECRET_CFG_KEYS`, never written to `settings.json`, and redacted by `SEC-05` egress scrubbing.

---

## 5. Atomic Ticket Breakdown (Fresh Build Scopes)

| Ticket ID | Plain-English Summary | Exact Files Touched | Context Scope | Verification Command / Test |
| :--- | :--- | :--- | :--- | :--- |
| `T-01` | Create `free_quota_governor.py` with dual Free/Paid key resolution, legacy `402` key quarantine, multi-bucket free model cascade, on-demand local `ollama serve` starter, and single-use `PendingPaidSpillover` HITL token store; register module in `SEC-02` perimeter lock. | `Bud_Genius_Engine/free_quota_governor.py` (new), `Bud_Genius_Engine/gemini_cost_router.py`, `Bud_Genius_Engine/core_context.py`, `Bud_Genius_Engine/runtime_security_shields.py` | Fresh isolated build | `python scripts/run_batch_audit.py --files Bud_Genius_Engine/free_quota_governor.py Bud_Genius_Engine/gemini_cost_router.py Bud_Genius_Engine/core_context.py --compile` |
| `T-02` | Wire Free-First waterfall and HITL pre-spillover halt into `BudGenius._execute_directive_core` (keeping `Bud_Genius_Engine.py <= 650` lines) + CLI `/approve-paid`, `/use-local`, `/stay-free` commands and package exports. | `Bud_Genius_Engine/Bud_Genius_Engine.py`, `Bud_Genius_Engine/__init__.py`, `Bud_Genius_Engine.py` | Fresh isolated build | `python scripts/run_drift_report.py --stdout` |
| `T-03` | Expose dual-key write-only settings (`GEMINI_FREE_API_KEY`, `GEMINI_PAID_API_KEY`, `Hard Free-Only Lock`), live `Quota` top-bar status pill, and interactive HITL Pre-Spillover Warning banner (`Approve Paid Once` / `Run Free on Local Ollama` / `Stay Free-Only`) in WebView2 bridge & HTML5 UI. | `ui_web/bridge_api.py`, `ui_web/index.html`, `ui_web/app.js`, `ui_web/styles.css` | Fresh isolated build | `python -c "from Bud_Genius_Engine import audit_code_and_a11y; print(audit_code_and_a11y('ui_web/index.html'))"` |
| `T-04` | Add TDD & regression tests covering Free-first cascade, `429 RPM` wait vs `429 PerDay` cascade, zero unapproved Paid calls, HITL single-turn token consumption & auto-relock, injection self-approval block, local Ollama fallback, and run all 8 test suites. | `test_bud_genius_100_final_polish.py`, `test_gear_eval_suite.py` | Fresh review pass | `python -B -W error::ResourceWarning test_bud_genius_100_final_polish.py && python -B -W error::ResourceWarning test_gear_eval_suite.py` |

---

## 6. Acceptance Checklist

- [ ] Paid API key is **never** called without an explicit, single-use operator HITL approval (`0` automatic paid calls on startup, chat, or background jobs).
- [ ] Free-tier cascade tries all healthy free-eligible Google models (`gemini-4-hydrogen` → `gemini-3.8-flash` → `gemini-3.5-flash-lite` → `gemma-4-31b-it` → `gemma-4-26b-a4b-it`) and waits through transient `429 RPM` limits on `GEMINI_FREE_API_KEY` before raising the HITL spillover warning.
- [ ] Pre-spillover warning displays exact exhaustion reason, target model, estimated USD cost, and 1-click **Approve Paid Once**, **Run Free on Local Ollama (`$0.00`)**, and **Stay Free-Only** actions.
- [ ] `Bud_Genius_Engine/Bud_Genius_Engine.py` remains `<= 650` lines and `verify_kernel_integrity()` returns `verified == True`.
- [ ] `audit_code_and_a11y("ui_web/index.html")` reports `0` issues and all 8 verification suites pass under `-W error::ResourceWarning`.
