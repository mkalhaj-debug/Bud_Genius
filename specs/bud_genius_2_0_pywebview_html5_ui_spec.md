# Bud_Genius 2.0 • Lightweight `pywebview` HTML5/CSS3/ES6 Desktop Shell Specification

- **Spec Path**: `specs/bud_genius_2_0_pywebview_html5_ui_spec.md`
- **Status**: `APPROVED`
- **Governance Gate**: `.agents/rules/spec_driven_gate.md`, `.agents/workflows/egm-goldfish-review.md`, and `.agents/workflows/ticket-review.md`
- **Measurement Standard**: Metric SI / IEC units (`kg`, `km`, `°C`, `GB` / `GiB`, `MiB`, `ms`, `s`)

---

## 1. Approved Goal, Non-Goals & Hard-Rail Invariants

### Approved Goal
Replace the legacy Tkinter/CustomTkinter desktop UI completely with a lightweight **`pywebview` (Windows Edge WebView2) HTML5/CSS3/ES6** desktop shell (`ui_web/` + rewritten `bud_genius_ui.py`), with **zero Tkinter fallback**, **zero Node.js / npm / Electron / Tauri build toolchains**, strict local Content-Security-Policy (`CSP`), and asynchronous `UI_WORKER_POOL` bridge execution.

### Non-Negotiable Hard-Rail Invariants & Exclusions
1. **DEF-02 Protected Kernel Immutability**:
   - ZERO edits to `Bud_Genius_Engine/hard_rail_kernel.py` (`ee2b3af6c033f60a230129a09176e914ef9398cb94003b8c15bd4872338a94aa`) or `bud_genius_daemon.py` (`4b7cdd3865d9e3e8be1e7d2cbc2f2bf9679e6dad3d44dd426db183f6688554b8`).
2. **DEF-01 Ceilings & Registry Parity**:
   - Keep `Bud_Genius_Engine/Bud_Genius_Engine.py <= 700` lines, `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines, root `Bud_Genius_Engine.py <= 130` lines, `bud_genius_ui.py <= 250` lines, `100%` singleton parity, all `102` `MCP_BRIDGE` tools, and all `104` active skills intact.
3. **Zero Tkinter Fallback & Zero Heavy Runtimes**:
   - Remove all `tkinter` and `customtkinter` UI startup and import paths from `bud_genius_ui.py`, `main.py`, and `requirements.txt`.
   - Move legacy Tkinter-only UI modules (`_ui_layout_and_services.py`, `bud_genius_ui_dialogs.py`, `_ui_studio_dialogs.py`) into `%LOCALAPPDATA%\BudGenius\quarantine\legacy_tkinter_ui\`.
   - Zero Node.js, npm, Electron, or Rust/Tauri dependencies—pure Python + `pywebview` + self-contained local HTML5/CSS3/ES6 assets.
4. **Storage, Security & Cleanliness**:
   - Live SQLite WAL files remain strictly local (`0` `.db`/`.db-wal`/`.db-shm` files on Google Drive).
   - Strict local CSP (`default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:;`) with zero external CDN URLs.
   - `DEF-03` framing + `SEC-05` `scrub_sensitive_egress` on all bridge payloads, secret-safe settings inspection, `0` `ResourceWarning`s, `0` `DeprecationWarning`s, and `100%` pass rate across all 7 verification suites.

---

## 2. Atomic Ticket Breakdown (`W-01` .. `W-05`)

### Ticket `W-01` — Write Spec & Dependency Setup (`pywebview`)
- **Target Files**: `specs/bud_genius_2_0_pywebview_html5_ui_spec.md`, `requirements.txt`
- **Contract**:
  1. Persist this specification (`Status: APPROVED`).
  2. Replace `customtkinter` with `pywebview>=5.0` in `requirements.txt` and verify `import webview; print(webview.__version__)` succeeds in the active Python runtime.

### Ticket `W-02` — Python-to-WebView Hard-Rail API Bridge (`ui_web/bridge_api.py`)
- **Target Files**: `ui_web/__init__.py` (new), `ui_web/bridge_api.py` (new), `Bud_Genius_Engine/runtime_security_shields.py`
- **Contract**:
  1. Implement `BudGeniusWebBridge` exposing strictly scoped methods (`get_bootstrap_state`, `send_directive`, `poll_job`, `get_settings`, `save_settings`, `run_doctor`, `trigger_mobile_sync`, `pick_local_file`, `new_chat_session`) backed by `UI_WORKER_POOL`, `SEC-05` egress scrubbing, `SEC-02` secret-file path validation, and zero raw secret return values.
  2. Preserve pure-math `compute_responsive_layout_metrics` (`< 1,040 px` compact, `1,040–1,360 px` split, `> 1,360 px` wide) in `ui_web/bridge_api.py` and re-export on `bud_genius_ui.py`.
  3. Register `"bridge_api.py"` in `PROTECTED_SECURITY_MODULE_FILES` (and enforce write-locks on `ui_web/`).

### Ticket `W-03` — Self-Contained Dark-Mode HTML5/CSS3/ES6 Frontend (`ui_web/`)
- **Target Files**: `ui_web/index.html` (new), `ui_web/styles.css` (new), `ui_web/app.js` (new)
- **Contract**:
  1. Author zero-CDN HTML5/CSS3/ES6 assets with strict local CSP, WCAG 2.1 AA dark theme (`#131314` canvas, `#1E1F20` surfaces, `#8AB4F8` accent blue, `#81C995` healthy status), responsive breakpoints (`< 1,040 px`, `1,040–1,360 px`, `> 1,360 px`), collapsible sidebar, top status pill bar, XSS-safe Markdown/code/table chat renderer with copy buttons, `@filepath` composer attachment picker, and slide-over Settings & Diagnostics modal.
  2. Trigger asynchronous `get_bootstrap_state()` and `trigger_mobile_sync()` on `DOMContentLoaded` / `pywebviewready`, and pass `audit_code_and_a11y("ui_web/index.html")` with `0` empirical issues.

