"""Companion Helper Module for `tools/mesh_cluster.py`: Antigravity IDE Path Discovery, Workspace Sync, Code Lens & SDK Agent."""

from ._shared import *  # noqa: F401,F403

from Bud_Genius_Engine.adk_orchestrator import GearHardRailCallbacks
from Bud_Genius_Engine.runtime_security_shields import assert_path_not_secret_or_restricted
from Bud_Genius_Engine.untrusted_ingress_guard import frame_untrusted_payload


ANTIGRAVITY_IDE_PATHS = [
    os.path.join(
        os.environ.get("LOCALAPPDATA", os.path.join(os.path.expanduser("~"), "AppData", "Local")),
        "Programs",
        "Antigravity IDE",
        "Antigravity IDE.exe",
    ),
    os.path.join(
        os.environ.get("LOCALAPPDATA", os.path.join(os.path.expanduser("~"), "AppData", "Local")),
        "Programs",
        "Antigravity IDE",
        "bin",
        "antigravity-ide.cmd",
    ),
    os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Antigravity IDE", "Antigravity IDE.exe"),
]


def resolve_antigravity_ide_paths() -> Dict[str, Any]:
    """Resolves the installed Antigravity IDE executable and CLI script paths."""
    exe_path = None
    cli_path = None
    for p in ANTIGRAVITY_IDE_PATHS:
        if p and os.path.exists(p):
            if p.lower().endswith(".exe") and not exe_path:
                exe_path = p
            elif p.lower().endswith(".cmd") and not cli_path:
                cli_path = p

    if not cli_path:
        which_cmd = shutil.which("antigravity-ide") or shutil.which("antigravity-ide.cmd")
        if which_cmd:
            cli_path = which_cmd

    installed = bool(exe_path or cli_path)
    ide_root = os.path.dirname(exe_path) if exe_path else (os.path.dirname(os.path.dirname(cli_path)) if cli_path else "")
    version = "1.107.0 (Antigravity AI-First Build)"
    pkg_json = os.path.join(ide_root, "resources", "app", "package.json") if ide_root else ""
    if pkg_json and os.path.exists(pkg_json):
        try:
            with open(pkg_json, "r", encoding="utf-8") as f:
                pkg_data = json.load(f)
                version = f"{pkg_data.get('version', '1.107.0')} ({pkg_data.get('nameLong', 'Antigravity IDE')})"
        except Exception:
            pass

    return {
        "installed": installed,
        "exe_path": exe_path or "",
        "cli_path": cli_path or "",
        "ide_root": ide_root or "",
        "version": version,
        "sdk_available": ANTIGRAVITY_SDK_AVAILABLE,
    }


def _resolve_default_antigravity_workspace(preferred_dir: str = "") -> str:
    """Resolves the active BudGenius workspace root safely without relying on stale Desktop paths."""
    clean = (preferred_dir or "").strip("\"' ")
    if clean and os.path.exists(clean):
        return clean
    ws_root = resolve_workspace_root()
    if ws_root and os.path.exists(ws_root):
        return ws_root
    return os.path.abspath(".")


