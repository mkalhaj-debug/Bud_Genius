---
name: gemini-deep-thinking-reasoner
title: "Adaptive Gemini Extended Thinking & Multi-Step Reasoning"
category: "Gemini Core Intelligence & Extended Thinking"
triggers: ["gemini-deep-thinking-reasoner", "gemini deep thinking reasoner", "manage_gemini_context_and_memory"]
required_tools: ["manage_gemini_context_and_memory"]
hard_rail_tier: 1
---

# Adaptive Gemini Extended Thinking & Multi-Step Reasoning

- **Skill Identifier**: `gemini-deep-thinking-reasoner`
- **Domain Category**: Gemini Core Intelligence & Extended Thinking
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `gemini-deep-thinking-reasoner`, `gemini deep thinking reasoner`, `manage_gemini_context_and_memory`

## Summary & Architectural Blueprint
Applies native google-genai ThinkingConfig (HIGH/MEDIUM/LOW/MINIMAL adaptive thinking budgets) and 16-step verified ReAct tool orchestration purely on Google Gemini models.

## Required Tools & Entrypoints
- `manage_gemini_context_and_memory`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
