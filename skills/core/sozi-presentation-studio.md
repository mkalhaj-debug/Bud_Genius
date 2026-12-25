---
name: sozi-presentation-studio
title: "Sozi 23.7.25 Nonlinear Zooming, Panning & Rotating SVG Presentations"
category: "Vector Graphics & Zooming Presentations"
triggers: ["sozi-presentation-studio", "sozi presentation studio", "create_sozi_presentation", "launch_inkscape_or_sozi"]
required_tools: ["create_sozi_presentation", "launch_inkscape_or_sozi"]
hard_rail_tier: 1
---

# Sozi 23.7.25 Nonlinear Zooming, Panning & Rotating SVG Presentations

- **Skill Identifier**: `sozi-presentation-studio`
- **Domain Category**: Vector Graphics & Zooming Presentations
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `sozi-presentation-studio`, `sozi presentation studio`, `create_sozi_presentation`, `launch_inkscape_or_sozi`

## Summary & Architectural Blueprint
Nonlinear camera-keyframe SVG canvas generation with <sozi:frame> metadata, self-contained interactive .sozi.html presentation player with smooth viewport interpolation (pan/zoom/rotate), keyboard & frame-list navigation, and direct Sozi.exe editor integration.

## Required Tools & Entrypoints
- `create_sozi_presentation`
- `launch_inkscape_or_sozi`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
