# Bud_Genius 2.0 (`v2.0.1`)

**Bud_Genius 2.0** is a Pure-Gemini, Hard-Rail-governed autonomous engineering and research workspace built on the **GEAR** architecture (**Google ADK** orchestration, **MCP** lazy tool/resource/prompt bridge, **A2A** JSON-RPC 2.0 task protocol, local **SQLite WAL** persistence, and a lightweight **`pywebview` Windows Edge WebView2 HTML5/CSS3/ES6** desktop shell).

All runtime telemetry, engineering calculations, storage quotas, and diagnostics use **metric SI and IEC units** (`kg`, `km`, `mm`, `°C`, `GB` / `GiB`, `MiB`, `ms`, `s`).

---

## Download for Windows (No Python Required)

Non-coders and Windows 10/11 users can run **Bud_Genius 2.0** immediately without installing Python:

👉 **[Download Latest Windows x64 Bundle (`Bud_Genius_v2.0.1_Windows_x64.zip`)](https://github.com/mkalhaj-debug/Bud_Genius/releases/latest)**

1. **Download `.zip`**: Open [GitHub Releases (`latest`)](https://github.com/mkalhaj-debug/Bud_Genius/releases/latest) and download **`Bud_Genius_v2.0.1_Windows_x64.zip`** (plus `.sha256` if you want to verify checksum integrity via `Get-FileHash .\Bud_Genius_v2.0.1_Windows_x64.zip -Algorithm SHA256`).
2. **Unzip**: Right-click the downloaded `.zip` archive and select **Extract All...** to any local folder (for example, `C:\Users\<You>\Desktop\Bud_Genius`).
3. **Double-click `Bud_Genius.exe`**: Open the extracted `Bud_Genius` folder, double-click **`Bud_Genius.exe`**, open **Settings** in the top-right drawer, and paste your free [Google AI Studio Gemini API key](https://aistudio.google.com/apikey) (or use `$0.00` local on-device Gemma via Ollama).

> **Windows SmartScreen Note:** Because `Bud_Genius.exe` is an open-source build without a paid Authenticode certificate, Windows Defender SmartScreen may display *"Windows protected your PC"* on first launch — click **More info** → **Run anyway** after verifying the release `.sha256` checksum.

---

## Quickstart

### 1. Prerequisites & Configuration
1. Install Python `3.11+` (verified on Python `3.14` on Windows 11 with Microsoft Edge WebView2 Runtime).
2. Install dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` (or configure via the UI **Settings & Diagnostics** drawer). Bud_Genius runs **Free-First (`$0.00`)** out of the box using an unbilled `GEMINI_FREE_API_KEY` and/or local on-device Gemma (`Ollama` `gemma3:1b`), while locking any `GEMINI_PAID_API_KEY` behind single-turn Human-in-the-Loop (HITL) approval:
   ```powershell
   Copy-Item .env.example .env
   ```

### 2. Core Entrypoints
```powershell
# Launch the lightweight pywebview (Edge WebView2) HTML5/CSS3/ES6 Desktop Shell
python main.py --ui

# Run the non-interactive Capability, ADK Mode & Hard-Rail Kernel Doctor (--json optional)
python main.py --doctor

# Execute a single CLI directive
python main.py "Deconstruct orbital radiative cooling from first principles"

# Run the read-only Spec-vs-Code Drift Governance Reporter
python -B scripts/run_drift_report.py --stdout

# Launch the stdio JSON-RPC 2.0 MCP Server (102 tools, 102 skill resources, 5 prompts)
python -B scripts/run_mcp_server.py

# Run a read-only zero-leak public repository export audit
python -B scripts/export_public_repo.py --dry-run
```

---

## Architecture & Runtime Modes

| Subsystem | Module(s) | Responsibility & Ceiling |
| :--- | :--- | :--- |
| **Light Brain** | `Bud_Genius_Engine/Bud_Genius_Engine.py`, `Bud_Genius_Engine.py` | Lean `<= 650`-line orchestrator (`<= 700` hard ceiling) + `<= 130`-line PEP 562 root shim with 100% singleton parity (`DEF-01`). |
| **ADK Orchestrator** | `Bud_Genius_Engine/adk_orchestrator.py`, `_adk_native_runtime.py` | Sequential & parallel multi-agent execution (`<= 700` lines) supporting native upstream `google.adk` (`BUD_ADK_MODE=adk`, default) and local Hard-Rail fallback (`BUD_ADK_MODE=adk-runner`). |
| **Hard-Rail MCP Bridge** | `Bud_Genius_Engine/mcp_bridge.py`, `tools/tools_manifest.json` | Zero-eager registration of `102` domain tools across `tools/*.py`, `102` externalized Markdown skills (`skills/`), and `5` cognitive framework prompts. |
| **Free-First & Cost Router** | `Bud_Genius_Engine/free_quota_governor.py`, `gemini_cost_router.py` | Depth-0 `gemini-3.5-flash-lite` default (`$0.30 / $2.50`, zero cache-write penalty), `gemini-helium` (`$0.075` cached-read rate) fallback chain, one-off `> 4,096`-token file ingestion cache bypass on Gemini 4 paid keys (avoiding the `1.25×` write fee), `$0.00` local `Ollama` `gemma3:1b` auto-use, single-turn HITL gate before `GEMINI_PAID_API_KEY`, and local SQLite spend circuit breaker. |
| **Desktop WebView2 Shell** | `bud_genius_ui.py`, `ui_web/` | Self-contained dark-mode HTML5/CSS3/ES6 frontend (`style-src 'self'; script-src 'self'`, zero external CDNs, zero Tkinter, zero Node/Electron/Tauri) over asynchronous `UI_WORKER_POOL`. |
| **Local WAL & 500.00 GiB Drive Guard** | `Bud_Genius_Engine/sqlite_state_store.py`, `storage_partition_guard.py`, `unified_ecosystem_sync.py` | Local-only SQLite WAL (`%LOCALAPPDATA%\BudGenius\data\bud_genius_state.db`), staged `VACUUM INTO` cold snapshots, and atomic JSON mobile continuity envelopes (`0` `.db-wal`/`.db-shm` files on Google Drive). |

---

## Non-Negotiable Hard-Rail Invariants

- **`DEF-01` Light-Brain & Pure-Gemini Gate:** Zero third-party non-Google cloud LLM SDKs (`0` OpenAI/Anthropic imports); 100% singleton parity across package and root imports.
- **`DEF-02` Immutable Protected Kernel:** `Bud_Genius_Engine/hard_rail_kernel.py` and `bud_genius_daemon.py` are sealed via cryptographic SHA-256 and AST verification (`verify_kernel_integrity()`).
- **`DEF-03` Universal Untrusted Data Framing:** All user prompts, web results, emails, files, A2A tasks, and tool outputs are normalized and wrapped inside nonce-bound `<UNTRUSTED_DATA_PAYLOAD frame_id="DEF03-..." executable="false">` delimiters.
- **`SEC-01`..`SEC-08` Perimeter Shields:** AST + runtime Python sandbox guards, symlink-aware secret/module write-locks (`54` protected files + `Bud_Genius_Engine/`, `tools/`, `ui_web/`), IP-pinned SSRF/DNS-rebinding protection, `SEC-05` DLP egress scrubbing, and cross-step taint tracking.
- **Rule 4 Evidence Grounding & Human Review:** Research citations and structured extractions (such as invoices) are cross-checked via `Bud_Genius_Engine/evidence_verifier.py`; uncertain or inconsistent extractions route to `needs_human_review` with `[HUMAN_REVIEW_REQUIRED]`.

---

## Environment Variables

See `.env.example` for all supported variables:
- `GEMINI_FREE_API_KEY` — Optional unbilled Google AI Studio Free-Tier API key (`$0.00` automatic multi-bucket cascade; when omitted, Bud_Genius auto-routes free turns to local on-device Gemma via `Ollama`).
- `GEMINI_PAID_API_KEY` (and legacy `GEMINI_API_KEY`) — Paid Gemini API key (stored owner-only, never echoed by UI/API bridges, and strictly locked behind single-turn HITL approval before any billed spillover).
- `BUD_ADK_MODE` — `"adk"` (default; binds upstream `google.adk` when installed with automatic safe fallback) or `"adk-runner"` (built-in deterministic Hard-Rail runner).
- `BUD_TIER0_LOCAL_BACKGROUND` — `"1"` (default) routes non-tool, non-grounded background tasks to local Ollama (`127.0.0.1:11434`) before Tier-1 cloud fallback.
- `BUD_APPDATA_DIR`, `BUD_TOOL_OUTPUT_DIR`, `BUD_GDRIVE_PARTITION_DIR`, `BUD_SQLITE_DB_PATH` — optional local runtime and `500.00 GiB` snapshot partition overrides.

---

## Verification Suites

Run all 7 verification suites with strict `ResourceWarning` enforcement:

```powershell
python -B -W error::ResourceWarning test_gear_eval_suite.py
python -B -W error::ResourceWarning test_bud_genius_100_final_polish.py
python -B -W error::ResourceWarning test_final_100_polish.py
python -B -W error::ResourceWarning test_sqlite_500gb_partition.py
python -B -W error::ResourceWarning test_herdr_bridge.py
python -B -W error::ResourceWarning test_lifeos_cherrypick.py
python -B -W error::ResourceWarning test_langgraph_agent.py
```

---

## License

Released under the [MIT License](LICENSE).
