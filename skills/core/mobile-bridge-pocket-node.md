---
name: mobile-bridge-pocket-node
title: "Bud_Genius Android Pocket Node & Encrypted Gateway"
category: "Mobile & Edge Systems"
triggers: ["mobile-bridge-pocket-node", "mobile bridge pocket node", "manage_mobile_bridge"]
required_tools: ["manage_mobile_bridge"]
hard_rail_tier: 1
---

# Bud_Genius Android Pocket Node & Encrypted Gateway

- **Skill Identifier**: `mobile-bridge-pocket-node`
- **Domain Category**: Mobile & Edge Systems
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `mobile-bridge-pocket-node`, `mobile bridge pocket node`, `manage_mobile_bridge`

## Summary & Architectural Blueprint
Token-authenticated HTTP/WebSocket gateway and Stark-style installable Android PWA with voice, camera lens scan, and remote Hard-Rail kill-switch.

## Required Tools & Entrypoints
- `manage_mobile_bridge`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
