---
name: telos-personal-context
description: Manage Bud_Genius personal TELOS context (Current State -> Ideal State, Mission, Problems, Goals, Strategies, Beliefs, Projects, and Risk Register) synced to SIP-10 Shards with timestamped backups and private data-sovereignty guarantees. Adapted from MIT-licensed LifeOS Telos for Pure-Gemini & Hard-Rail Doctrine.
---

# TELOS Personal Context & Current -> Ideal State Spine

Maintains the principal's living TELOS model under `%LOCALAPPDATA%\BudGenius\TELOS\` (`telos_profile.json`, `TELOS.md`, `updates.md`, `Backups/`) mirrored additively to **SIP-10 Shards** (`Shard_1` Identity/Mission/Beliefs, `Shard_2` Dimensions/State Anchors, `Shard_7` Strategy/Goals/Risks).

## Invariants
1. **Private Sovereignty Gate**: Never write personal TELOS files inside the workspace repository or `.agents/skills/`.
2. **Backup + Changelog Before Every Write**: Always use `manage_telos_profile` (or `TELOS_SPINE`) so every mutation creates a timestamped snapshot in `Backups/` and logs a line to `updates.md`.
3. **Pure-Gemini & Hard-Rail Compliance**: Zero external non-Gemini dependencies; inline secret patterns are automatically redacted before persistence.
4. **Dependency Chain**: Map work along `PROBLEMS -> GOALS -> STRATEGIES -> PROJECTS` and score risks via `likelihood (1-5) x impact (1-5)` (`Low 1-4`, `Medium 5-9`, `High 10-14`, `Critical 15-25`).

## Usage
- `/telos` — status & overall Current -> Ideal State alignment across 7 dimensions (`health`, `money`, `freedom`, `creative`, `relationships`, `rhythms`, `infrastructure`)
- `/telos view` — render full `TELOS.md`
- `/telos interview` — interactive calibration questions
- `/telos gap` — ranked largest Current -> Ideal gaps & dependency chain counts
- `/telos update <section> <entry>` — add an entry to `mission`, `goals`, `problems`, `challenges`, `strategies`, `beliefs`, `models`, `projects`, `sparks`, or `learned`
- `/telos dimension <name> <current%> <summary>` — update a dimension score
