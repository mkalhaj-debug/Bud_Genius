---
name: gemini-omni-flash-api
title: "Gemini Omni Flash Generative Video Studio"
category: "Gemini & AI Development"
triggers: ["gemini-omni-flash-api", "gemini omni flash api", "orchestrate_gemini_multimodal"]
required_tools: ["orchestrate_gemini_multimodal"]
hard_rail_tier: 1
---

# Gemini Omni Flash Generative Video Studio

- **Skill Identifier**: `gemini-omni-flash-api`
- **Domain Category**: Gemini & AI Development
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `gemini-omni-flash-api`, `gemini omni flash api`, `orchestrate_gemini_multimodal`

## Summary & Architectural Blueprint
Generative video editing, text-to-video, image transitions, first-and-last frame blending, and turn-by-turn video generation with gemini-omni-1.1-flash.

## Required Tools & Entrypoints
- `orchestrate_gemini_multimodal`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
