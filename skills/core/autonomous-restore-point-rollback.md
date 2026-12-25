---
name: autonomous-restore-point-rollback
title: "Cryptographic Safe Restore Points & Autonomous Roll-Back Pipeline"
category: "Systemic Resilience & Pillar II Transactional Recovery"
triggers: ["autonomous-restore-point-rollback", "autonomous restore point rollback", "create_safe_restore_point", "autonomous_rollback_to_restore_point"]
required_tools: ["create_safe_restore_point", "autonomous_rollback_to_restore_point"]
hard_rail_tier: 1
---

# Cryptographic Safe Restore Points & Autonomous Roll-Back Pipeline

- **Skill Identifier**: `autonomous-restore-point-rollback`
- **Domain Category**: Systemic Resilience & Pillar II Transactional Recovery
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `autonomous-restore-point-rollback`, `autonomous restore point rollback`, `create_safe_restore_point`, `autonomous_rollback_to_restore_point`

## Summary & Architectural Blueprint
Creates SHA-256 verified full-system restore points (engine code, UI, learned skills, and governance state) and autonomously rolls back to a confirmed safe restore point upon fault or command, anchored at the 50% Non-Zero Diagnostic Floor.

## Required Tools & Entrypoints
- `create_safe_restore_point`
- `autonomous_rollback_to_restore_point`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
