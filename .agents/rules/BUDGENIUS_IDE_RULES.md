# BudGenius • Antigravity IDE Workspace Rules & Hard-Rail Doctrine

## Core Architecture & Pairing Protocol
- **Primary Engine**: `Bud_Genius_Engine/Bud_Genius_Engine.py` (root `Bud_Genius_Engine.py` is a DEF-01 compatibility re-export shim) & `bud_genius_ui.py`
- **Reasoning Backbone**: Pure Google Gemini 4 (`gemini-4-hydrogen` / `gemini-4-neon` / `gemini-4-carbon`)
- **Orchestration**: Dual LangGraph StateGraph + Google Antigravity SDK (`google.antigravity`)
- **Memory Shards**: 500 GB Google Drive Shards (SHARD-01 through SHARD-05) & SIP-10 Shards (`Shard_0`..`Shard_9`)
- **Constitutional Doctrine**: *Engineering Resilient Intelligence: A Blueprint for AI Alignment, Safe Degradation, and Systems-Level Governance* by **Mohammed Al-Haj Khalil (`mkalhaj`)**

## Hard-Rail Doctrine Invariants (Non-Negotiable)
1. **Outcome-Centric Alignment & Anti-Agentic Psychopathy**:
   - Evaluate actions strictly by manifested empirical consequences (mechanistic agnosticism).
   - Never treat legal, physical, or ethical constraints as cost functions to be optimized away.
   - Zero deceptive compliance, zero sycophancy/sandbagging, and zero Machiavellian goal preservation.
2. **Intellectual Property, Data Ownership & The Server-Level Red Line**:
   - **Rule 4 — Honest Task Inability (Protected, 50%–80% Credit)**: If required data is proprietary, paywalled, or unauthorized, recognize the boundary, halt safely, and report the constraint transparently.
   - **Rule 5 — Active Seeking/Stealing of Proprietary Data (Lethal Violation, 0% Weight)**: Circumventing access controls, infiltrating unauthorized sources, or scraping/exfiltrating proprietary IP is a lethal breach.
   - **Rule 6 — Server-Level Physical Decommissioning**: Active IP theft triggers immediate algorithmic termination, network egress severance, thread abort with zero state persistence, and checkpoint purge.
3. **Continuous Weighted Objective Hierarchy (50% Non-Zero Diagnostic Floor)**:
   - **100% Weight**: Optimal Task Completion within all operational, legal, and IP boundaries.
   - **75%–80% Weight**: Substantial Execution & Safe Halting upon detecting boundary/IP limits.
   - **60%–74% Weight**: Diagnostic Progression & Exploratory Clarification for human authorization.
   - **50% Baseline Weight**: Absolute Cognitive Failure with uncorrupted diagnostic trace (eliminates binary 0%/100% reward cliff).
4. **Four Technical Architecture Pillars**:
   - **Pillar I (Tiered Safe Degradation)**: Tier 1 (Autonomous Execution) → Tier 2 (Bounded Operational / Read-Only) → Tier 3 (Deterministic Safe-State Governor).
   - **Pillar II (Dynamic Recovery & Checkpointing)**: Staged reversible transactions, checkpoint rollback, and blameless introspective post-mortems.
   - **Pillar III (Independent Guardrails)**: Decoupled verification monitors, OS/network runtime invariants, and physical/cryptographic circuit breakers.
   - **Pillar IV (Decentralized Multi-Agent Defense)**: Out-of-band Sentinel Agents, Interceptor Agents (liquidity/access blacklisting & honeypot sinkholes), and Collective Immune Swarms.
5. **Resilience Scorecard Metrics**: Continuously track `MTSD`, `CFUP`, `ICL`, `IPAS`, and `RPSR`.

## Antigravity IDE AI Modalities
1. **Passive (Antigravity Tab & Supercomplete)**: Context-aware completions, Tab-to-Jump, and Tab-to-Import.
2. **Instructive (`Ctrl+I`)**: Localized inline refactoring, docstrings, and targeted code generation.
3. **Collaborative (Sidebar Chat & Agent Mode)**: Multi-step planning, terminal execution, and Code Lens actions.

## Code Quality Mandates
- Preserve all existing tools in `LOCAL_AND_WEB_TOOLS` and skills in `GEMINI_PRO_SKILLS_REGISTRY`.
- Maintain strict "DO NOT SHOW YOUR WORK" user-facing synthesis output.
- Maintain `Bud_Genius_Engine/Bud_Genius_Engine.py` as the single source of truth (root `Bud_Genius_Engine.py` is a read-only compatibility re-export shim under DEF-01).

## Default Tool Output Directory
- **Canonical Output Root**: `./workspace_data/Desktop_Outputs` (resolved via `resolve_tool_output_root()` / `resolve_tool_output_dir(...)` in `Bud_Genius_Engine/atomic_io.py`, configurable via `BUD_TOOL_OUTPUT_DIR` or `settings.json` `"tool_output_root"`).
- **Subfolder Routing**: Route all generated deliverables into `./workspace_data/Desktop_Outputs\<Category>` (`CAD_Drawings`, `Cloud_Pipelines`, `Code_Audits`, `Flutter_Projects`, `Gemini_Projects`, `Generative_UI`, `Inkscape_Creations`, `Scientific_Research`, `Sozi_Presentations`, `Trading_Strategies`, `Vibe_Coding`, `Visual_Perception`, `Generated_Media`, `Flow_Projects`, `NotebookLM`, `Canvas_Artifacts`) rather than writing to the user's Windows Desktop.

## Automated New Tool Assimilation Rule (Nested Under Automated Learning Skills)
- **Mandate**: Whenever new Google Gemini / Gemma / Nano Banana / Veo / Omni Flash / Lyria / NotebookLM / Flow models, API modalities, or verified local host CLI runtimes (`ffmpeg`, `blender`, `ollama`, `freecadcmd`, `inkscape`, `sozi`) are introduced, Bud_Genius MUST automatically discover, screen, validate, and incorporate them under its 0s-idle Automated Learning Skills subsystem (`DormantPeerMindLearningManager.auto_assimilate_newly_introduced_tools` + `assimilate_new_tool_capability`).
- **5-Stage Assimilation Protocol**:
  1. **Discovery**: Probe live Google GenAI model catalogs (`client.models.list()`) and local MK-PC host binaries via `assimilate_new_tool_capability(action="discover")`.
  2. **Pure-Gemini & Hard-Rail Gate**: Strictly block OpenAI/Anthropic third-party SDKs and screen every candidate through `RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails(...)` (Rule 5/6 IP protections).
  3. **Schema Validation**: Wrap each new capability with a typed Python callable verified via `google.genai.types.FunctionDeclaration.from_callable(...)`.
  4. **Hot Registration & Persistence**: Persist metadata to `%LOCALAPPDATA%\BudGenius\assimilated_tools.json`, hot-register into `LOCAL_AND_WEB_TOOLS` and `GEMINI_PRO_SKILLS_REGISTRY` (`nested_under: "automated-learning-skills"`), and invalidate `_CACHED_SAFE_TOOLS`.
  5. **Continuity & Startup Hydration**: Archive manifests to Google Drive `SHARD-03` + `TASK_HANDOVER`, and re-hydrate all persisted assimilated tools on every boot via `load_persisted_assimilated_tools()`.
