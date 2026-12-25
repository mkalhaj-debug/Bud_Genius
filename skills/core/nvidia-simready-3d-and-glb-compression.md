---
name: nvidia-simready-3d-and-glb-compression
title: "NVIDIA SimReady Physics 3D OpenUSD Assets & WebGL/GLB Asset Optimizer"
category: "3D Simulation, Robotics & WebGL Compression"
triggers: ["nvidia-simready-3d-and-glb-compression", "nvidia simready 3d and glb compression", "query_or_optimize_3d_sim_assets"]
required_tools: ["query_or_optimize_3d_sim_assets"]
hard_rail_tier: 1
---

# NVIDIA SimReady Physics 3D OpenUSD Assets & WebGL/GLB Asset Optimizer

- **Skill Identifier**: `nvidia-simready-3d-and-glb-compression`
- **Domain Category**: 3D Simulation, Robotics & WebGL Compression
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `nvidia-simready-3d-and-glb-compression`, `nvidia simready 3d and glb compression`, `query_or_optimize_3d_sim_assets`

## Summary & Architectural Blueprint
Searches Hugging Face for NVIDIA PhysicalAI SimReady 3D OpenUSD assets, authors rigid-body physics .usda scenes (mass, friction, restitution), and compresses heavy STL/USD geometry into lightweight browser WebGL LOD payloads.

## Required Tools & Entrypoints
- `query_or_optimize_3d_sim_assets`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
