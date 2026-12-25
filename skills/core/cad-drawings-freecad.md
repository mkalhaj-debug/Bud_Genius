---
name: cad-drawings-freecad
title: "FreeCAD 3D Modeling, TechDraw & Vector PDF Engineering"
category: "CAD & Mechanical Engineering"
triggers: ["cad-drawings-freecad", "cad drawings freecad", "create_cad_drawing", "convert_cad_to_pdf", "query_freecad_knowledge"]
required_tools: ["create_cad_drawing", "convert_cad_to_pdf", "query_freecad_knowledge"]
hard_rail_tier: 1
---

# FreeCAD 3D Modeling, TechDraw & Vector PDF Engineering

- **Skill Identifier**: `cad-drawings-freecad`
- **Domain Category**: CAD & Mechanical Engineering
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `cad-drawings-freecad`, `cad drawings freecad`, `create_cad_drawing`, `convert_cad_to_pdf`, `query_freecad_knowledge`

## Summary & Architectural Blueprint
Parametric solid modeling with OpenCASCADE (OCCT) BREP kernel, CSG primitives, PartDesign, Sketcher PlanGCS solver, TechDraw ISO 5457 projection, and 300 DPI vector PDF generation.

## Required Tools & Entrypoints
- `create_cad_drawing`
- `convert_cad_to_pdf`
- `query_freecad_knowledge`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
