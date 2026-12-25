---
name: gemini-api-dev
title: "Gemini API Development & Function Calling"
category: "Gemini & AI Development"
triggers: ["gemini-api-dev", "gemini api dev", "orchestrate_gemini_multimodal"]
required_tools: ["orchestrate_gemini_multimodal"]
hard_rail_tier: 1
---

# Gemini API Development & Function Calling

- **Skill Identifier**: `gemini-api-dev`
- **Domain Category**: Gemini & AI Development
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `gemini-api-dev`, `gemini api dev`, `orchestrate_gemini_multimodal`

## Summary & Architectural Blueprint
Core Google GenAI SDK (google-genai) workflows: multimodal reasoning, structured Pydantic outputs, streaming responses, tool calling, and background reasoning.

## Required Tools & Entrypoints
- `orchestrate_gemini_multimodal`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