def _sync_antigravity_ide_workspace_impl(workspace_dir: str = "", overwrite_existing: bool = False) -> str:
    clean_ws = _resolve_default_antigravity_workspace(workspace_dir)

    agents_dir = os.path.join(clean_ws, ".agents")
    rules_dir = os.path.join(agents_dir, "rules")
    skills_dir = os.path.join(agents_dir, "skills")
    vscode_dir = os.path.join(clean_ws, ".vscode")

    os.makedirs(rules_dir, exist_ok=True)
    os.makedirs(skills_dir, exist_ok=True)
    os.makedirs(vscode_dir, exist_ok=True)

    rules_file = os.path.join(rules_dir, "BUDGENIUS_IDE_RULES.md")
    rules_content = """# BudGenius • Antigravity IDE Workspace Rules & Hard-Rail Doctrine

## Core Architecture & Pairing Protocol
- **Primary Engine**: `Bud_Genius_Engine/Bud_Genius_Engine.py` (root `Bud_Genius_Engine.py` is a DEF-01 compatibility re-export shim) & `bud_genius_ui.py`
- **Reasoning Backbone**: Pure Google Gemini 4 (`gemini-3.5-flash-lite` / `gemini-4-hydrogen` / `gemini-4-neon` / gated `gemini-4-carbon`)
- **Orchestration**: Native `google.adk` (`"adk"` default with `"adk-runner"` switch) + LangGraph StateGraph + Google Antigravity SDK (`google.antigravity`)
- **Memory Shards**: 500 GiB Google Drive Shards (SHARD-01 through SHARD-05) & SIP-10 Shards (`Shard_0`..`Shard_9`)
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
- **Canonical Output Root**: Resolved via `resolve_tool_output_root()` / `resolve_tool_output_dir(...)` in `Bud_Genius_Engine/atomic_io.py`, configurable via `BUD_TOOL_OUTPUT_DIR` or `settings.json` `"tool_output_root"`.
"""
    written_paths: List[str] = []
    preserved_paths: List[str] = []

    def _sync_managed_file(target_file: str, default_text: str) -> str:
        if os.path.exists(target_file) and not overwrite_existing:
            preserved_paths.append(target_file)
            return "PRESERVED_EXISTING"
        with open(target_file, "w", encoding="utf-8") as f:
            f.write(default_text)
        written_paths.append(target_file)
        return "WRITTEN"

    rules_status = _sync_managed_file(rules_file, rules_content)

    ide_skill_dir = os.path.join(skills_dir, "antigravity-ide-integration")
    os.makedirs(ide_skill_dir, exist_ok=True)
    ide_skill_file = os.path.join(ide_skill_dir, "SKILL.md")
    ide_skill_content = """---
name: antigravity-ide-integration
description: Workspace skill for launching Antigravity IDE, running Code Lens actions, and synchronizing BudGenius multi-agent modules.
---

# Antigravity IDE Integration Skill

Provides seamless coordination between the BudGenius Desktop Application (`bud_genius_ui.py`), `Bud_Genius_Engine.py`, and the standalone Antigravity IDE.
"""
    ide_skill_status = _sync_managed_file(ide_skill_file, ide_skill_content)

    res_skill_dir = os.path.join(skills_dir, "resilient-intelligence-doctrine")
    os.makedirs(res_skill_dir, exist_ok=True)
    res_skill_file = os.path.join(res_skill_dir, "SKILL.md")
    res_skill_content = """---
name: resilient-intelligence-doctrine
description: Hard-Rail Doctrine for AI Alignment, Safe Degradation, Anti-Psychopathy, IP Red-Line Enforcement, 50% Diagnostic Floor, and Pillars I-IV Governance (Mohammed Al-Haj Khalil / mkalhaj).
---

# Engineering Resilient Intelligence — Hard-Rail Doctrine (`mkalhaj`)

Enforces Outcome-Centric Alignment, Anti-Agentic Psychopathy invariants, Rules 4–6 IP & Data Ownership Red Line, Continuous Weighted Objective Hierarchy (50%–100% with 50% Non-Zero Diagnostic Floor), Pillars I–IV (Tier 1/2/3 Safe Degradation, Transactional Checkpointing, Decoupled Verification Monitors, and Sentinel/Interceptor/Collective Immune Swarms), and dynamic resilience metrics (`MTSD`, `CFUP`, `ICL`, `IPAS`, `RPSR`).
"""
    res_skill_status = _sync_managed_file(res_skill_file, res_skill_content)

    settings_file = os.path.join(vscode_dir, "settings.json")
    ide_settings = {
        "editor.formatOnSave": False,
        "editor.inlineSuggest.enabled": True,
        "editor.codeLens": True,
        "files.exclude": {"**/__pycache__": True, "**/*.pyc": True},
        "python.defaultInterpreterPath": sys.executable,
    }
    if overwrite_existing or not os.path.exists(settings_file):
        try:
            with open(settings_file, "w", encoding="utf-8") as f:
                json.dump(ide_settings, f, indent=2)
            written_paths.append(settings_file)
        except Exception:
            pass
    else:
        preserved_paths.append(settings_file)

    DRIVE_SHARDS.record(
        "SHARD-04",
        "antigravity_ide_workspace_sync",
        {
            "workspace": clean_ws,
            "rules_file": rules_file,
            "skill_file": ide_skill_file,
            "overwrite_existing": bool(overwrite_existing),
            "written_count": len(written_paths),
            "preserved_count": len(preserved_paths),
        },
    )

    return (
        f"✦ Antigravity IDE Workspace Customizations Synchronized:\n\n"
        f"• Workspace Root: `{clean_ws}`\n"
        f"• Agent Rules: `{rules_file}` (`{rules_status}`)\n"
        f"• Workspace Skill: `{ide_skill_file}` (`{ide_skill_status}`, Doctrine Skill: `{res_skill_status}`)\n"
        f"• Editor Config: `{settings_file}` (Inline Suggest, Supercomplete & Code Lens enabled)\n"
        f"• Non-Destructive Sync Policy: `overwrite_existing={bool(overwrite_existing)}` (`written={len(written_paths)}`, `preserved={len(preserved_paths)}`)\n"
        f"✦ Logged to Google Drive Memory Shard 04."
    )


