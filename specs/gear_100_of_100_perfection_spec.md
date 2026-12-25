# Specification: Bud_Genius 2.0 — GEAR 100/100 Principal Hardening & Gemini API Cost/Compliance Governance

- **Spec ID**: `gear_100_of_100_perfection_spec`
- **Status**: `APPROVED`
- **Date**: `2026-12-16`
- **Pipeline**: `Spec-Driven Build Gate (Reconnaissance Batch Audit -> Approved Spec -> Fresh Build Tickets T-01..T-06 -> Review)`

---

## 1. Goal & Scope
Achieve 100/100 architectural, security, protocol, and Gemini API cost-governance compliance across Bud_Genius 2.0 by closing all remaining sandbox descriptor escapes, executable/manifest write-lock boundaries, DNS-rebinding TOCTOU windows, Mobile TLS defaults, PyPI `--require-hashes` verification, Ollama failover framing, bounded SQLite telemetry retention, MCP parameter schema descriptions, and Gemini API 3-tier cost routing / prefix locking / deterministic retry & spend circuit breaking.

## 2. Non-Negotiable Invariants & Exclusions
1. **`DEF-02` Protected Kernel Immutability**: ZERO edits to `Bud_Genius_Engine/hard_rail_kernel.py` (`sha256=ee2b3af6c033f60a230129a09176e914ef9398cb94003b8c15bd4872338a94aa`) or `bud_genius_daemon.py` (`sha256=4b7cdd3865d9e3e8be1e7d2cbc2f2bf9679e6dad3d44dd426db183f6688554b8`). `verify_kernel_integrity()` must remain `{"verified": True}` with bit-for-bit identical digests.
2. **`DEF-01` Light-Brain & Registry Preservation**:
   - `Bud_Genius_Engine/Bud_Genius_Engine.py` must remain `<= 700` lines.
   - Root `Bud_Genius_Engine.py` must remain `<= 130` lines with 100% singleton object-ID parity.
   - All `102` registered tools in `MCP_BRIDGE` and `102` skills in `GEMINI_PRO_SKILLS_REGISTRY` must be preserved.
3. **Pure-Gemini & Fail-Closed Quality**:
   - Zero non-Google third-party LLM SDKs.
   - Zero `ResourceWarning`s and 100% pass rate across all required verification suites.

---

## 3. Atomic Ticket Contracts (`T-01` through `T-06`)

### Ticket `T-01` — Close Sandbox `os.open`/`io.FileIO` Escape & Lock Full Executable/Manifest Perimeter
- **Target Files**: `Bud_Genius_Engine/runtime_security_shields.py`, `tools/os_filesystem.py`
- **Contract**:
  1. Add `"fdopen"` and `"FileIO"` to `_FORBIDDEN_SANDBOX_CALLS`, and in `_SandboxASTVerifier.visit_Attribute` / `visit_Call`, explicitly block `os.open`, `os.read`, `os.write`, `os.fdopen`, `os.scandir`, `os.walk`, `os.listdir`, and `io.FileIO`.
  2. In `tools/os_filesystem.py` (`run_local_python_sandbox`), wrap `io.FileIO` with the same secret-read and `_SANDBOX_OUT_DIR`-write checks as `builtins.open`, and replace `os.open` / `os.fdopen` with deterministic `PermissionError` blockers inside `_install_sandbox_open_guard()`.
  3. Expand `PROTECTED_SECURITY_MODULE_FILES` in `runtime_security_shields.py` to write-lock `main.py`, `bud_genius_ui.py`, `bud_genius_ui_dialogs.py`, `bud_genius_mesh_gateway.py`, `bud_genius_mobile_bridge.py`, `comms_daemon.py`, `daemon_node.py`, `smtp_dispatch.py`, `smtp_dispatch_with_attachments.py`, `tools_manifest.json`, `skills_index.json`, `run_mcp_server.py`, `run_batch_audit.py`, and `settings.json` against runtime agent tool/shell writes, and block `mode == "write"` in `assert_path_not_secret_or_restricted` (plus shell mutation guards in `execute_local_command`) for any `.py` file resolving inside `<workspace_root>/tools/` or `<workspace_root>/Bud_Genius_Engine/`.
  4. Preserve `bud_genius_ui.py` `SettingsDialog` (`atomic_write_json`), `DormantPeerMindLearningManager` / `LazySkillsRegistry` skill persistence, and `oss_provisioner` approved flows.

