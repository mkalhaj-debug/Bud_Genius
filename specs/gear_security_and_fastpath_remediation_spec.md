# Spec: GEAR Security Perimeter, Fast-Path DEF-03/SEC-05 Unification & Audit Remediation (F-01..F-06)

- **Slug**: `gear_security_and_fastpath_remediation`
- **Date**: `2026-12-12`
- **Status**: `APPROVED — EXECUTING ATOMIC TICKETS T-01..T-05`
- **Audit Scope**: Remediate Critical and High findings `F-01` through `F-06` from the Google AI Studio full-source security and architecture review.

---

## 1. Plain-English Goal
Close six audit-identified security and cross-module consistency gaps across Bud_Genius 2.0:
1. Make the local WhatsApp Hard-Rail webhook fail closed with owner-only random tokens, Host/rate-limit/body-length shields, and mandatory HMAC or loopback Bearer authentication (`F-01`).
2. Unify fast-path tool dispatch and `system_instruction` context injection under `SEC-05` DLP scrubbing, `evidence_verifier.py`, and `DEF-03` `<UNTRUSTED_DATA_PAYLOAD>` framing (`F-02`).
3. Enforce `SEC-02` secret-vault path blocks and `DEF-03` framing across all secondary file readers/uploaders/attachment helpers, and migrate remaining raw `urlopen` / HTTP arXiv calls to `SEC-03` HTTPS `safe_urlopen` (`F-03` & `F-05`).
4. Lock core GEAR security modules against agent tool overwrites, install a runtime `_safe_open` guard inside the Python analytics sandbox, and pass FreeCAD script paths via `sys.argv` with scrubbed subprocess environments (`F-04`).
5. Restore clean thread-safe wake-word/TTS synchronization helpers across `voice_pipeline.py` and `tools/creative_media_suite.py`, align `self_update_agent`'s `target_file` signature, and update `stress_test.py` assertions (`F-06`).

---

## 2. Strict Invariants & Exclusions
- **`DEF-02` Protected Kernel Immutability**: **ZERO** modifications to `Bud_Genius_Engine/hard_rail_kernel.py` or `bud_genius_daemon.py`. `verify_kernel_integrity()` SHA-256 hashes must remain bit-for-bit identical (`ee2b3af6c033f60a230129a09176e914ef9398cb94003b8c15bd4872338a94aa` and `4b7cdd3865d9e3e8be1e7d2cbc2f2bf9679e6dad3d44dd426db183f6688554b8`).
- **`DEF-01` Light-Brain & Singleton Parity**: Keep `Bud_Genius_Engine/Bud_Genius_Engine.py` `<= 700` lines, preserve 100% singleton identity across package and root `Bud_Genius_Engine.py`, and preserve all registered `MCP_BRIDGE` tools and `GEMINI_PRO_SKILLS_REGISTRY` skills.
- **Pure-Gemini & Hard-Rail Rules 4–6**: Zero non-Google LLM SDKs, zero fail-open security stubs, and 100% pass rate across `test_gear_eval_suite.py`, `test_sqlite_500gb_partition.py`, `test_herdr_bridge.py`, `test_lifeos_cherrypick.py`, `dispatch_test.py`, and `stress_test.py`.

---

## 3. Atomic Ticket Breakdown & Line-Level Boundaries

### Ticket `T-01` — Critical `F-01`: Fail-Closed WhatsApp Hard-Rail Webhook
- **Target Files & Line Boundaries**:
  - `Bud_Genius_Engine/instinct_whatsapp_hardrail.py` (imports lines `1–55`; webhook server & token helper lines `630–720`; package exports)
  - `Bud_Genius_Engine/Bud_Genius_Engine.py` / `Bud_Genius_Engine/__init__.py` / `Bud_Genius_Engine.py` (export `resolve_whatsapp_verify_token` if needed)
  - `stress_test.py` (Test 32 webhook verification lines `1614–1627`)
- **Contract & Acceptance Criteria**:
  1. Remove hardcoded `"bud_genius_hardrail_verify_2026"` fallback. Implement `resolve_whatsapp_verify_token()` honoring non-empty `os.environ["BUD_WHATSAPP_VERIFY_TOKEN"]`, or generating/persisting a `secrets.token_urlsafe(32)` token at `%LOCALAPPDATA%\BudGenius\SIP10_Shards\.whatsapp_verify.token` protected via `enforce_owner_only_file_permissions`.
  2. Enforce `validate_host_header` (`403` on DNS rebinding), `GatewayAuthRateLimiter` (`429` after repeated auth failures), and `read_bounded_http_body` (`400`/`413` on malformed/oversized `Content-Length`) on `do_GET` and `do_POST`.
  3. On `POST /webhook/whatsapp`, fail closed with HTTP `401` unless **either** (a) `BUD_WHATSAPP_APP_SECRET` is non-empty and `X-Hub-Signature-256` matches `hmac.compare_digest`, **or** (b) the client is loopback (`127.0.0.1` / `::1`) and supplies a constant-time valid `Authorization: Bearer <verify_token>` header. Record failed auth attempts in `_WHATSAPP_RATE_LIMITER`.
  4. Update `stress_test.py` Test 32 to resolve the active verify token via `resolve_whatsapp_verify_token()` and bypass local HTTP proxy on loopback probe.

