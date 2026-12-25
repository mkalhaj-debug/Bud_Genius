---
name: gemini-native-image-studio
title: "Native Google Imagen & Gemini Multimodal Media Synthesis"
category: "Multimodal Generation"
triggers: ["gemini-native-image-studio", "gemini native image studio", "generate_gemini_image"]
required_tools: ["generate_gemini_image"]
hard_rail_tier: 1
---

# Native Google Imagen & Gemini Multimodal Media Synthesis

- **Skill Identifier**: `gemini-native-image-studio`
- **Domain Category**: Multimodal Generation
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `gemini-native-image-studio`, `gemini native image studio`, `generate_gemini_image`

## Summary & Architectural Blueprint
Generates PNG visual assets natively via Google GenAI Imagen/Gemini models with procedural high-DPI SVG/PNG fallback when image APIs are unavailable.

## Required Tools & Entrypoints
- `generate_gemini_image`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
