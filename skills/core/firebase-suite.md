---
name: firebase-suite
title: "Firebase Full-Stack Backend & Security Rules"
category: "Cloud, Data & Infrastructure"
triggers: ["firebase-suite", "firebase suite", "build_cloud_data_pipeline"]
required_tools: ["build_cloud_data_pipeline"]
hard_rail_tier: 1
---

# Firebase Full-Stack Backend & Security Rules

- **Skill Identifier**: `firebase-suite`
- **Domain Category**: Cloud, Data & Infrastructure
- **Hard-Rail Operational Tier**: Tier 1
- **Trigger Keywords**: `firebase-suite`, `firebase suite`, `build_cloud_data_pipeline`

## Summary & Architectural Blueprint
Firebase Authentication, Cloud Firestore data modeling, firestore.rules declarative security authoring and auditing, App Hosting SSR, and Cloud Functions.

## Required Tools & Entrypoints
- `build_cloud_data_pipeline`

## Hard-Rail Governance
- Enforces Rules 4–6 (Honest Task Inability at 80.0%, zero IP/access-control circumvention) and the 50.0% Non-Zero Diagnostic Floor.
- All tool invocations mediated by `MCP_BRIDGE` and `RESILIENT_GOVERNANCE`.
