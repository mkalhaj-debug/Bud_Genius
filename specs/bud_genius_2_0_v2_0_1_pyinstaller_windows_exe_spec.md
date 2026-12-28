# Specification: Bud_Genius 2.0 (`v2.0.1`) — PyInstaller Windows `.exe` Bundle (`PKG-01`..`PKG-04`)

## 1. Goal
Package **Bud_Genius 2.0 (`v2.0.1`)** into a standalone, double-click Windows x64 executable bundle (`dist/Bud_Genius/Bud_Genius.exe` and `dist/Bud_Genius_v2.0.1_Windows_x64.zip` + `.sha256`) using **PyInstaller** (`--onedir`, `--windowed`) so non-coders can launch the `pywebview` Edge WebView2 HTML5/CSS3/ES6 desktop shell without installing Python. All build and verification telemetry uses metric SI/IEC units (`MiB`, `ms`, `s`).

## 2. Non-Goals & Exclusions
- Zero edits to protected kernel files (`Bud_Genius_Engine/hard_rail_kernel.py`, `bud_genius_daemon.py`).
- Zero bundling of `.env`, `.db`, `.db-wal`, `.db-shm`, `.token`, `settings.json`, or personal runtime data.
- Zero Tkinter / CustomTkinter dependencies.

## 3. Hard-Rail Security & Invariant Impact
- **`DEF-01` Ceilings**: `Bud_Genius_Engine/Bud_Genius_Engine.py <= 650` lines, `Bud_Genius_Engine/adk_orchestrator.py <= 700` lines, root `Bud_Genius_Engine.py <= 130` lines, `bud_genius_ui.py <= 250` lines.
- **`DEF-02` Frozen Kernel Verification**: Both `Bud_Genius_Engine/hard_rail_kernel.py` and `bud_genius_daemon.py` are bundled verbatim inside `_MEIPASS` so `verify_kernel_integrity()` computes cryptographic SHA-256 and AST verification (`verified == True`) at frozen runtime.
- **`SEC-02` / `SEC-05` Zero-Leak Packaging**: `scripts/build_windows_exe.py` and `scripts/export_public_repo.py` exclude `build/` and `dist/` from source repo exports and scan the built `dist/Bud_Genius/` folder and `.zip` archive to guarantee `0` `.env`, `.db`, `.token`, or `AIza` secret strings.

## 4. Atomic Tickets & Acceptance Tests
- **`PKG-01`**: Frozen-runtime path resolution (`sys.frozen` + `sys._MEIPASS`) in `Bud_Genius_Engine/atomic_io.py` and `bud_genius_ui.py` (plus headless `--smoke-test` verification mode). Verified via `python -B scripts/run_batch_audit.py --no-content --files Bud_Genius_Engine/atomic_io.py bud_genius_ui.py`.
- **`PKG-02`**: Author `packaging/bud_genius.spec` (`--onedir`, `--windowed`, `assets/bud_genius.ico`, `datas`, `hiddenimports`, `excludes`) and `scripts/build_windows_exe.py` (runs PyInstaller, creates `dist/Bud_Genius_v2.0.1_Windows_x64.zip` and `.sha256`, and enforces zero-secret archive checks).
- **`PKG-03`**: Execute `python -B scripts/build_windows_exe.py`, verify `0` secret/database files or `AIza` tokens in `dist/`, report sizes in `MiB`, and execute `dist/Bud_Genius/Bud_Genius.exe --smoke-test` proving frozen `Bud_Genius_Engine` import, `ui_web/index.html` resolution, `102` tools / `102` skills, and `verify_kernel_integrity()["verified"] == True`.
- **`PKG-04`**: Add prominent **"Download for Windows (No Python Required)"** section near the top of `README.md` pointing to `https://github.com/mkalhaj-debug/Bud_Genius/releases/latest`, and verify `py_compile`, `scripts/run_drift_report.py --stdout`, and all 7 regression suites under `python -B -W error::ResourceWarning`.
