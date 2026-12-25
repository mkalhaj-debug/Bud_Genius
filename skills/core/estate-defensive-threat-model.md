---
name: estate-defensive-threat-model
title: "Defensive Estate Threat Model & Scored Risk Register"
category: "Resilient Intelligence & Security Governance (LifeOS Cherry-Pick)"
triggers: ["estate-defensive-threat-model", "estate defensive threat model", "manage_estate_threat_model", "/threatmodel"]
required_tools: ["manage_estate_threat_model", "/threatmodel"]
hard_rail_tier: 1
---

# Defensive Estate Threat Model & Scored Risk Register

- **Skill Identifier**: `estate-defensive-threat-model`
- **Domain Category**: Resilient Intelligence & Security Governance (LifeOS Cherry-Pick)
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `estate-defensive-threat-model`, `estate defensive threat model`, `manage_estate_threat_model`, `/threatmodel`

## Summary & Architectural Blueprint
Non-offensive threat modeling of Bud_Genius sensitive data maps, agent prompt-injection surfaces, and Likelihood x Impact (1-25) risk registers stored outside workspace/skills with automatic credential redaction.

## Required Tools & Entrypoints
- `manage_estate_threat_model`
- `/threatmodel`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
