---
name: windows-startup-integration
title: "Local Machine Windows Startup App Registration & Sovereignty Manager"
category: "Local OS Integration & Background Persistence"
triggers: ["windows-startup-integration", "windows startup integration", "manage_local_startup_app"]
required_tools: ["manage_local_startup_app"]
hard_rail_tier: 1
---

# Local Machine Windows Startup App Registration & Sovereignty Manager

- **Skill Identifier**: `windows-startup-integration`
- **Domain Category**: Local OS Integration & Background Persistence
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `windows-startup-integration`, `windows startup integration`, `manage_local_startup_app`

## Summary & Architectural Blueprint
Includes or removes Bud_Genius in Windows 11 Startup Apps (%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup and HKCU\...\Run) with full operator sovereignty and instant status/disable controls.

## Required Tools & Entrypoints
- `manage_local_startup_app`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
