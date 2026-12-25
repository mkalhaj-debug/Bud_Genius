---
name: teacher-student-agent-distillation-512k
title: "Nanbeige4.3-Style Teacher-Agent -> Student Trajectory Distillation (1M Context)"
category: "Agentic Distillation & Long-Context Reasoning"
triggers: ["teacher-student-agent-distillation-512k", "teacher student agent distillation 512k", "distill_teacher_agent_trajectory"]
required_tools: ["distill_teacher_agent_trajectory"]
hard_rail_tier: 1
---

# Nanbeige4.3-Style Teacher-Agent -> Student Trajectory Distillation (1M Context)

- **Skill Identifier**: `teacher-student-agent-distillation-512k`
- **Domain Category**: Agentic Distillation & Long-Context Reasoning
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `teacher-student-agent-distillation-512k`, `teacher student agent distillation 512k`, `distill_teacher_agent_trajectory`

## Summary & Architectural Blueprint
Uses frontier Gemini Teacher ThinkingConfig across 512K-1M token contexts (surpassing 512K teacher benchmarks) with preserved reasoning signatures to distill compact student JSONL playbooks and hot-registered skills.

## Required Tools & Entrypoints
- `distill_teacher_agent_trajectory`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
