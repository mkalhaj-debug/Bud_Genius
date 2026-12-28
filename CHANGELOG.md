# Changelog

All notable changes to **Bud_Genius 2.0** are documented in this file using metric SI and IEC units (`kg`, `km`, `mm`, `°C`, `GB` / `GiB`, `MiB`, `ms`, `s`).

---

## [2.0.1] - 2026-12-28

### Added
- **Helium Fallback, Depth-0 Flash-Lite Default & One-Off Cache-Write Bypass (`model_router.py`, `gemini_cost_router.py`, `bud_genius_ui.py`):** Swapped `gemini-3.8-flash` (retired) to `gemini-helium` (`$0.075` / 1M cached-read rate) across all fallback pools and UI dropdowns, kept `gemini-3.5-flash-lite` (`$0.30 / $2.50`, zero cache-write penalty) as the depth-0 default, and disabled context caching on one-off file ingestions (`> 4,096` tokens, such as `subscriptions.csv` classifications and single-pass PDF audits) routed to Gemini 4 paid keys to avoid the `1.25×` cache-write fee.
- **Antigravity-Style Free-First Quota Maximizer & HITL Paid-APK Gate (`Bud_Genius_Engine/free_quota_governor.py`):** Enforced `$0.00` Free-First routing across unbilled `GEMINI_FREE_API_KEY` buckets (`gemini-3.5-flash-lite` -> `gemini-helium` -> `gemini-4-hydrogen`) and automatic `$0.00` local on-device Gemma (`Ollama` `gemma3:1b` with `12.0 s` cold-boot readiness and UI background warm-up), while isolating `GEMINI_PAID_API_KEY` (and legacy `GEMINI_API_KEY`) behind mandatory single-turn Human-in-the-Loop (HITL) approval (`Use Paid APK (This Turn Only)`, `Answer Free on Local Gemma ($0.00)`, `Stay Free (Cancel)`).
- **Continuous Integration & Governance Docs (`P-02`):** Added GitHub Actions workflow `.github/workflows/ci.yml` (cross-platform `ubuntu-latest` + `windows-latest` bytecode compilation, `DEF-02` SHA-256 kernel verification, spec-vs-code drift check, zero-leak public export check, and all 7 regression suites under `-W error::ResourceWarning`), `SECURITY.md`, and `CHANGELOG.md`.

### Changed
- **WebView2 Shell Parity & Markdown Polish (`ui_web/`):** Added live top-bar `Quota:` status pill, dual write-only `GEMINI_FREE_API_KEY` / `GEMINI_PAID_API_KEY` settings fields, optional `model_name` constructor override support across `BudGenius`, `/skills` and `/telos` quick-command dispatch, and recursive inline-code Markdown rendering inside bold/italic spans.
- **Legacy Symbol Retirement (`P-01`):** Removed legacy `insert_rich_markdown_into_tk_text` re-exports from root `Bud_Genius_Engine.py`, `Bud_Genius_Engine/__init__.py`, and `Bud_Genius_Engine/Bud_Genius_Engine.py`, and retired the duplicate `antigravity-argon-platform` skill alias in favor of canonical `antigravity-platform` (`102` `MCP_BRIDGE` tools and `102` externalized skills).

---

## [2.0.0-gear-certified] - 2026-12-25

### Added
- **Lightweight `pywebview` HTML5/CSS3/ES6 Desktop Shell (`W-01`..`W-05`):** Replaced the legacy `5,808`-line Tkinter/CustomTkinter UI with a `150`-line `pywebview` Windows Edge WebView2 launcher (`bud_genius_ui.py`), a Hard-Rail Python-to-JS bridge (`ui_web/bridge_api.py`), and zero-CDN dark-mode HTML5/CSS3/ES6 assets (`ui_web/index.html`, `ui_web/styles.css`, `ui_web/app.js`) under strict local CSP (`default-src 'self'; style-src 'self'; script-src 'self'`).
- **Google GEAR Architecture (`ADK` + `MCP` + `A2A`):**
  - Native upstream `google.adk` execution adapter (`BUD_ADK_MODE=adk`, default) with Antigravity-style switch to deterministic local Hard-Rail `"adk-runner"`.
  - Lazy `HardRailMCPBridge` (`MCP_BRIDGE`) serving `102` domain tools, skill `resources/list` + `resources/read`, and `5` cognitive framework `prompts/list` + `prompts/get` over stdio JSON-RPC 2.0 (`scripts/run_mcp_server.py`).
  - Standardized `A2ATaskRouter` (`/.well-known/agent.json` & `/a2a`) backed by local SQLite persistence and `ipaddress.ip_address` LAN/loopback validation.
- **Four-Tier Cost Governance & Tier-0 Local Ollama (`U-07`, `R-01`):** Added `$0.00` local Ollama background pre-routing (`try_execute_tier0_local_background`), pinned 3-tier Gemini cloud routing (`gemini-3.5-flash-lite`, `gemini-4-hydrogen`/`gemini-4-neon`, `gemini-4-carbon`), token-zero prefix locking, thought-signature preservation, deterministic single-layer retry branching, and a local SQLite spend circuit breaker.
- **Spec-Driven Governance & Release Tooling (`U-05`, `U-06`, `R-03`):** Added `.agents/rules/spec_driven_gate.md`, `.agents/workflows/egm-goldfish-review.md`, `scripts/run_batch_audit.py`, `scripts/run_drift_report.py`, `scripts/export_public_repo.py`, `README.md`, and MIT `LICENSE`.

### Security
- **Universal `DEF-03` & `SEC-01`..`SEC-08` Perimeter Hardening:** Implemented nonce-bound `<UNTRUSTED_DATA_PAYLOAD>` framing, Base64/obfuscated callback exfiltration quarantine, AST + runtime Python sandbox lockdowns, symlink-aware `54`-file security perimeter write-locks, IP-pinned SSRF/DNS-rebinding guards, `SEC-05` egress DLP scrubbing, and Rule 4 citation/invoice verification (`needs_human_review`).
- **Local WAL Isolation & `500.00 GiB` Drive Guard:** Isolated live SQLite WAL state strictly under `%LOCALAPPDATA%\BudGenius\data\` (`_ThreadSQLiteBucket` thread-safe connection lifecycle, `0` `ResourceWarning`s, `0` `.db-wal`/`.db-shm` files on Google Drive) with staged `VACUUM INTO` snapshots and conflict-safe standalone mobile JSON continuity envelopes.
