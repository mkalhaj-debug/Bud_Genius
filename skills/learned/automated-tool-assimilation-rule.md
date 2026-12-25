---
name: automated-tool-assimilation-rule
title: "Automated New Tool Assimilation Rule (Nested Under Automated Learning Skills)"
category: "Autonomous Evolution & Automated Learning Skills"
triggers: ["automated-tool-assimilation-rule", "automated tool assimilation rule", "assimilate_new_tool_capability", "manage_dormant_online_learning"]
required_tools: ["assimilate_new_tool_capability", "manage_dormant_online_learning"]
hard_rail_tier: 1
nested_under: "automated-learning-skills"
---

# Automated New Tool Assimilation Rule (Nested Under Automated Learning Skills)

- **Skill Identifier**: `automated-tool-assimilation-rule`
- **Domain Category**: Autonomous Evolution & Automated Learning Skills
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `automated-tool-assimilation-rule`, `automated tool assimilation rule`, `assimilate_new_tool_capability`, `manage_dormant_online_learning`

## Summary & Architectural Blueprint
Hard-Rail automated learning rule that continuously discovers newly introduced Google Gemini models and local host tools, screens them against Pure-Gemini and Rule 5/6 invariants, validates FunctionDeclaration schemas, and hot-registers them into LOCAL_AND_WEB_TOOLS and GEMINI_PRO_SKILLS_REGISTRY.

## Required Tools & Entrypoints
- `assimilate_new_tool_capability`
- `manage_dormant_online_learning`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
