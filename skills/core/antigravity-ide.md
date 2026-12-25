---
name: antigravity-ide
title: "Google Antigravity IDE (Standalone AI-First Editor & Code Lens Studio)"
category: "Autonomous Agent Platforms"
triggers: ["antigravity-ide", "antigravity ide", "launch_antigravity_ide", "get_antigravity_ide_status", "execute_antigravity_ide_action"]
required_tools: ["launch_antigravity_ide", "get_antigravity_ide_status", "execute_antigravity_ide_action", "sync_antigravity_ide_workspace"]
hard_rail_tier: 1
---

# Google Antigravity IDE (Standalone AI-First Editor & Code Lens Studio)

- **Skill Identifier**: `antigravity-ide`
- **Domain Category**: Autonomous Agent Platforms
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `antigravity-ide`, `antigravity ide`, `launch_antigravity_ide`, `get_antigravity_ide_status`, `execute_antigravity_ide_action`

## Summary & Architectural Blueprint
Standalone VS Code-based AI IDE with three core modalities (Passive Antigravity Tab/Supercomplete, Instructive Ctrl+I Inline Command, Collaborative Sidebar Agent & Planning Mode), Inline Code Lenses, Visual Diff Overlays, Diagnostic Auto-Fix, and .agents/ workspace customizations.

## Required Tools & Entrypoints
- `launch_antigravity_ide`
- `get_antigravity_ide_status`
- `execute_antigravity_ide_action`
- `sync_antigravity_ide_workspace`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
