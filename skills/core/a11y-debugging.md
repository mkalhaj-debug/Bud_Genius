---
name: a11y-debugging
title: "Accessibility Auditing (WCAG 2.1 AA / ARIA)"
category: "Web & User Interface"
triggers: ["a11y-debugging", "a11y debugging", "audit_code_and_a11y"]
required_tools: ["audit_code_and_a11y"]
hard_rail_tier: 1
---

# Accessibility Auditing (WCAG 2.1 AA / ARIA)

- **Skill Identifier**: `a11y-debugging`
- **Domain Category**: Web & User Interface
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `a11y-debugging`, `a11y debugging`, `audit_code_and_a11y`

## Summary & Architectural Blueprint
Automated WCAG 2.1 AA verification, semantic HTML audit, ARIA landmark validation, keyboard focus trap resolution, and color contrast analysis.

## Required Tools & Entrypoints
- `audit_code_and_a11y`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
