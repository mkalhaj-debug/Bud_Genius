---
name: situational-awareness-briefing
title: "Proactive Situational Awareness & Hardware Sentinel"
category: "Autonomous Sentinel & Comms"
triggers: ["situational-awareness-briefing", "situational awareness briefing", "generate_proactive_situational_briefing"]
required_tools: ["generate_proactive_situational_briefing"]
hard_rail_tier: 1
---

# Proactive Situational Awareness & Hardware Sentinel

- **Skill Identifier**: `situational-awareness-briefing`
- **Domain Category**: Autonomous Sentinel & Comms
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `situational-awareness-briefing`, `situational awareness briefing`, `generate_proactive_situational_briefing`

## Summary & Architectural Blueprint
Monitors host vitals, dormant skill assimilation, and generates authentic proactive J.A.R.V.I.S. situational briefings on return from idle.

## Required Tools & Entrypoints
- `generate_proactive_situational_briefing`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
