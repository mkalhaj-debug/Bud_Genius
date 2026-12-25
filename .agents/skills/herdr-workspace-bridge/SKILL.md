---
name: herdr-workspace-bridge
description: Opt-in Herdr (herdr.dev v0.9.5, Apache-2.0) agent state self-reporter (HERDR_ENV=1 working/idle/blocked) and Hard-Rail-gated terminal pane inspection & control for Bud_Genius 2.0 on Windows Terminal / ConPTY.
---

# Herdr Terminal Runtime Reporter & Pane Bridge (`manage_herdr_workspace`)

Connects Bud_Genius 2.0 cleanly to **Herdr** (`herdr.dev` v0.9.5, Apache-2.0) when launched inside a Herdr pane (`HERDR_ENV=1`), while staying a zero-overhead O(1) no-op whenever Herdr is not running.

## Safety & Hard-Rail Invariants
1. **Zero Overhead Outside Herdr**: `HERDR_REPORTER` spawns no threads or subprocesses unless `HERDR_ENV=1`, `HERDR_PANE_ID`, and the `herdr` binary are present.
2. **Pure-Gemini Compliant**: Pure Python stdlib; zero OpenAI or Anthropic dependencies.
3. **Mutating Action Guards**: `split_pane` and `run_command` require `HERDR_ENV=1` (never hijack unrelated focused panes), dry-run `run_command` by default (`apply=False`), block `hard_rail_kernel.py` / `bud_genius_daemon.py` via `assert_target_not_protected`, and block destructive server-stopping commands (`herdr server stop`, `herdr session stop`, `herdr update`).
4. **Windows Terminal Safe Config**: Run `/herdr config` for the recommended `%USERPROFILE%\.config\herdr\config.toml` (`kitty_graphics = false`, `allow_unelevated_clients = false`).

## Usage
- `/herdr` or `/herdr status` — inspect `HERDR_ENV`, pane ID, binary status, and last reported state
- `/herdr config` — print recommended Hard-Rail-safe Windows Terminal `config.toml`
- `/herdr agents` — list live agents tracked by Herdr
- `/herdr panes` — list workspaces and panes
- `/herdr read <pane_id>` — read recent pane output
- `/herdr split [right|down|left|up]` — split current pane (requires `HERDR_ENV=1`)
