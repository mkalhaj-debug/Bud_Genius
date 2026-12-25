---
name: on-device-gemma-and-webai-inference
title: "On-Device WebAI, WebGPU Browser AI & Local Gemma 4 Hardware Inference"
category: "On-Device & Edge AI Runtimes"
triggers: ["on-device-gemma-and-webai-inference", "on device gemma and webai inference", "run_local_or_gemma_inference"]
required_tools: ["run_local_or_gemma_inference"]
hard_rail_tier: 1
---

# On-Device WebAI, WebGPU Browser AI & Local Gemma 4 Hardware Inference

- **Skill Identifier**: `on-device-gemma-and-webai-inference`
- **Domain Category**: On-Device & Edge AI Runtimes
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `on-device-gemma-and-webai-inference`, `on device gemma and webai inference`, `run_local_or_gemma_inference`

## Summary & Architectural Blueprint
Runs private on-device inference via Google Gemma 4 models, probes local host GPUs/RAM and HTTP endpoints (Ollama, llama.cpp, Mesh LLM), and builds interactive WebGPU WebAI browser runners.

## Required Tools & Entrypoints
- `run_local_or_gemma_inference`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
