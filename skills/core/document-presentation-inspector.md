---
name: document-presentation-inspector
title: "Multimodal PDF, Presentation (.pptx), Document (.docx) & Filesystem Inspector"
category: "Local Filesystem & Multimodal Document Intelligence"
triggers: ["document-presentation-inspector", "document presentation inspector", "read_local_file", "list_local_directory", "search_local_files"]
required_tools: ["read_local_file", "list_local_directory", "search_local_files"]
hard_rail_tier: 1
---

# Multimodal PDF, Presentation (.pptx), Document (.docx) & Filesystem Inspector

- **Skill Identifier**: `document-presentation-inspector`
- **Domain Category**: Local Filesystem & Multimodal Document Intelligence
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `document-presentation-inspector`, `document presentation inspector`, `read_local_file`, `list_local_directory`, `search_local_files`

## Summary & Architectural Blueprint
Native inspection and deep synthesis of local PDF presentations/reports (via Gemini Multimodal PDF ingestion + sibling slide extraction), PowerPoint (.pptx) slide decks, Word (.docx) documents, and source code with fuzzy filename resolution.

## Required Tools & Entrypoints
- `read_local_file`
- `list_local_directory`
- `search_local_files`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