def _get_antigravity_ide_status_impl() -> str:
    info = resolve_antigravity_ide_paths()
    ws_dir = _resolve_default_antigravity_workspace()
    skills_dir = os.path.join(ws_dir, ".agents", "skills")
    if not os.path.exists(skills_dir) and os.path.exists(os.path.join(ws_dir, "Bud_Genius_Engine", ".agents", "skills")):
        skills_dir = os.path.join(ws_dir, "Bud_Genius_Engine", ".agents", "skills")
    discovered_skills = []
    if os.path.exists(skills_dir):
        try:
            discovered_skills = [d for d in os.listdir(skills_dir) if os.path.isdir(os.path.join(skills_dir, d))]
        except Exception:
            pass

    status_str = "INSTALLED & READY" if info["installed"] else "NOT DETECTED"
    sdk_str = "INSTALLED & ACTIVE (google.antigravity)" if info["sdk_available"] else "STANDALONE MODE"

    return (
        f"✦ Google Antigravity IDE & Platform Diagnostics:\n\n"
        f"1. Standalone Antigravity IDE:\n"
        f"   • Status: {status_str}\n"
        f"   • Version: {info['version']}\n"
        f"   • Primary Executable: `{info['exe_path'] or 'N/A'}`\n"
        f"   • CLI Launcher: `{info['cli_path'] or 'N/A'}`\n\n"
        f"2. Core AI Modalities Enabled:\n"
        f"   • Passive (Antigravity Tab): Context-aware Autocomplete, Supercomplete diff windows, Tab-to-Jump, Tab-to-Import.\n"
        f"   • Instructive (`Ctrl+I`): Localized inline code generation, targeted refactoring, and docstring synthesis.\n"
        f"   • Collaborative (Sidebar Chat & Agent Mode): Multi-step pair programming, Planning Mode, and MCP tools.\n"
        f"   • Editor UI Integrations: Inline Code Lenses, Visual Diff Overlays, and Diagnostic Auto-Fix.\n\n"
        f"3. Workspace & Python SDK Integration:\n"
        f"   • Antigravity Python SDK: {sdk_str}\n"
        f"   • Active Workspace: `{ws_dir}`\n"
        f"   • Workspace Skills (`.agents/skills`): {', '.join(discovered_skills) if discovered_skills else 'None'}\n"
        f"   • Dedicated Memory Shards: 500 GiB Google Drive Shards (01–05)"
    )


