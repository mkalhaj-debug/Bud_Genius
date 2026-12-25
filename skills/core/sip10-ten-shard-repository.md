---
name: sip10-ten-shard-repository
title: "SIP-10 Ten-Shard Logical & Physical Repository (Shard_0..Shard_9 + master_index.json)"
category: "Resilient Intelligence & WhatsApp Hard-Rail Ingress"
triggers: ["sip10-ten-shard-repository", "sip10 ten shard repository", "manage_sip10_shards", "/sip10", "/new"]
required_tools: ["manage_sip10_shards", "/sip10", "/new"]
hard_rail_tier: 1
---

# SIP-10 Ten-Shard Logical & Physical Repository (Shard_0..Shard_9 + master_index.json)

- **Skill Identifier**: `sip10-ten-shard-repository`
- **Domain Category**: Resilient Intelligence & WhatsApp Hard-Rail Ingress
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `sip10-ten-shard-repository`, `sip10 ten shard repository`, `manage_sip10_shards`, `/sip10`, `/new`

## Summary & Architectural Blueprint
Additive 10-shard operational memory spine (Shard_0 master_index.json through Shard_9 isolated sandbox) live-mirrored to Google Drive with zero-leakage Shard_9 read guard against Shard_0..Shard_7 and transactional /new session checkpoints preserving Shard_2 anchors.

## Required Tools & Entrypoints
- `manage_sip10_shards`
- `/sip10`
- `/new`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
