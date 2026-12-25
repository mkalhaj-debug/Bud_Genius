---
name: gemini-live-api-dev
title: "Gemini Live Bidirectional Streaming API"
category: "Gemini & AI Development"
triggers: ["gemini-live-api-dev", "gemini live api dev", "orchestrate_gemini_multimodal"]
required_tools: ["orchestrate_gemini_multimodal"]
hard_rail_tier: 1
---

# Gemini Live Bidirectional Streaming API

- **Skill Identifier**: `gemini-live-api-dev`
- **Domain Category**: Gemini & AI Development
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `gemini-live-api-dev`, `gemini live api dev`, `orchestrate_gemini_multimodal`

## Summary & Architectural Blueprint
Real-time bidirectional WebSocket audio/video streaming, voice activity detection (VAD), session management, and asynchronous function execution.

## Required Tools & Entrypoints
- `orchestrate_gemini_multimodal`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