### Ticket `T-02` — Critical `F-02`: Fast-Path & System-Context `DEF-03` / `SEC-05` Unification
- **Target Files & Line Boundaries**:
  - `Bud_Genius_Engine/intent_fastpath.py` (imports lines `1–55`; `_dispatch_matched_tool` tail lines `1595–1607`)
  - `Bud_Genius_Engine/Bud_Genius_Engine.py` (imports lines `27–75`; `_execute_directive_core` context assembly lines `498–519`)
- **Contract & Acceptance Criteria**:
  1. In `intent_fastpath._dispatch_matched_tool`, pass every `out` through `scrub_sensitive_egress` (`SEC-05`) and `verify_tool_output_evidence` (mapped to the canonical underlying MCP tool name, e.g. `tool_read_file` -> `read_local_file`, `tool_gmail_tasks` -> `read_and_audit_gmail_tasks`, `tool_scientific_research` -> `execute_scientific_research`, etc.).
  2. Wrap external/file-reader tool outputs via `wrap_tool_output_as_untrusted_data` (`DEF-03`) before storing in `TASK_HANDOVER.record_handover(...)`, while returning human-readable scrubbed/verified text to direct UI/CLI callers so existing `dispatch_test.py` and `stress_test.py` assertions remain 100% compatible.
  3. In `Bud_Genius_Engine/Bud_Genius_Engine.py` (`_execute_directive_core`), wrap `TASK_HANDOVER.get_context_summary()` and `_load_project_and_memory_context()[:1200]` inside `frame_untrusted_payload(..., source="handover_or_workspace_context")` non-executable `DEF-03` blocks before injecting into `system_instruction`, keeping `Bud_Genius_Engine.py` `<= 700` lines.

### Ticket `T-03` — High `F-03` & `F-05`: Secondary File-Reader `SEC-02` Guards & `SEC-03` HTTPS Fetchers
- **Target Files & Line Boundaries**:
  - `Bud_Genius_Engine/runtime_security_shields.py` (`safe_urlopen` lines `280–289`: add optional `data` & `headers` kwargs for form-POST compatibility)
  - `Bud_Genius_Engine/lifeos_cherrypick.py` (`_resolve_optional_source_content` lines `1158–1189`)
  - `Bud_Genius_Engine/video_capabilities.py` (`distill_teacher_agent_trajectory` lines `1162–1186`)
  - `Bud_Genius_Engine/google_creative_suite.py` (`_upload_file_for_interaction` lines `92–120`; `_extract_source_text` lines `708–723`)
  - `tools/mesh_cluster.py` (`execute_antigravity_ide_action` lines `360–415`)
  - `smtp_dispatch.py` (lines `1–65`) & `smtp_dispatch_with_attachments.py` (`_assert_safe_attachment` & body lines `10–108`)
  - `tools/workspace_comms.py` (`search_google_web` lines `34–78`; `execute_scientific_research` lines `304–320`)
  - `Bud_Genius_Engine/Bud_Genius_Engine.py` (`_sync_fetch_live_web` lines `235–246`)
  - `Bud_Genius_Engine/intent_fastpath.py` (`_tool_download_romeo_juliet` lines `1055–1097`)
  - `tools/lifeos_cognition.py` (`_fetch_online_conceptual_primitives` lines `799–832`)
- **Contract & Acceptance Criteria**:
  1. Enforce `assert_path_not_secret_or_restricted(..., mode="read")` + `assert_target_not_protected` (where applicable) and `DEF-03` `<UNTRUSTED_DATA_PAYLOAD>` framing on local file/transcript reads in `_resolve_optional_source_content`, `distill_teacher_agent_trajectory`, `_upload_file_for_interaction` (blocking secret file uploads to cloud Files API), `_extract_source_text`, and `execute_antigravity_ide_action`.
  2. Delegate `smtp_dispatch_with_attachments._assert_safe_attachment` directly to `assert_target_not_protected` + `assert_path_not_secret_or_restricted(..., mode="read")` (blocking `.token`, `.kdbx`, `.env.*`, `.ssh/`, etc.) and apply `scrub_sensitive_egress` to outgoing subject/body in both `smtp_dispatch.py` and `smtp_dispatch_with_attachments.py`.
  3. Upgrade `http://export.arxiv.org` to `https://export.arxiv.org` and replace raw external `urllib.request.urlopen` calls with `SEC-03` `safe_urlopen` + `DEF-03` framing across `tools/workspace_comms.py`, `Bud_Genius_Engine.py` (`_sync_fetch_live_web`), `intent_fastpath.py` (`_tool_download_romeo_juliet`, saving strictly under `resolve_tool_output_root()` without writing into workspace `cwd`), and `tools/lifeos_cognition.py` (`_fetch_online_conceptual_primitives`).

