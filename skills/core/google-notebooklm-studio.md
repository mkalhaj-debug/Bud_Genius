---
name: google-notebooklm-studio
title: "NotebookLM / Gemini Notebook (Grounded Citations, Mind Maps, Audio & Video Overviews)"
category: "Knowledge Synthesis & Grounded Notebooks"
triggers: ["google-notebooklm-studio", "google notebooklm studio", "manage_gemini_notebooklm"]
required_tools: ["manage_gemini_notebooklm"]
hard_rail_tier: 1
---

# NotebookLM / Gemini Notebook (Grounded Citations, Mind Maps, Audio & Video Overviews)

- **Skill Identifier**: `google-notebooklm-studio`
- **Domain Category**: Knowledge Synthesis & Grounded Notebooks
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `google-notebooklm-studio`, `google notebooklm studio`, `manage_gemini_notebooklm`

## Summary & Architectural Blueprint
Manages persistent multi-source notebooks with strict [Source N] citation Q&A, study guides, FAQs, interactive HTML Mind Maps, two-host Gemini 3.8 TTS Audio Overview podcasts, and Google Flow Video Overviews.

## Required Tools & Entrypoints
- `manage_gemini_notebooklm`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
