---
name: cloud-data-pipelines
title: "GCP Data Pipelines (Dataflow, Spark, Airflow Composer)"
category: "Cloud, Data & Infrastructure"
triggers: ["cloud-data-pipelines", "cloud data pipelines", "build_cloud_data_pipeline"]
required_tools: ["build_cloud_data_pipeline"]
hard_rail_tier: 1
---

# GCP Data Pipelines (Dataflow, Spark, Airflow Composer)

- **Skill Identifier**: `cloud-data-pipelines`
- **Domain Category**: Cloud, Data & Infrastructure
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `cloud-data-pipelines`, `cloud data pipelines`, `build_cloud_data_pipeline`

## Summary & Architectural Blueprint
Apache Beam pipelines on GCP Dataflow, Dataproc Serverless Spark PySpark batches, and Managed Service for Apache Airflow (Cloud Composer) DAG orchestration.

## Required Tools & Entrypoints
- `build_cloud_data_pipeline`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