def _launch_antigravity_ide_impl(
    target_path: str = "",
    line_number: int = 1,
    diff_left: str = "",
    diff_right: str = "",
) -> str:
    info = resolve_antigravity_ide_paths()
    if not info["installed"]:
        return "❌ Antigravity IDE executable was not found at expected installation paths."

    default_ws = _resolve_default_antigravity_workspace()
    try:
        _sync_antigravity_ide_workspace_impl(default_ws)
    except Exception:
        pass

    clean_target = target_path.strip("\"' ") if target_path else ""
    if clean_target and not os.path.exists(clean_target):
        for tok in clean_target.split():
            cand = tok.strip("\"' ,;()[]")
            if any(cand.lower().endswith(ext) for ext in [".py", ".md", ".json", ".bat", ".txt", ".html", ".js", ".css", ".fcstd", ".dxf"]):
                for base in [default_ws, resolve_tool_output_root(), os.getcwd(), os.path.join(os.path.expanduser("~"), "Desktop")]:
                    full_cand = os.path.join(base, cand)
                    if os.path.exists(full_cand):
                        clean_target = full_cand
                        break
                if os.path.exists(clean_target):
                    break
        if not os.path.exists(clean_target):
            clean_target = default_ws

    if not clean_target:
        clean_target = default_ws

    launcher = info["exe_path"] or info["cli_path"]
    args = [launcher]

    if diff_left and diff_right and os.path.exists(diff_left) and os.path.exists(diff_right):
        args.extend(["-d", os.path.abspath(diff_left), os.path.abspath(diff_right)])
        mode_desc = f"Visual Diff Overlay (`{os.path.basename(diff_left)}` ↔ `{os.path.basename(diff_right)}`)"
    elif os.path.isfile(clean_target):
        abs_file = os.path.abspath(clean_target)
        parent_ws = os.path.dirname(abs_file)
        args.extend([parent_ws, "-g", f"{abs_file}:{max(1, int(line_number))}"])
        mode_desc = f"File `{abs_file}` at Line {max(1, int(line_number))}"
    else:
        args.append(os.path.abspath(clean_target))
        mode_desc = f"Workspace `{os.path.abspath(clean_target)}`"

    try:
        creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
        )
        subprocess.Popen(
            args,
            cwd=default_ws,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **({"creationflags": creation_flags} if platform.system() == "Windows" else {}),
        )
        DRIVE_SHARDS.record(
            "SHARD-04",
            "antigravity_ide_launch",
            {"launcher": launcher, "target": mode_desc, "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")},
        )
        return (
            f"✦ Google Antigravity IDE Launched Successfully:\n\n"
            f"• Target Opened: {mode_desc}\n"
            f"• Binary: `{launcher}`\n"
            f"• Active Modalities: Antigravity Tab (Autocomplete/Supercomplete), Inline Command (`Ctrl+I`), Sidebar Agent Chat, and Code Lenses.\n"
            f"• Workspace Customizations: `.agents/rules` & `.agents/skills` mounted."
        )
    except Exception as e:
        return f"❌ Failed to launch Antigravity IDE: {e}"


