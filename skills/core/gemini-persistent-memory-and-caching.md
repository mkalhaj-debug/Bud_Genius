---
name: gemini-persistent-memory-and-caching
title: "Cross-Session Memory Shards & Gemini 1M Context Caching"
category: "Memory & Long-Context Continuity"
triggers: ["gemini-persistent-memory-and-caching", "gemini persistent memory and caching", "manage_gemini_context_and_memory"]
required_tools: ["manage_gemini_context_and_memory"]
hard_rail_tier: 1
---

# Cross-Session Memory Shards & Gemini 1M Context Caching

- **Skill Identifier**: `gemini-persistent-memory-and-caching`
- **Domain Category**: Memory & Long-Context Continuity
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `gemini-persistent-memory-and-caching`, `gemini persistent memory and caching`, `manage_gemini_context_and_memory`

## Summary & Architectural Blueprint
Persists user and project facts into SHARD-03 & persistent_memory.json and supports native Gemini CachedContent creation for large repository files.

## Required Tools & Entrypoints
- `manage_gemini_context_and_memory`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
