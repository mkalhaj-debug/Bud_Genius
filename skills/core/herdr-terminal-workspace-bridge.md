---
name: herdr-terminal-workspace-bridge
title: "Herdr Terminal Runtime Reporter & Hard-Rail Pane Bridge (herdr.dev v0.9.5)"
category: "System Resilience & Self-Diagnostics (Herdr Bridge)"
triggers: ["herdr-terminal-workspace-bridge", "herdr terminal workspace bridge", "manage_herdr_workspace", "/herdr"]
required_tools: ["manage_herdr_workspace", "/herdr"]
hard_rail_tier: 1
---

# Herdr Terminal Runtime Reporter & Hard-Rail Pane Bridge (herdr.dev v0.9.5)

- **Skill Identifier**: `herdr-terminal-workspace-bridge`
- **Domain Category**: System Resilience & Self-Diagnostics (Herdr Bridge)
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `herdr-terminal-workspace-bridge`, `herdr terminal workspace bridge`, `manage_herdr_workspace`, `/herdr`

## Summary & Architectural Blueprint
Opt-in Apache-2.0 Herdr v0.9.5 agent self-reporter (HERDR_ENV=1 working/idle/blocked + monotonic seq + atexit release; O(1) no-op outside Herdr) and Hard-Rail-gated workspace/pane inspection and control (/herdr).

## Required Tools & Entrypoints
- `manage_herdr_workspace`
- `/herdr`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