### Ticket `T-02` — Pin Resolved IP in `safe_urlopen` (Zero DNS-Rebinding TOCTOU), Default Mobile Bridge to TLS & Enforce PyPI Hash Verification
- **Target Files**: `Bud_Genius_Engine/runtime_security_shields.py`, `bud_genius_mobile_bridge.py`, `Bud_Genius_Engine/oss_provisioner.py`
- **Contract**:
  1. In `runtime_security_shields.py`, validate target hostname DNS resolution to a public global IP (rejecting `127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.169.254`, `::1`, `fc00::/7`, `fe80::/10` and all non-global IPs) and pin that exact validated IP at socket connection time via custom `http.client.HTTPConnection` / `HTTPSConnection` (`urllib.request.HTTPHandler` / `HTTPSHandler`) while preserving the original `Host` header and TLS SNI `server_hostname`. On every HTTP redirect (`301`/`302`/`303`/`307`/`308`), re-validate the redirect URL and pin *that hop's* newly resolved public IP.
  2. In `bud_genius_mobile_bridge.py` (`_resolve_tls_credentials`), default `enable_tls` to `True` unless `BUD_MOBILE_ENABLE_TLS` is explicitly `"0"`, `"false"`, `"no"`, or `"off"`, falling back gracefully to HTTP only when neither `cryptography` nor `openssl` can provision a certificate.
  3. In `Bud_Genius_Engine/oss_provisioner.py` (`install_oss_package`), for `ecosystem == "pypi"` with `dry_run=False, user_approved=True`: resolve a verified `sha256:<64-hex>` wheel/sdist digest from PyPI JSON metadata if not already supplied (halting cleanly under Hard-Rail Rule 4 if no verified `sha256` digest is available), write `<package_id>==<version> --hash=<norm_digest>` into a temporary `requirements.txt` inside `tempfile.TemporaryDirectory`, and execute `[sys.executable, "-m", "pip", "install", "--require-hashes", "--only-binary=:all:", "-r", req_path]` (falling back without `--only-binary=:all:` only if sdist hash was pinned, still keeping `--require-hashes`).

### Ticket `T-03` — Harden Local Ollama Failover, Structured Persistence Logging & Bounded SQLite Telemetry Retention
- **Target Files**: `Bud_Genius_Engine/Bud_Genius_Engine.py`, `Bud_Genius_Engine/adk_orchestrator.py`, `Bud_Genius_Engine/shard_storage.py`, `Bud_Genius_Engine/sqlite_state_store.py`
- **Contract**:
  1. Harden local Ollama fallback (`_local_ollama_fallback`, extracted cleanly or kept within `Bud_Genius_Engine/Bud_Genius_Engine.py <= 700` lines) so it queries `http://127.0.0.1:11434/api/tags` (bypassing system HTTP proxy) to pick the first installed local tag (defaulting to `"gemma3:1b"`), sends `[{"role": "system", "content": system_instruction}, {"role": "user", "content": inbound_framed_msg}]`, applies `scrub_sensitive_egress` to the reply, and passes `session_service=SQLITE_SESSION_SERVICE` + a turn `session_id` into `GearHardRailCallbacks.after_tool_callback`.
  2. Replace silent `except Exception: pass` blocks in `Bud_Genius_Engine/shard_storage.py` (`record`) and `Bud_Genius_Engine/adk_orchestrator.py` (`after_tool_callback`) with structured `get_budgenius_logger(...)` debug/warning logs.
  3. Add bounded rolling retention (`max_retained=2000`) to `record_storage_telemetry` (`storage_partition_telemetry`) and `drive_snapshots` table rows in `Bud_Genius_Engine/sqlite_state_store.py`.

### Ticket `T-04` — Enrich MCP Tool Parameter Descriptions & Stdio Capability Handlers
- **Target Files**: `Bud_Genius_Engine/mcp_bridge.py`, `scripts/run_mcp_server.py`
- **Contract**:
  1. Parse `Args:` parameter descriptions from tool docstrings in `build_json_schema_for_callable` (`Bud_Genius_Engine/mcp_bridge.py`) and attach `"description"` to each matching `properties[pname]` entry in `inputSchema`.
  2. Advertise `"resources": {}` and `"prompts": {}` in `initialize` capabilities and handle `resources/list` -> `{"resources": []}` and `prompts/list` -> `{"prompts": []}` in both `MCP_BRIDGE.handle_mcp_jsonrpc` and `scripts/run_mcp_server.py`.

### Ticket `T-05` — End-to-End Offline ReAct Taint-Loop & Hardening Regression Suite (`TestGear100Of100Perfection`)
- **Target Files**: `test_gear_eval_suite.py`
- **Contract**:
  1. Add `TestGear100Of100Perfection` verifying `T-01` sandbox `os.open`/`io.FileIO` & perimeter write-locks, `T-02` IP-pinned `safe_urlopen` DNS-rebinding & redirect hop pinning + `pip install --require-hashes` & missing-digest Rule 4 halt, `T-04` MCP parameter `"description"` & `resources/list`/`prompts/list`, and `T-03`/`SEC-07` end-to-end offline mocked `genai_client.chats.create` multi-turn ReAct loop proving indirect prompt injection sink blocking + `SQLITE_SESSION_SERVICE` event logging.

