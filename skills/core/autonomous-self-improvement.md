---
name: autonomous-self-improvement
title: "Autonomous Skill Learning & Self-Improvement Engine"
category: "Autonomous Evolution & Hard-Rail Self-Improvement"
triggers: ["autonomous-self-improvement", "autonomous self improvement", "autonomously_learn_and_add_skill", "query_gemini_skills"]
required_tools: ["autonomously_learn_and_add_skill", "query_gemini_skills"]
hard_rail_tier: 1
---

# Autonomous Skill Learning & Self-Improvement Engine

- **Skill Identifier**: `autonomous-self-improvement`
- **Domain Category**: Autonomous Evolution & Hard-Rail Self-Improvement
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `autonomous-self-improvement`, `autonomous self improvement`, `autonomously_learn_and_add_skill`, `query_gemini_skills`

## Summary & Architectural Blueprint
Allows Bud_Genius to autonomously learn, synthesize, validate under Hard-Rail Rules 4-6 (zero IP theft/bypass), persist to learned_skills.json & .agents/skills/, and hot-register new skills for continuous self-improvement.

## Required Tools & Entrypoints
- `autonomously_learn_and_add_skill`
- `query_gemini_skills`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
