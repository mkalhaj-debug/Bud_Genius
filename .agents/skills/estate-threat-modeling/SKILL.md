---
name: estate-threat-modeling
description: Defensive threat modeling for the Bud_Genius estate — maps sensitive data classes, agent prompt-injection trust boundaries, compromise blast radius, and a Likelihood x Impact (1-25) risk register stored privately outside the workspace. Adapted from MIT-licensed LifeOS ThreatModel for Hard-Rail Doctrine.
---

# Defensive Estate Threat Modeling (`manage_estate_threat_model`)

Models the Bud_Genius local and cloud estate defensively without active scanning, exploitation, or storing secret values. Invoked via `/threatmodel [audit|data_map|injection_surfaces|register|add_risk <scenario>]`.

## Safety & Governance Gates
1. **Private Storage Only**: Persists exclusively in `%LOCALAPPDATA%\BudGenius\SECURITY\threat_register.json` and mirrors non-secret metadata to SIP-10 `Shard_7` — structurally refuses writing inside the workspace or `.agents/skills/`.
2. **Zero Credential Values**: References secrets strictly by environment-variable name (`GEMINI_API_KEY`, `BUD_MESH_TOKEN`) and automatically redacts inline key patterns.
3. **Scoring Scale**: `score = likelihood (1-5) x impact (1-5)` → `LOW (1-4)`, `MEDIUM (5-9)`, `HIGH (10-14)`, `CRITICAL (15-25)`.
4. **Defensive-Only Hard-Rail Boundary**: Never executes offensive exploits or unauthorized probing (Rules 4–6).
