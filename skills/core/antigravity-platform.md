---
name: antigravity-platform
title: "Google Antigravity SDK & Autonomous Agent Framework"
category: "Autonomous Agent Platforms"
triggers: ["antigravity-platform", "antigravity platform", "create_antigravity_agent", "execute_antigravity_turn"]
required_tools: ["create_antigravity_agent", "execute_antigravity_turn"]
hard_rail_tier: 1
---

# Google Antigravity SDK & Autonomous Agent Framework

- **Skill Identifier**: `antigravity-platform`
- **Domain Category**: Autonomous Agent Platforms
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `antigravity-platform`, `antigravity platform`, `create_antigravity_agent`, `execute_antigravity_turn`

## Summary & Architectural Blueprint
Full-stack agent orchestration: Google Gemini backbones (1M context), multi-agent subagent delegation, Model Context Protocol (MCP) tool mounting, declarative 9-level safety policy engine, and persistent workspace sharding.

## Required Tools & Entrypoints
- `create_antigravity_agent`
- `execute_antigravity_turn`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
