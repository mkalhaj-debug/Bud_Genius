---
name: telos-personal-context-spine
title: "TELOS Personal Context & Current->Ideal State Spine (SIP-10 Mirrored)"
category: "Personal Alignment & Strategic Telemetry (LifeOS Cherry-Pick)"
triggers: ["telos-personal-context-spine", "telos personal context spine", "manage_telos_profile", "/telos"]
required_tools: ["manage_telos_profile", "/telos"]
hard_rail_tier: 1
---

# TELOS Personal Context & Current->Ideal State Spine (SIP-10 Mirrored)

- **Skill Identifier**: `telos-personal-context-spine`
- **Domain Category**: Personal Alignment & Strategic Telemetry (LifeOS Cherry-Pick)
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `telos-personal-context-spine`, `telos personal context spine`, `manage_telos_profile`, `/telos`

## Summary & Architectural Blueprint
Tracks Current State -> Ideal State across 7 life/work dimensions, Mission, Problems->Goals->Strategies->Projects chains, and personal risk registers with timestamped pre-write backups, changelog, data-sovereignty guard, and live SIP-10 Shard (Shard_1/Shard_2/Shard_7) sync.

## Required Tools & Entrypoints
- `manage_telos_profile`
- `/telos`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
