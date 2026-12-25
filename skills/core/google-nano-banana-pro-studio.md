---
name: google-nano-banana-pro-studio
title: "Nano Banana Pro & 2.1 High-Fidelity Image Synthesis & Multi-Image Fusion"
category: "Google Creative Suite & Multimodal Generation"
triggers: ["google-nano-banana-pro-studio", "google nano banana pro studio", "generate_nano_banana_pro_image", "generate_gemini_image"]
required_tools: ["generate_nano_banana_pro_image", "generate_gemini_image"]
hard_rail_tier: 1
---

# Nano Banana Pro & 2.1 High-Fidelity Image Synthesis & Multi-Image Fusion

- **Skill Identifier**: `google-nano-banana-pro-studio`
- **Domain Category**: Google Creative Suite & Multimodal Generation
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `google-nano-banana-pro-studio`, `google nano banana pro studio`, `generate_nano_banana_pro_image`, `generate_gemini_image`

## Summary & Architectural Blueprint
Generates crisp-typography visuals and consistent character/object scenes using gemini-3-pro-image (Nano Banana Pro), gemini-nano-banana-2.1 (up to 14 reference images), and gemini-3.1-flash-lite-image.

## Required Tools & Entrypoints
- `generate_nano_banana_pro_image`
- `generate_gemini_image`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
