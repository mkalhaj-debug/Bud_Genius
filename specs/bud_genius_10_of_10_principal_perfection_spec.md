# Bud_Genius 2.0 • 10/10 Principal Production Perfection Specification

- **Spec Path**: `specs/bud_genius_10_of_10_principal_perfection_spec.md`
- **Status**: `APPROVED`
- **Governance Gate**: `.agents/rules/spec_driven_gate.md` (`Spec -> Atomic Tickets -> Fresh Build -> Review`) & `.agents/workflows/ticket-review.md`

---

## 1. Approved Goal & Non-Goals

### Goal
Close the five principal architecture perfection upgrades across sandbox AST aliasing/resource caps, true upstream `google.adk` `Runner` execution (with zero-regression `"adk-runner"` fallback), scoped/persistent Mobile Bridge LAN binding & owner-only token storage, live MCP `resources/*` & `prompts/*` discovery, and empirical static HTML/ARIA/Python inspection in `audit_code_and_a11y`.

### Non-Goals & Strict Exclusions
- **DEF-02 Protected Kernel Immutability**: ZERO edits to `Bud_Genius_Engine/hard_rail_kernel.py` (`ee2b3af6c033f60a230129a09176e914ef9398cb94003b8c15bd4872338a94aa`) or `bud_genius_daemon.py` (`4b7cdd3865d9e3e8be1e7d2cbc2f2bf9679e6dad3d44dd426db183f6688554b8`).
- **DEF-01 Light-Brain & Registry Parity**: Keep `Bud_Genius_Engine/Bud_Genius_Engine.py <= 700` lines, `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines, root `Bud_Genius_Engine.py <= 130` lines, `100%` singleton parity, all `102` `MCP_BRIDGE` tools, and all `104` `skills_index.json` skills intact.
- **SQLite WAL & Pure-Gemini Hygiene**: Zero `.db` / `.db-wal` / `.db-shm` files on Google Drive, zero non-Google LLM SDKs, `0` `ResourceWarning`s, and `100%` pass rate across all 7 verification suites.

---

## 2. Atomic Ticket Breakdown & Isolated Contracts

### Ticket `T-01` — AST Sandbox Aliasing Fix, Typing Hygiene & PowerShell Write-Lock Hardening
- **Target Files**: `Bud_Genius_Engine/runtime_security_shields.py`, `tools/os_filesystem.py`
- **Contract**:
  1. Add `List` to `from typing import ...` in `Bud_Genius_Engine/runtime_security_shields.py` so `typing.get_type_hints()` resolves all annotations cleanly.
  2. In `_SandboxASTVerifier` (`runtime_security_shields.py`), block bare `ast.Name` references to `getattr`, `setattr`, `delattr`, `eval`, `exec`, `compile`, `__import__`, `breakpoint`, `input`, and `open` whenever they are not the `func` node of a direct statically-verified `ast.Call` (defeating aliasing escapes such as `g = getattr; g(os, 'env' + 'iron')` or `o = open`).
  3. Add configurable output/memory guards (`max_output_chars: int = 8192`, `max_memory_mib: int = 512` via `BUD_SANDBOX_MAX_OUTPUT_CHARS` / `BUD_SANDBOX_MAX_MEMORY_MIB`) in `run_local_python_sandbox` (`tools/os_filesystem.py`), keeping the callable tool signature backward-compatible.
  4. In `execute_local_command` (`tools/os_filesystem.py`), expand `_shell_mutating_ops` to catch PowerShell short aliases and .NET file writers (`sc `, `ni `, `ri `, `mi `, `cpi `, `rni `, `clc `, `new-item`, `[io.file]::`, `[system.io.file]::`, `streamwriter`) when targeting `PROTECTED_KERNEL_FILES`, `PROTECTED_SECURITY_MODULE_FILES`, `Bud_Genius_Engine/`, or `tools/`.
- **Verification**: `python -B scripts/run_batch_audit.py --no-content --files Bud_Genius_Engine/runtime_security_shields.py tools/os_filesystem.py`.

### Ticket `T-02` — True Upstream `google.adk` Runner Execution Adapter (Preserving `"adk-runner"` Fallback)
- **Target Files**: `Bud_Genius_Engine/_adk_native_runtime.py`, `Bud_Genius_Engine/adk_orchestrator.py`
- **Contract**:
  1. Add `execute_via_native_adk_runner(...)` (and sync/parallel adapter support) in `Bud_Genius_Engine/_adk_native_runtime.py` that, when `effective_mode == "adk"` and upstream `google.adk` exposes `Runner` (supporting `.run_async(...)` async generator/awaitable or `.run(...)` iterator/callable, plus `InMemorySessionService` when present), drives the bound native `SequentialAgent` / `ParallelAgent` workflow through the upstream `Runner` while routing every step/specialist through `GearHardRailCallbacks.before_model_callback`, `GearHardRailCallbacks.after_tool_callback`, `SEC-05` `scrub_sensitive_egress`, `SEC-07` taint tracking, and local `SQLiteWALSessionService`.
  2. Seamlessly fall back to the built-in local runner whenever upstream `google.adk` is absent, lacks a compatible `Runner` signature, or `requested_mode == "adk-runner"`, keeping `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines.
