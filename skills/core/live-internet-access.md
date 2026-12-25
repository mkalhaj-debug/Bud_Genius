---
name: live-internet-access
title: "Hard-Rail Governed Live Internet Access, Search & HTTPS Intelligence"
category: "Live Web Intelligence & Real-Time Connectivity"
triggers: ["live-internet-access", "live internet access", "access_live_internet", "search_google_web"]
required_tools: ["access_live_internet", "search_google_web"]
hard_rail_tier: 1
---

# Hard-Rail Governed Live Internet Access, Search & HTTPS Intelligence

- **Skill Identifier**: `live-internet-access`
- **Domain Category**: Live Web Intelligence & Real-Time Connectivity
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `live-internet-access`, `live internet access`, `access_live_internet`, `search_google_web`

## Summary & Architectural Blueprint
Multi-channel live internet access (DuckDuckGo Instant Answer API, Google News RSS, direct HTTPS page/header retrieval, and Gemini Search Grounding) governed by Rule 4 (80% Safe Halt on paywalls) and Rules 5-6 (0% IP Red Line).

## Required Tools & Entrypoints
- `access_live_internet`
- `search_google_web`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
