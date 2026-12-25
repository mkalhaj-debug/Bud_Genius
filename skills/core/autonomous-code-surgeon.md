---
name: autonomous-code-surgeon
title: "Workspace AST Symbol Mapper, Surgical Diff Editor & Git Verifier"
category: "Autonomous Software Engineering"
triggers: ["autonomous-code-surgeon", "autonomous code surgeon", "map_workspace_symbols", "edit_local_file_diff", "git_workspace_status_diff"]
required_tools: ["map_workspace_symbols", "edit_local_file_diff", "git_workspace_status_diff"]
hard_rail_tier: 1
---

# Workspace AST Symbol Mapper, Surgical Diff Editor & Git Verifier

- **Skill Identifier**: `autonomous-code-surgeon`
- **Domain Category**: Autonomous Software Engineering
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `autonomous-code-surgeon`, `autonomous code surgeon`, `map_workspace_symbols`, `edit_local_file_diff`, `git_workspace_status_diff`

## Summary & Architectural Blueprint
Maps codebase AST symbols, applies checkpointed surgical diff edits with unified diff output, inspects git status/diff, and injects workspace rules (.agents/rules/ & BUDGENIUS.md).

## Required Tools & Entrypoints
- `map_workspace_symbols`
- `edit_local_file_diff`
- `git_workspace_status_diff`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