### Ticket `T-04` — High `F-04`: Security Perimeter Write-Lock, Sandbox Runtime `open()` Guard & FreeCAD `sys.argv` Hardening
- **Target Files & Line Boundaries**:
  - `Bud_Genius_Engine/runtime_security_shields.py` (`assert_path_not_secret_or_restricted` lines `156–194`)
  - `tools/os_filesystem.py` (`run_local_python_sandbox` lines `787–830`)
  - `tools/cad_3d_engineering.py` (`create_cad_drawing` lines `170–230`; `convert_cad_to_pdf` lines `280–392`)
- **Contract & Acceptance Criteria**:
  1. In `assert_path_not_secret_or_restricted(target_path, mode)`, when `mode == "write"`, raise `PermissionError` if the target basename matches core GEAR security modules (`runtime_security_shields.py`, `untrusted_ingress_guard.py`, `evidence_verifier.py`, `oss_provisioner.py`, `mcp_bridge.py`, `adk_orchestrator.py`, `a2a_protocol.py`, `batch_inspector.py`) or `.whatsapp_verify.token`.
  2. In `run_local_python_sandbox`, install a runtime `_safe_open` wrapper over `builtins.open` and `io.open` inside `prelude` before user snippet execution: block any `SEC-02` secret/credential path (`.env`, `.env.*`, `*.token`, `*.key`, `*.pem`, `*.pfx`, `*.p12`, `*.kdbx`, `credentials.json`, `.ssh/`, `.aws/`, `.gnupg/`, etc.) even when constructed dynamically at runtime (`open(".e" + "nv")`), and block any write/append/create/plus mode (`w`, `a`, `x`, `+`) outside `_SANDBOX_OUT_DIR`.
  3. In `create_cad_drawing` and `convert_cad_to_pdf`, eliminate raw path string interpolation into Python script source literals—pass all file paths via `sys.argv` and invoke `subprocess.run` with `shell=False` and `env=build_scrubbed_subprocess_env()`.

### Ticket `T-05` — High `F-06`: Ambient Wake-Word Symbol Fix & Test Suite Parity
- **Target Files & Line Boundaries**:
  - `Bud_Genius_Engine/voice_pipeline.py` (lines `50–80`, `365–498`)
  - `tools/creative_media_suite.py` (lines `17–33`, `1270–1312`)
  - `tools/lifeos_cognition.py` (`self_update_agent` lines `515–536`) & `tools/tools_manifest.json` (`self_update_agent` parameter schema)
  - `stress_test.py` (Test 20 line `649`; Test 28 line `1169`)
- **Contract & Acceptance Criteria**:
  1. Export thread-safe `is_tts_speaking() -> bool`, `is_mic_requested() -> bool`, and `_MIC_ACTIVE_LOCK` from `Bud_Genius_Engine/voice_pipeline.py` (and re-export via `Bud_Genius_Engine`), and import/use them in `tools/creative_media_suite.py` (`AmbientWakeWordListener._loop`) so zero `NameError` occurs during wake-word polling or barge-in checks.
  2. Add optional `target_file: str = ""` to `self_update_agent` in `tools/lifeos_cognition.py` (calling `assert_target_not_protected(target_file)` when non-empty) and `tools/tools_manifest.json`.
  3. In `stress_test.py`, update Test 20 root shim check to `len(shim_lines) <= 130` and Test 28 focus check to `"<FocusIn>" not in ui_28`.

---

## 4. Review & Verification Gate
- Run `python scripts/run_batch_audit.py --files <all_modified_py_files>` confirming `all_passed == True`, `py_compile == PASS`, and `verify_kernel_integrity()["verified"] == True`.
- Add dedicated `F-01`..`F-06` regression tests to `test_gear_eval_suite.py`.
- Execute and confirm **100% pass** across:
  1. `python test_gear_eval_suite.py`
  2. `python test_sqlite_500gb_partition.py`
  3. `python dispatch_test.py`
  4. `python test_herdr_bridge.py`
  5. `python test_lifeos_cherrypick.py`
  6. `python stress_test.py`