### Ticket `T-06` — Gemini API Cost Governance, Model Pinning, Prefix Locking & Deterministic Retry / Spend Circuit Breaker
- **Target Files**: `Bud_Genius_Engine/gemini_cost_router.py` (new), `Bud_Genius_Engine/model_router.py`, `Bud_Genius_Engine/core_context.py`, `Bud_Genius_Engine/Bud_Genius_Engine.py`, `Bud_Genius_Engine/adk_orchestrator.py`, `Bud_Genius_Engine/sqlite_state_store.py`, `Bud_Genius_Engine/__init__.py`, `Bud_Genius_Engine.py`, `bud_genius_ui.py`, `Bud_Genius_Engine/video_capabilities.py`, `test_gear_eval_suite.py`
- **Contract**:
  1. **Model Pinning & Three-Tier Routing (`gemini_cost_router.py` + `model_router.py`):**
     - Remove deprecated `gemini-4-argon` from active candidate/UI pools (normalizing legacy `"gemini-4-argon"` / `"argon"` requests safely to `gemini-4-hydrogen` so no call redirects to \$4/\$20 `gemini-4-carbon`, while keeping `GEMINI_4_ARGON_MODEL` / `BUD_ARGON_MODEL` symbols exported as compatibility aliases to `"gemini-4-hydrogen"`).
     - Tier 1 (`TIER_1_ROUTINE`): `gemini-3.5-flash-lite` (\$0.30 / \$2.50 per 1M tokens) for routine routing, extraction, SQLite/formatting, and Stage-3 intent classification.
     - Tier 2 (`TIER_2_AGENTIC`): `gemini-4-hydrogen` (\$1.50 / \$7.50) and `gemini-4-neon` (\$3.00 / \$15.00) for multi-step agentic tool orchestration.
     - Tier 3 (`TIER_3_FRONTIER`): `gemini-4-carbon` (\$4.00 / \$20.00), gated strictly behind explicit complexity/escalation triggers (`escalate_frontier=True`, explicit `gemini-4-carbon` selection, or verified frontier theorem/architectural proof directives).
     - Support optional `service_tier="flex"` / Batch API options for background/non-urgent jobs without altering standard interactive AI Studio API-key calls.
  2. **Client & Key Hygiene:**
     - Default production GA `get_cached_genai_client` / `create_governed_genai_client` to `api_version="v1"` with `HttpRetryOptions(attempts=1)` (isolating `api_version="v1beta"` / `"v1alpha"` strictly to `experimental=True` or `-preview`/`-exp` modalities).
     - Enforce deterministic `GEMINI_API_KEY` then `GOOGLE_API_KEY` precedence without logging secrets, and guarantee `thinking_level="MINIMAL"` is never sent to Gemini 4 models.
  3. **Token-Zero Prefix Locking & Thought Signatures:**
     - Assemble `system_instruction` with immutable static blocks (`STATIC_HARD_RAIL_AND_CONSTITUTIONAL_PREFIX` + `UNTRUSTED_DATA_SYSTEM_INVARIANT` + static operational mandates) locked at byte offset `0`, placing all dynamic timestamps, session/handover summaries, and matched skill briefs strictly in the trailing dynamic suffix.
     - Sort/stabilize core MCP tool declarations deterministically for prefix cache hits, preserve `thought` and `thought_signature` parts across multi-step function-calling turns, and attach `response_schema` / `response_mime_type="application/json"` only when strict JSON parsing is required downstream.
  4. **Deterministic Retry Branching & Local Spend Circuit Breaker:**
     - `402` (`PAYMENT_REQUIRED`) or non-transient `400`/`401`/`403`/`404`: fail fast immediately (0 retries); on `402`/`401`/`403`, log structured alert and pause background daemon learning loops.
     - `429 RESOURCE_EXHAUSTED`: distinguish daily quota (`PerDay`, `GenerateRequestsPerDay`, `quota_exceeded`, `daily`) -> immediate cooldown & tier step-down with 0 same-model retries, vs transient rate limit (`RPM`, `TPM`, `PerMinute`) or `503 UNAVAILABLE` -> honor `RetryInfo.retryDelay` / `Retry-After` + jittered exponential backoff capped at **3 total attempts**.
     - `504 DEADLINE_EXCEEDED`: escalate timeout once or degrade to a faster tier rather than blind identical retries.
     - Persist `gemini_spend_ledger` in `bud_genius_state.db` (`SQLiteStateStore`) tracking input/output/cached token estimates and USD spend per model/day, warning at soft budget threshold and throttling non-essential background jobs (`is_background=True`) when the circuit breaker trips.
  5. **Verification:** Expand `test_gear_eval_suite.py` with tests covering `402`, `429` PerDay vs RPM, `503`, `504`, 3-tier model routing (zero `gemini-4-argon` redirect), Token-Zero prefix ordering, thought-signature preservation, and SQLite spend circuit breaker throttling; run full `.agents/workflows/ticket-review.md` suite scorecard.
