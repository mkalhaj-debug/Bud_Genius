---
name: gemini-canvas-and-artifacts
title: "Interactive Canvas & Live Artifact Workspace"
category: "Generative Canvas & Live Preview"
triggers: ["gemini-canvas-and-artifacts", "gemini canvas and artifacts", "create_interactive_artifact"]
required_tools: ["create_interactive_artifact"]
hard_rail_tier: 1
---

# Interactive Canvas & Live Artifact Workspace

- **Skill Identifier**: `gemini-canvas-and-artifacts`
- **Domain Category**: Generative Canvas & Live Preview
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `gemini-canvas-and-artifacts`, `gemini canvas and artifacts`, `create_interactive_artifact`

## Summary & Architectural Blueprint
Creates and iteratively refines interactive HTML, SVG, Markdown, Mermaid, and Python code artifacts synced directly to the BudGenius Canvas editor and browser preview.

## Required Tools & Entrypoints
- `create_interactive_artifact`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
