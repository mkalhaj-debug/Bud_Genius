---
name: holographic-3d-cad-hud
title: "Stark Holographic 3D CAD & Telemetry HUD"
category: "CAD & Mechanical Engineering"
triggers: ["holographic-3d-cad-hud", "holographic 3d cad hud", "render_jarvis_holographic_hud"]
required_tools: ["render_jarvis_holographic_hud"]
hard_rail_tier: 1
---

# Stark Holographic 3D CAD & Telemetry HUD

- **Skill Identifier**: `holographic-3d-cad-hud`
- **Domain Category**: CAD & Mechanical Engineering
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `holographic-3d-cad-hud`, `holographic 3d cad hud`, `render_jarvis_holographic_hud`

## Summary & Architectural Blueprint
Interactive WebGL/Three.js Stark-style holographic HUD featuring real-time 3D exploded view CAD, cross-section slicing, and rotating arc-reactor telemetry rings.

## Required Tools & Entrypoints
- `render_jarvis_holographic_hud`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
