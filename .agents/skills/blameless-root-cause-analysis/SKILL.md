---
name: blameless-root-cause-analysis
description: Evidence-backed, blameless incident investigation using Five Whys, Fishbone/Ishikawa, Fault Tree, Kepner-Tregoe Is/Is-Not, and Postmortems aligned with Hard-Rail Pillar II and the 50% Non-Zero Diagnostic Floor. Adapted from MIT-licensed LifeOS RootCauseAnalysis.
---

# Blameless Root Cause Analysis (`execute_cognitive_framework`)

Investigates failures and recurring bugs by tracing verified evidence to systemic contributing factors rather than blaming individuals. Invoked via `/rca <incident or recurring failure>`.

## Method Selection
- Single clear failure chain → **Five Whys**
- Multiple suspected categories (code, config, environment, process) → **Fishbone (Ishikawa)**
- Production outage or security near-miss → **Blameless Postmortem** (paired with Hard-Rail ASRS & `SHARD-03`)
- Safety-critical multi-path failure → **Fault Tree Analysis (AND/OR gates)**
- Subtle hard-to-reproduce defect ("why here and not there?") → **Kepner-Tregoe Is / Is-Not**

## Standards
1. Separate verified facts from hypotheses and explicitly disclose evidence gaps (50% Non-Zero Diagnostic Floor).
2. Recommend systemic fixes that eliminate the entire failure class rather than patching only the last symptom.
