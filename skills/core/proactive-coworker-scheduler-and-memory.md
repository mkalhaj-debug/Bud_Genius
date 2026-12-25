---
name: proactive-coworker-scheduler-and-memory
title: "Proactive Coworker Scheduler, Persistent Memory & Human-in-the-Loop Gate (OpenDuet-Class)"
category: "Autonomous Coworker & Scheduled Execution"
triggers: ["proactive-coworker-scheduler-and-memory", "proactive coworker scheduler and memory", "manage_proactive_coworker_agent"]
required_tools: ["manage_proactive_coworker_agent"]
hard_rail_tier: 1
---

# Proactive Coworker Scheduler, Persistent Memory & Human-in-the-Loop Gate (OpenDuet-Class)

- **Skill Identifier**: `proactive-coworker-scheduler-and-memory`
- **Domain Category**: Autonomous Coworker & Scheduled Execution
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `proactive-coworker-scheduler-and-memory`, `proactive coworker scheduler and memory`, `manage_proactive_coworker_agent`

## Summary & Architectural Blueprint
Compiles cross-source morning coworker briefs, manages recurring background cron schedules (scheduled_tasks.json), and enforces Human-in-the-Loop operator approvals before external/sensitive actions fire.

## Required Tools & Entrypoints
- `manage_proactive_coworker_agent`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
