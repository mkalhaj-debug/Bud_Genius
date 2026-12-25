---
name: visual-spatial-perception
title: "J.A.R.V.I.S. Visual & Spatial Desktop/Webcam Perception"
category: "Perception & Spatial Intelligence"
triggers: ["visual-spatial-perception", "visual spatial perception", "perceive_visual_environment"]
required_tools: ["perceive_visual_environment"]
hard_rail_tier: 1
---

# J.A.R.V.I.S. Visual & Spatial Desktop/Webcam Perception

- **Skill Identifier**: `visual-spatial-perception`
- **Domain Category**: Perception & Spatial Intelligence
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `visual-spatial-perception`, `visual spatial perception`, `perceive_visual_environment`

## Summary & Architectural Blueprint
Live desktop screen capture and optical webcam streaming with multimodal visual reasoning via Gemini Vision and PIL/OpenCV.

## Required Tools & Entrypoints
- `perceive_visual_environment`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
