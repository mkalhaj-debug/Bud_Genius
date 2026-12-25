---
name: additive-manufacturing-fabrication
title: "Idea-to-Fabrication CAD-to-STL & Smart Lab Bridge"
category: "Manufacturing & Robotics"
triggers: ["additive-manufacturing-fabrication", "additive manufacturing fabrication", "export_cad_to_3d_print_stl", "dispatch_iot_smart_environment"]
required_tools: ["export_cad_to_3d_print_stl", "dispatch_iot_smart_environment"]
hard_rail_tier: 1
---

# Idea-to-Fabrication CAD-to-STL & Smart Lab Bridge

- **Skill Identifier**: `additive-manufacturing-fabrication`
- **Domain Category**: Manufacturing & Robotics
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `additive-manufacturing-fabrication`, `additive manufacturing fabrication`, `export_cad_to_3d_print_stl`, `dispatch_iot_smart_environment`

## Summary & Architectural Blueprint
Exports watertight 3D printable STL and STEP solids from CAD, generates slicing profiles for PrusaSlicer/Bambu Studio CLI, and controls IoT lab hardware.

## Required Tools & Entrypoints
- `export_cad_to_3d_print_stl`
- `dispatch_iot_smart_environment`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
