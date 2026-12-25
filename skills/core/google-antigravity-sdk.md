---
name: google-antigravity-sdk
title: "Google Antigravity Autonomous Agent SDK"
category: "Gemini & AI Development"
triggers: ["google-antigravity-sdk", "google antigravity sdk", "execute_directive", "confirm_identity_and_shards"]
required_tools: ["execute_directive", "confirm_identity_and_shards"]
hard_rail_tier: 1
---

# Google Antigravity Autonomous Agent SDK

- **Skill Identifier**: `google-antigravity-sdk`
- **Domain Category**: Gemini & AI Development
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `google-antigravity-sdk`, `google antigravity sdk`, `execute_directive`, `confirm_identity_and_shards`

## Summary & Architectural Blueprint
Autonomous multi-agent orchestration, recursive StateGraph state machines, depth-bounded child provisioning, and Google Drive memory shard management.

## Required Tools & Entrypoints
- `execute_directive`
- `confirm_identity_and_shards`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