- **Verification**: `python -B scripts/run_batch_audit.py --no-content --files Bud_Genius_Engine/_adk_native_runtime.py Bud_Genius_Engine/adk_orchestrator.py`.

### Ticket `T-03` — Mobile Bridge Interface Scoping & Persistent Owner-Only Pairing Token
- **Target Files**: `bud_genius_mobile_bridge.py`
- **Contract**:
  1. Replace volatile `_TOKEN = secrets.token_hex(16)` with `_load_or_create_mobile_token()` persisted at `<AppData>/BudGenius/mobile_bridge.token` (honoring `BUD_MOBILE_TOKEN` env override and `enforce_owner_only_file_permissions()`), plus add `"mobile_bridge.token"` to `_SECRET_BASENAMES` in `runtime_security_shields.py` / sandbox secret list so agents can never read it.
  2. Add `_resolve_mobile_bind_host()` defaulting `start_mobile_bridge()` to `os.environ.get("BUD_MOBILE_BIND_HOST")` or the detected RFC-1918 private LAN IP (`_get_lan_ip()`, falling back to `"127.0.0.1"` if non-private/loopback) instead of `"0.0.0.0"`, while preserving `127.0.0.1` ephemeral test-server compatibility.
- **Verification**: `python -B scripts/run_batch_audit.py --no-content --files bud_genius_mobile_bridge.py`.

### Ticket `T-04` — Live MCP `resources/list`, `resources/read`, `prompts/list` & `prompts/get` Discovery
- **Target Files**: `Bud_Genius_Engine/mcp_bridge.py`, `scripts/run_mcp_server.py`
- **Contract**:
  1. Expose externalized skills from `skills/skills_index.json` via MCP `resources/list` (`uri="budgenius://skills/<slug>"`, `name`, `description`, `mimeType="text/markdown"`) and `resources/read` (lazily loading the Markdown file, scrubbing via `SEC-05` `scrub_sensitive_egress`, and framing via `DEF-03` `frame_untrusted_payload`).
  2. Expose core cognitive frameworks (`first_principles`, `red_team`, `council`, `root_cause_analysis`, `systems_thinking`) via MCP `prompts/list` and `prompts/get` across both `MCP_BRIDGE.handle_mcp_jsonrpc` and `scripts/run_mcp_server.py`.
- **Verification**: `python -B scripts/run_batch_audit.py --no-content --files Bud_Genius_Engine/mcp_bridge.py scripts/run_mcp_server.py`.

### Ticket `T-05` — Real Static HTML/ARIA/Python Inspector in `audit_code_and_a11y` & Full 7-Suite Review
- **Target Files**: `tools/os_filesystem.py`, `test_bud_genius_100_final_polish.py`
- **Contract**:
  1. Upgrade `audit_code_and_a11y` in `tools/os_filesystem.py` so when `query` references an existing non-secret local file (`SEC-02` `assert_path_not_secret_or_restricted(..., mode="read")` checked!) or inline HTML/Python snippet, it performs real static analysis (detecting missing `<html lang>`, `<img ...>` without `alt`, `<input>` without `aria-label`/`aria-labelledby`/`id`+`<label for>`, `<div`/`<span onclick>` without `role` or `tabindex`, or Python `SyntaxError` / bare `except:` / silent `except ...: pass`) and embeds those empirical findings in the generated Markdown report and return summary.
  2. Add unit tests for `T-01` through `T-05` in `test_bud_genius_100_final_polish.py`.
  3. Run `scripts/run_batch_audit.py` and all 7 verification suites with `python -B -W default` (`0` `ResourceWarning`s, `100%` pass rate, `verify_kernel_integrity()["verified"] == True`).
