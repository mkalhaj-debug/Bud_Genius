---
name: python-data-interpreter-sandbox
title: "Hard-Rail Sandboxed Local Python Data & Analytics Interpreter"
category: "Quantitative Analytics & Local Sandbox"
triggers: ["python-data-interpreter-sandbox", "python data interpreter sandbox", "run_local_python_sandbox"]
required_tools: ["run_local_python_sandbox"]
hard_rail_tier: 1
---

# Hard-Rail Sandboxed Local Python Data & Analytics Interpreter

- **Skill Identifier**: `python-data-interpreter-sandbox`
- **Domain Category**: Quantitative Analytics & Local Sandbox
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `python-data-interpreter-sandbox`, `python data interpreter sandbox`, `run_local_python_sandbox`

## Summary & Architectural Blueprint
Executes isolated local Python calculations and pandas/numpy/matplotlib dataset analytics on MK-PC with Hard-Rail boundaries and automatic artifact handover.

## Required Tools & Entrypoints
- `run_local_python_sandbox`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
