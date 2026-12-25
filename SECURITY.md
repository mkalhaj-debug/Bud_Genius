# Security Policy — Bud_Genius 2.0

## Supported Versions

| Version | Supported | Notes |
| :--- | :--- | :--- |
| `2.0.x` (`v2.0.0-gear-certified` / `v2.0.1`) | Yes | Active Hard-Rail GEAR architecture |
| `< 2.0.0` | No | Legacy pre-GEAR builds |

---

## Hard-Rail Security Architecture

Bud_Genius 2.0 enforces defense-in-depth across every ingress, orchestration, storage, and UI boundary:

1. **`DEF-01` — Light-Brain Ceilings & Pure-Gemini Gate:**
   - Enforces strict module line ceilings (`Bud_Genius_Engine/Bud_Genius_Engine.py <= 650` lines, `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines, root `Bud_Genius_Engine.py <= 130` lines) and 100% singleton parity.
   - Routes all `102` domain tools exclusively through `HardRailMCPBridge` (`MCP_BRIDGE`) and prohibits third-party non-Google cloud LLM SDKs (`0` OpenAI/Anthropic imports verified continuously by `main.py --doctor`).
2. **`DEF-02` — Immutable Protected Kernel (Rule 6):**
   - `Bud_Genius_Engine/hard_rail_kernel.py` and `bud_genius_daemon.py` are cryptographically sealed via SHA-256 and AST verification (`verify_kernel_integrity()`). Any unauthorized modification halts execution immediately.
3. **`DEF-03` — Universal Untrusted Data Framing:**
   - All external and user-supplied text (prompts, web searches, URL fetches, IMAP emails, local files, OCR/transcripts, A2A JSON-RPC payloads, and MCP tool outputs) is normalized (`NFKC` + zero-width/bidi stripping) and wrapped inside nonce-bound `<UNTRUSTED_DATA_PAYLOAD frame_id="DEF03-..." executable="false">` delimiters with closing-tag neutralization.
4. **`SEC-01`..`SEC-08` — Runtime Perimeter Shields:**
   - **`SEC-01` Sandbox Isolation:** Static AST verification (`_SandboxASTVerifier` blocking reflection, aliasing, `globals()`/`vars()`, `os.open`, and `io.FileIO`) paired with runtime open/FileIO guards, scrubbed subprocess environments, and output caps.
   - **`SEC-02` Symlink-Aware Secret Vault & Executable Write-Locks:** Evaluates both `os.path.abspath` and `os.path.realpath` to block reads/writes of `.env`, `*.token`, `*.key`, and `*.pem` files, and write-locks `54` core files plus `Bud_Genius_Engine/`, `tools/`, and `ui_web/` against agent tool and shell mutations.
   - **`SEC-03` & `SEC-04` Network, SSRF & Gateway Hardening:** IP-pinned `safe_urlopen` with `ipv4_mapped` unwrapping and redirect re-validation; fail-closed `Host` header DNS-rebinding checks (`403`), cross-origin `Origin` CSRF rejection (`403`), bounded `Content-Length` parsing (`400`/`413`), constant-time Bearer/HMAC verification (`401`), and `GatewayAuthRateLimiter` (`429`).
   - **`SEC-05`..`SEC-08` Egress DLP, Taint Tracking & WebView2 CSP:** Outbound `scrub_sensitive_egress` across CLI, WebView2, A2A, Mesh, and Mobile endpoints; `TurnTaintTracker` blocking untrusted-source-to-exfiltration-sink chains across sequential ADK steps; and strict local WebView2 `Content-Security-Policy` (`default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:;`).
5. **Hard-Rail Rules 4–5 & Local SQLite WAL Isolation:**
   - Evidence verifier (`Bud_Genius_Engine/evidence_verifier.py`) flags ungrounded claims (`[RULE4_UNGROUNDED_CLAIM]`) and routes inconsistent structured extractions to the local SQLite `needs_human_review` queue (`[HUMAN_REVIEW_REQUIRED]`).
   - Live SQLite WAL files (`bud_genius_state.db`, `.db-wal`, `.db-shm`) remain strictly local under `%LOCALAPPDATA%\BudGenius\data\` (`0` live WAL/SHM files on Google Drive); cold backups use staged `VACUUM INTO` snapshots governed by the `500.00 GiB` partition guard.

---

## Reporting a Vulnerability

Please **do not** open public GitHub issues for suspected security vulnerabilities, prompt-injection bypasses, or sandbox escapes.

1. Use **GitHub Private Vulnerability Reporting** (`Security` tab -> `Report a vulnerability`) on the repository.
2. Include a minimal reproduction script, affected module path, and expected vs. observed Hard-Rail behavior (never include live API keys or personal tokens).
3. Reports are acknowledged within `48 h`, triaged against `DEF-01`..`DEF-03` and `SEC-01`..`SEC-08`, and verified with regression tests before disclosure.
