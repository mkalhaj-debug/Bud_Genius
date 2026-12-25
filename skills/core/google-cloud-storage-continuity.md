---
name: google-cloud-storage-continuity
title: "Dedicated Google Cloud Storage Failover & Extended Offline Continuity Engine"
category: "Cloud Continuity & 500 GB Shard Failover"
triggers: ["google-cloud-storage-continuity", "google cloud storage continuity", "sync_google_cloud_storage_continuity"]
required_tools: ["sync_google_cloud_storage_continuity"]
hard_rail_tier: 1
---

# Dedicated Google Cloud Storage Failover & Extended Offline Continuity Engine

- **Skill Identifier**: `google-cloud-storage-continuity`
- **Domain Category**: Cloud Continuity & 500 GB Shard Failover
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `google-cloud-storage-continuity`, `google cloud storage continuity`, `sync_google_cloud_storage_continuity`

## Summary & Architectural Blueprint
Offloads and synchronizes agent state, checkpoints, learned skills, and pending directives to Dedicated Google Cloud Storage (gs://bud-genius-continuity-shards/) and Shards 01-05 whenever the local machine is powered off for extended periods.

## Required Tools & Entrypoints
- `sync_google_cloud_storage_continuity`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
