---
name: bigquery-data-suite
title: "BigQuery Enterprise SQL, ML & Graph Analytics"
category: "Cloud, Data & Infrastructure"
triggers: ["bigquery-data-suite", "bigquery data suite", "build_cloud_data_pipeline"]
required_tools: ["build_cloud_data_pipeline"]
hard_rail_tier: 1
---

# BigQuery Enterprise SQL, ML & Graph Analytics

- **Skill Identifier**: `bigquery-data-suite`
- **Domain Category**: Cloud, Data & Infrastructure
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `bigquery-data-suite`, `bigquery data suite`, `build_cloud_data_pipeline`

## Summary & Architectural Blueprint
BigQuery high-efficiency SQL optimization, built-in BigQuery ML forecasting/clustering, BigFrames Python dataframes, and Graph Query Language (GQL).

## Required Tools & Entrypoints
- `build_cloud_data_pipeline`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
