---
name: gemini-grounded-deep-research
title: "Google Search Grounded Gemini Deep Research & Citations"
category: "Live Web Grounding & Research Synthesis"
triggers: ["gemini-grounded-deep-research", "gemini grounded deep research", "web_search_gemini_grounded"]
required_tools: ["web_search_gemini_grounded"]
hard_rail_tier: 1
---

# Google Search Grounded Gemini Deep Research & Citations

- **Skill Identifier**: `gemini-grounded-deep-research`
- **Domain Category**: Live Web Grounding & Research Synthesis
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `gemini-grounded-deep-research`, `gemini grounded deep research`, `web_search_gemini_grounded`

## Summary & Architectural Blueprint
Queries live Google Search Grounding directly via Gemini types.GoogleSearch with verified source links and automatic fallback to live web intelligence.

## Required Tools & Entrypoints
- `web_search_gemini_grounded`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