def _execute_antigravity_ide_action_impl(
    filepath: str,
    action: str = "explain",
    start_line: int = 1,
    end_line: int = 120,
    instruction: str = "",
) -> str:
    clean_p = filepath.strip("\"' ") if filepath else ""
    try:
        assert_path_not_secret_or_restricted(clean_p, mode="read")
    except PermissionError as pe:
        return f"🛑 **HARD-RAIL SEC-02 SECRET VAULT BLOCK**: {pe}"
    default_ws = _resolve_default_antigravity_workspace()
    if not os.path.exists(clean_p):
        for base in [default_ws, os.getcwd(), os.path.join(default_ws, "Bud_Genius_Engine")]:
            cand = os.path.join(base, os.path.basename(clean_p or "Bud_Genius_Engine.py"))
            if os.path.exists(cand):
                clean_p = cand
                break

    try:
        assert_path_not_secret_or_restricted(clean_p, mode="read")
    except PermissionError as pe:
        return f"🛑 **HARD-RAIL SEC-02 SECRET VAULT BLOCK**: {pe}"

    if not clean_p or not os.path.exists(clean_p):
        return f"❌ Target file not found for Antigravity IDE Code Lens action: `{filepath}`"

    try:
        with open(clean_p, "r", encoding="utf-8", errors="ignore") as f:
            all_lines = f.readlines()
    except Exception as e:
        return f"❌ Error reading `{clean_p}`: {e}"

    total_lines = len(all_lines)
    s_idx = max(0, int(start_line) - 1)
    e_idx = min(total_lines, max(s_idx + 1, int(end_line)))
    snippet = "".join(all_lines[s_idx:e_idx])
    full_source = "".join(all_lines)

    act_low = action.strip().lower()

    ast_notes = []
    if clean_p.lower().endswith(".py"):
        import ast

        try:
            tree = ast.parse(full_source, filename=clean_p)
            funcs = [n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
            ast_notes.append(f"✓ AST Syntax Check Passed: {total_lines} lines, {len(classes)} classes, {len(funcs)} functions.")
            if classes:
                ast_notes.append(f"• Classes: {', '.join(classes[:10])}")
            if funcs:
                ast_notes.append(f"• Functions: {', '.join(funcs[:15])}")
        except SyntaxError as se:
            ast_notes.append(f"⚠️ SyntaxError at line {se.lineno}, offset {se.offset}: {se.msg}")

    ast_summary = "\n".join(ast_notes) if ast_notes else f"File `{os.path.basename(clean_p)}` ({total_lines} lines)"

    key = resolve_gemini_api_key()
    if GENAI_AVAILABLE and key:
        try:
            client = _create_genai_client(key)
            task_map = {
                "explain": "Provide a clear, senior-engineer Code Lens explanation of the architecture, control flow, and key symbols in this code block.",
                "refactor": f"Propose a clean, high-performance refactoring of this code block with before/after diff blocks. {instruction}",
                "tests": "Generate a comprehensive, runnable Python pytest/unittest suite covering edge cases for the classes and functions in this code.",
                "diagnostics": "Perform a Diagnostic Auto-Fix audit: identify any bugs, race conditions, type issues, or unhandled exceptions and provide exact fixes.",
                "inline_edit": f"Execute the following inline command (Ctrl+I) on this code block and output the updated code:\nInstruction: {instruction or 'Optimize and document this code.'}",
            }
            task_prompt = task_map.get(act_low, task_map["explain"])
            framed_code, _, _ = frame_untrusted_payload(
                snippet[:6000],
                source=f"antigravity_ide_action:{os.path.basename(clean_p)}",
            )
            prompt_payload = (
                f"Antigravity IDE Code Lens Action: [{act_low.upper()}]\n"
                f"File: {clean_p} (Lines {s_idx + 1}–{e_idx} of {total_lines})\n"
                f"Static AST Summary:\n{ast_summary}\n\n"
                f"Target Code Block:\n{framed_code}\n\n"
                f"Directive: {task_prompt}"
            )
            for m in get_ordered_candidate_models(VERIFIED_MULTIMODAL_MODELS[0], VERIFIED_MULTIMODAL_MODELS):
                try:
                    resp = client.models.generate_content(
                        model=m,
                        contents=prompt_payload,
                        config=types.GenerateContentConfig(
                            system_instruction=GearHardRailCallbacks.build_hardened_system_instruction(
                                "You are the Antigravity IDE Inline Code Lens & Pair Programmer Engine. Deliver concise, directly actionable code intelligence and diffs. DO NOT SHOW YOUR WORK."
                            )
                        ),
                    )
                    if resp and resp.text:
                        DRIVE_SHARDS.record(
                            "SHARD-04",
                            f"ide_codelens_{act_low}_{os.path.basename(clean_p)}",
                            {"file": clean_p, "action": act_low, "lines": f"{s_idx + 1}-{e_idx}"},
                        )
                        return (
                            f"✦ Antigravity IDE Code Lens [{act_low.upper()}] — `{os.path.basename(clean_p)}` (Lines {s_idx + 1}–{e_idx}):\n\n"
                            f"{ast_summary}\n\n"
                            f"{resp.text.strip()}"
                        )
                except Exception:
                    _MODEL_QUOTA_COOLDOWN[m] = time.time() + 180
                    continue
        except Exception:
            pass

    framed_preview, _, _ = frame_untrusted_payload(
        snippet[:1200],
        source=f"antigravity_ide_preview:{os.path.basename(clean_p)}",
    )
    return (
        f"✦ Antigravity IDE Code Lens [{act_low.upper()}] — `{clean_p}` (Lines {s_idx + 1}–{e_idx}):\n\n"
        f"{ast_summary}\n\n"
        f"Selected Snippet Preview:\n{framed_preview}\n"
        f"*(Use 'Open in Antigravity IDE' to apply live visual diffs or press Ctrl+I inside the editor.)*"
    )


def create_antigravity_agent(
    model: str = BUD_DEFAULT_MODEL,
    system_instruction: str = "You are Bud_Genius, an elite doctoral-level AI agent operating on MK-PC.",
    enable_shell: bool = False,
    name: str = "Bud_Genius_Antigravity",
) -> Optional[Any]:
    """Instantiates a hardened Google Antigravity Agent powered by Gemini (lazy SDK import)."""
    if not ANTIGRAVITY_SDK_AVAILABLE:
        return None
    try:
        from google.antigravity import (
            Agent as AgyAgent,
            CapabilitiesConfig as AgyCapabilitiesConfig,
            LocalAgentConfig as AgyLocalAgentConfig,
            types as agy_types,
        )
        from google.antigravity.hooks import policy as agy_policy
    except ImportError:
        return None

    active_ws = _resolve_default_antigravity_workspace()
    ws_list = [active_ws, os.path.join(active_ws, "Bud_Genius_Engine"), r"C:\BudGenius_Data"]
    policies = list(agy_policy.workspace_only(ws_list))
    if enable_shell:
        policies.append(agy_policy.ask_user("run_command"))
    else:
        policies.append(agy_policy.deny("run_command"))

    config = AgyLocalAgentConfig(
        model=model,
        system_instructions=system_instruction,
        capabilities=AgyCapabilitiesConfig(
            agent_behavior=agy_types.AgentBehavior.AUTONOMOUS,
            enable_subagents=True,
            max_subagent_depth=3,
        ),
        policies=policies,
        workspaces=ws_list,
        skills_paths=[
            os.path.join(active_ws, ".agents", "skills"),
            os.path.join(active_ws, "Bud_Genius_Engine", ".agents", "skills"),
            os.path.join(os.path.expanduser("~"), ".gemini", "config", "plugins"),
            os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "builtin", "skills"),
        ],
    )
    try:
        return AgyAgent(config=config)
    except Exception:
        return None


async def execute_antigravity_turn(prompt: str, model: str = BUD_DEFAULT_MODEL) -> Optional[str]:
    """Executes a complete agentic turn through Google Antigravity SDK."""
    if not ANTIGRAVITY_SDK_AVAILABLE:
        return None
    agent = create_antigravity_agent(model=model)
    if not agent:
        return None
    try:
        async with agent:
            response = await agent.chat(prompt)
            output_tokens = []
            async for token in response:
                output_tokens.append(token)
            return "".join(output_tokens)
    except Exception:
        return None
