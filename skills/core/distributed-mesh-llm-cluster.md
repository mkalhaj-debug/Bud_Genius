---
name: distributed-mesh-llm-cluster
title: "Distributed Mesh LLM & Skippy Multi-Machine Layer Stage Splitting"
category: "Distributed Inference & LAN Compute Pooling"
triggers: ["distributed-mesh-llm-cluster", "distributed mesh llm cluster", "orchestrate_distributed_mesh_cluster"]
required_tools: ["orchestrate_distributed_mesh_cluster"]
hard_rail_tier: 1
---

# Distributed Mesh LLM & Skippy Multi-Machine Layer Stage Splitting

- **Skill Identifier**: `distributed-mesh-llm-cluster`
- **Domain Category**: Distributed Inference & LAN Compute Pooling
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `distributed-mesh-llm-cluster`, `distributed mesh llm cluster`, `orchestrate_distributed_mesh_cluster`

## Summary & Architectural Blueprint
Pools GPU VRAM and host RAM across LAN machines using Skippy stage-split layer partitioning (supporting 33B-70B+ quantized open models via http://localhost:9337/v1 without needing a single 80GB GPU).

## Required Tools & Entrypoints
- `orchestrate_distributed_mesh_cluster`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