### Ticket `W-04` — Replace `bud_genius_ui.py` Entrypoint & Quarantine Legacy Tkinter Modules
- **Target Files**: `bud_genius_ui.py`, `main.py` (plus reversible quarantine of `_ui_layout_and_services.py`, `bud_genius_ui_dialogs.py`, `_ui_studio_dialogs.py`)
- **Contract**:
  1. Rewrite `bud_genius_ui.py` (`<= 250` lines, zero `tkinter` / `customtkinter` imports) as the `pywebview` Edge WebView2 desktop shell launcher (`1280 x 820`, `min_size=(760, 540)`, `background_color="#131314"`), shutting down `UI_WORKER_POOL` cleanly on close.
  2. Ensure `python main.py --ui` launches the `pywebview` HTML5 shell directly with zero Tkinter references.
  3. Move `_ui_layout_and_services.py`, `bud_genius_ui_dialogs.py`, and `_ui_studio_dialogs.py` into `%LOCALAPPDATA%\BudGenius\quarantine\legacy_tkinter_ui\` and align test module lists accordingly.

### Ticket `W-05` — Headless Bridge Unit Tests & Full 7-Suite Verification
- **Target Files**: `test_bud_genius_100_final_polish.py`
- **Contract**:
  1. Add headless unit tests verifying `BudGeniusWebBridge.get_bootstrap_state()`, secret-safe `get_settings()` / `save_settings()`, asynchronous `send_directive()` + `poll_job()`, zero `tkinter` / `customtkinter` imports in `bud_genius_ui.py`, and `0` static issues on `ui_web/index.html` via `audit_code_and_a11y`.
  2. Pass `python -B main.py --doctor`, `python -B scripts/run_drift_report.py --stdout`, `py_compile` across all active `.py` files, and all 7 regression suites under `python -B -W error::ResourceWarning` with `0` `ResourceWarning`s and `0` `DeprecationWarning`s.
