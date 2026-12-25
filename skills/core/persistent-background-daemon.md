---
name: persistent-background-daemon
title: "Persistent Background Execution Daemon with Hardware/OS Kill-Switch Compliance"
category: "Local OS Integration & Background Persistence"
triggers: ["persistent-background-daemon", "persistent background daemon", "manage_persistent_background_daemon"]
required_tools: ["manage_persistent_background_daemon"]
hard_rail_tier: 1
---

# Persistent Background Execution Daemon with Hardware/OS Kill-Switch Compliance

- **Skill Identifier**: `persistent-background-daemon`
- **Domain Category**: Local OS Integration & Background Persistence
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `persistent-background-daemon`, `persistent background daemon`, `manage_persistent_background_daemon`

## Summary & Architectural Blueprint
Runs Bud_Genius persistently in the background of MK-PC (bud_genius_daemon.py) with live PID heartbeat telemetry until explicitly terminated by the user or halted by a Rule 6 kill switch.

## Required Tools & Entrypoints
- `manage_persistent_background_daemon`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
