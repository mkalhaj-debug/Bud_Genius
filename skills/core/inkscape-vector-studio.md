---
name: inkscape-vector-studio
title: "Inkscape 1.4.2 Vector Graphics, Layered SVG & Headless CLI Processing"
category: "Vector Graphics & Zooming Presentations"
triggers: ["inkscape-vector-studio", "inkscape vector studio", "create_inkscape_vector_graphic", "convert_or_process_with_inkscape", "launch_inkscape_or_sozi"]
required_tools: ["create_inkscape_vector_graphic", "convert_or_process_with_inkscape", "launch_inkscape_or_sozi"]
hard_rail_tier: 1
---

# Inkscape 1.4.2 Vector Graphics, Layered SVG & Headless CLI Processing

- **Skill Identifier**: `inkscape-vector-studio`
- **Domain Category**: Vector Graphics & Zooming Presentations
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `inkscape-vector-studio`, `inkscape vector studio`, `create_inkscape_vector_graphic`, `convert_or_process_with_inkscape`, `launch_inkscape_or_sozi`

## Summary & Architectural Blueprint
Programmatic SVG generation with Inkscape layers (inkscape:groupmode='layer'), headless format conversion (.svg, .pdf, .png, .eps, .ps, .emf, .dxf) at 300+ DPI, CLI --actions verb execution (object-to-path, export-area-drawing, vacuum-defs), and GUI/Inkview launch.

## Required Tools & Entrypoints
- `create_inkscape_vector_graphic`
- `convert_or_process_with_inkscape`
- `launch_inkscape_or_sozi`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
