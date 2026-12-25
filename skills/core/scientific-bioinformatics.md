---
name: scientific-bioinformatics
title: "Scientific Research, Structural Biology & Genomics"
category: "Scientific Research & Bioinformatics"
triggers: ["scientific-bioinformatics", "scientific bioinformatics", "execute_scientific_research"]
required_tools: ["execute_scientific_research"]
hard_rail_tier: 1
---

# Scientific Research, Structural Biology & Genomics

- **Skill Identifier**: `scientific-bioinformatics`
- **Domain Category**: Scientific Research & Bioinformatics
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `scientific-bioinformatics`, `scientific bioinformatics`, `execute_scientific_research`

## Summary & Architectural Blueprint
AlphaFold 3D protein structure analysis (pLDDT, PAE), AlphaGenome functional variant impacts, PDB structures, PyMOL visualization, UniProt protein metadata, ChEMBL bioactivity, PubChem chemical search, and live literature retrieval (PubMed, arXiv, bioRxiv).

## Required Tools & Entrypoints
- `execute_scientific_research`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
