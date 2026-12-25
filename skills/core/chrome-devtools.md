---
name: chrome-devtools
title: "Chrome DevTools Protocol & Web Profiling"
category: "Web & User Interface"
triggers: ["chrome-devtools", "chrome devtools", "audit_code_and_a11y"]
required_tools: ["audit_code_and_a11y"]
hard_rail_tier: 1
---

# Chrome DevTools Protocol & Web Profiling

- **Skill Identifier**: `chrome-devtools`
- **Domain Category**: Web & User Interface
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `chrome-devtools`, `chrome devtools`, `audit_code_and_a11y`

## Summary & Architectural Blueprint
Chrome DevTools MCP debugging, network request tracing, performance timeline audits, and browser automation.

## Required Tools & Entrypoints
- `audit_code_and_a11y`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
