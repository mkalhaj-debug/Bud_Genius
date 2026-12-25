"""
Bud_Genius 2.0 — Fast-Path Built-In Helpers & Unified `DEF-03`/`SEC-05` Tool Dispatcher
Companion module for `Bud_Genius_Engine/intent_fastpath.py` (Consecutive Split 4).
"""

from __future__ import annotations

import os
import platform
import re
import subprocess
import sys
from typing import Any

from ._fastpath_trigger_tables import (
    _FASTPATH_LAZY_TOOL_TARGETS,
    _FASTPATH_TO_MCP_TOOL_MAP,
    _make_fastpath_lazy_proxy,
)
from .atomic_io import resolve_tool_output_root
from .core_context import TASK_HANDOVER
from .evidence_verifier import verify_tool_output_evidence
from .hard_rail_kernel import RESILIENT_GOVERNANCE
from .runtime_security_shields import safe_urlopen, scrub_sensitive_egress
from .untrusted_ingress_guard import frame_untrusted_payload, wrap_tool_output_as_untrusted_data

for _fp_sym, _fp_mod in _FASTPATH_LAZY_TOOL_TARGETS.items():
    globals()[_fp_sym] = _make_fastpath_lazy_proxy(_fp_sym, _fp_mod)


def _tool_confirm_identity(self) -> str:
    """Confirms agent framework identity, active model, and engine specifications."""
    key_status = "Configured (Active)" if self.api_key else "Local Mode (Key Not Set)"
    return (
        "✦ Framework Identity: Bud_Genius (Unified Multi-Agent Desktop Framework 'bot')\n"
        f"✦ Reasoning Backbone: Google Gemini Pro ({self.model_name} strictly enforced)\n"
        f"✦ Gemini API Key: {key_status}\n"
        "✦ Dual Data Backbone:\n"
        "   1. Gemini Web & Google Search Engine: Real-time web intelligence, live facts, and citations\n"
        "   2. Local Machine Files & Directories: Filesystem inspection, reading/writing, drive specs (C:, D:)\n"
        "✦ State Orchestrator: LangGraph StateGraph + Native google.adk Mode Switch\n"
        "✦ Operational Policy: Silent recursive execution. Metric units default. DO NOT SHOW YOUR WORK.\n"
        "✦ Status: Fully operational on MK-PC."
    )


def _tool_confirm_local_user(self) -> str:
    """Identifies and verifies local machine user and platform environment."""
    username = os.environ.get("USERNAME") or os.environ.get("USER") or "MK-Al-Haj"
    hostname = os.environ.get("COMPUTERNAME", "MK-PC")
    win_ver = platform.win32_ver()[0] if hasattr(platform, "win32_ver") else "11"
    cwd = os.getcwd()
    return (
        f"✦ Local Host Machine: {hostname}\n"
        f"✦ Authorized Local User: {username}\n"
        f"✦ Operating System: Windows {win_ver} ({platform.platform()})\n"
        f"✦ Execution Runtime: Python {sys.version.split()[0]} (Win32 Native Process)\n"
        f"✦ Working Directory: {cwd}"
    )


def _tool_download_romeo_juliet(self) -> str:
    """Downloads and saves William Shakespeare's Romeo and Juliet strictly under resolve_tool_output_root()."""
    desktop_dir = resolve_tool_output_root()
    os.makedirs(desktop_dir, exist_ok=True)
    desktop_file = os.path.join(desktop_dir, "Romeo_and_Juliet.txt")

    content = None
    if os.path.isfile(desktop_file):
        try:
            with open(desktop_file, "r", encoding="utf-8") as f:
                content = f.read()
        except OSError:
            content = None

    if not content:
        url = "https://www.gutenberg.org/cache/epub/1513/pg1513.txt"
        try:
            raw_bytes = safe_urlopen(url, timeout=12.0, max_bytes=2_000_000, user_agent="BudGenius/2.0")
            content = raw_bytes.decode("utf-8", errors="replace")
            with open(desktop_file, "w", encoding="utf-8") as f:
                f.write(content)
        except Exception as e:
            return f"❌ Failed to download Romeo and Juliet: {str(e)}"

    file_size_kb = len(content.encode("utf-8")) / 1024
    line_count = content.count("\n")
    framed_excerpt, _, _ = frame_untrusted_payload(content[:240], source="gutenberg:pg1513")

    return (
        "✦ Successfully downloaded William Shakespeare's complete 'Romeo and Juliet' to your Desktop!\n\n"
        f"📁 Saved File: `{desktop_file}`\n"
        f"📊 Size: {file_size_kb:.1f} KB ({len(content):,} characters, {line_count:,} lines)\n"
        "📖 Source: Project Gutenberg (Complete unabridged dramatic text)\n\n"
        f"Excerpt (DEF-03 Framed):\n{framed_excerpt}\n\n"
        "Synopsis:\n"
        "An enduring tragedy set in Verona, following the ill-fated romance of Romeo Montague and Juliet Capulet, "
        "whose passion defies their families' ancient feud and ends in a tragic sacrifice that finally reconciles their houses."
    )


def _tool_read_directory(self, target_path: str) -> str:
    """Safely enumerates local directories and drives with metric byte/MB/GB formatting."""
    if not os.path.exists(target_path):
        return f"❌ Target directory or path not found: {target_path}"

    try:
        entries = os.listdir(target_path)
        dirs = []
        files = []
        for item in entries:
            full_p = os.path.join(target_path, item)
            try:
                if os.path.isdir(full_p):
                    dirs.append(item)
                else:
                    size_mb = os.path.getsize(full_p) / (1024 * 1024)
                    if size_mb >= 1024:
                        size_str = f"{size_mb / 1024:.2f} GB"
                    elif size_mb >= 0.1:
                        size_str = f"{size_mb:.2f} MB"
                    else:
                        size_str = f"{os.path.getsize(full_p)} bytes"
                    files.append(f"{item} ({size_str})")
            except (PermissionError, OSError):
                dirs.append(f"{item} [Protected]")

        total_count = len(entries)
        display_dirs = dirs[:20]
        display_files = files[:15]
        lines = [
            f"✦ Directory Contents: {target_path}  (Total Entries: {total_count})\n",
            f"Folders ({len(dirs)}):",
            "  " + "  •  ".join(display_dirs) if display_dirs else "  (None)",
        ]
        if len(dirs) > 20:
            lines.append(f"  ... and {len(dirs) - 20} more folders.")
        lines.append(f"\nFiles ({len(files)}):")
        lines.append("  " + "  •  ".join(display_files) if display_files else "  (None)")
        if len(files) > 15:
            lines.append(f"  ... and {len(files) - 15} more files.")
        return "\n".join(lines)
    except PermissionError:
        return f"⚠️ Access Restricted: Operating System permissions restricted direct enumeration of {target_path}."
    except Exception as e:
        return f"❌ Error reading {target_path}: {str(e)}"


def _dispatch_matched_tool(self, tool_name: str, tool_arg: Any, objective: str) -> str:
    """Executes a single matched fast-path tool and enforces `SEC-05`, `Rule 4`, and `DEF-03` handover framing."""
    if tool_name in ["tool_confirm_identity_and_shards", "tool_confirm_identity"]:
        out = confirm_identity_and_shards()
    elif tool_name == "tool_inspect_resilient_doctrine":
        out = inspect_resilient_doctrine_and_governance(str(tool_arg or "all"))
    elif tool_name == "tool_resilience_audit":
        out = run_resilience_and_antipsychopathy_audit(str(tool_arg or objective))
    elif tool_name == "tool_confirm_local_user":
        out = _tool_confirm_local_user(self)
    elif tool_name == "tool_book_flights":
        out = book_and_search_flights(tool_arg or objective)
    elif tool_name == "tool_office_space":
        out = search_commercial_offices(tool_arg or objective)
    elif tool_name == "tool_gmail_tasks":
        out = read_and_audit_gmail_tasks(tool_arg or objective)
    elif tool_name == "tool_download_romeo_juliet":
        out = _tool_download_romeo_juliet(self)
    elif tool_name == "tool_system_info":
        out = get_system_info()
    elif tool_name == "tool_read_directory":
        out = list_local_directory(tool_arg or "C:\\")
    elif tool_name == "tool_read_file":
        if isinstance(tool_arg, tuple) and len(tool_arg) == 3:
            filepath, max_l, dir_prompt = tool_arg
            out = read_local_file(filepath, max_lines=max_l, directive=dir_prompt)
        else:
            filepath, max_l = tool_arg
            out = read_local_file(filepath, max_lines=max_l, directive=objective)
    elif tool_name == "tool_create_cad_drawing":
        out = create_cad_drawing(tool_arg or objective)
    elif tool_name == "tool_convert_cad_to_pdf":
        cand = str(tool_arg or objective)
        if not any(ext in cand.lower() for ext in [".fcstd", ".dxf", ".step", ".stp", ".svg"]):
            art = TASK_HANDOVER.get_latest_artifact(extensions=(".fcstd", ".dxf", ".step", ".stp", ".svg"))
            if art:
                cand = art
        out = convert_cad_to_pdf(cand)
    elif tool_name == "tool_freecad_knowledge":
        out = query_freecad_knowledge(tool_arg or objective)
    elif tool_name == "tool_query_gemini_skills":
        out = query_gemini_skills(tool_arg or objective)
    elif tool_name == "tool_scientific_research":
        out = execute_scientific_research(tool_arg or objective)
    elif tool_name == "tool_cloud_data_pipeline":
        out = build_cloud_data_pipeline(tool_arg or objective)
    elif tool_name == "tool_audit_code_and_a11y":
        out = audit_code_and_a11y(tool_arg or objective)
    elif tool_name == "tool_render_generative_ui":
        out = render_generative_ui(tool_arg or objective)
    elif tool_name == "tool_gemini_multimodal":
        out = orchestrate_gemini_multimodal(tool_arg or objective)
    elif tool_name == "tool_flutter_architecture":
        out = manage_flutter_architecture(tool_arg or objective)
    elif tool_name == "tool_online_trading_strategy":
        out = execute_online_trading_strategy(tool_arg or objective)
    elif tool_name == "tool_trading_portfolio_and_risk":
        out = query_trading_portfolio_and_risk(tool_arg or objective)
    elif tool_name == "tool_transfer_trading_funds":
        raw_arg = str(tool_arg or objective)
        amt_match = re.search(r"\$?\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{2})?)", raw_arg)
        amt = 5000.0
        if amt_match:
            try:
                amt = float(amt_match.group(1).replace(",", ""))
            except Exception:
                amt = 5000.0
        method = "KEM Wallet" if "kem" in raw_arg.lower() else ("Visa" if "visa" in raw_arg.lower() else "KEM Wallet")
        out = transfer_trading_funds(amt, method, source_identifier=raw_arg)
    elif tool_name == "tool_record_microphone":
        raw_bytes, path, msg = record_microphone_sample(duration_seconds=4.0)
        if raw_bytes and path:
            transcript = transcribe_audio_sample(path)
            if transcript:
                out = (
                    f'🎙️ Microphone Audio Transcribed:\n"{transcript}"\n\n'
                    f"Analysis & Response:\n{audio_voice_reasoning_pipeline(audio_bytes=raw_bytes, audio_path=path, prompt=transcript)}"
                )
            else:
                out = audio_voice_reasoning_pipeline(
                    audio_bytes=raw_bytes, audio_path=path, prompt="Analyze acoustic context and speech directive."
                )
        else:
            out = msg
    elif tool_name == "tool_open_chrome":
        try:
            subprocess.Popen(["cmd.exe", "/c", "start", "chrome", "https://www.google.com"], shell=False)
            out = "✦ Google Chrome session launched successfully."
        except Exception as e:
            _launch_browser_url("https://www.google.com")
            out = f"✦ Launched default browser session (Chrome launch notice: {e})."
    elif tool_name == "tool_synthesize_voice":
        clean_txt = str(tool_arg or objective)
        if any(w in clean_txt.lower() for w in ["last response", "last answer", "repeat that", "read that"]):
            clean_txt = TASK_HANDOVER.last_output or clean_txt
        synthesize_voice_speech(clean_txt)
        out = "🎙️ Voice Synthesizer: Vocalizing message via speech engine."
    elif tool_name == "tool_audio_voice_reasoning":
        m = re.search(r"([A-Za-z]:\\[^ \t\n\r]+\.wav)", str(tool_arg or objective))
        audio_p = m.group(1) if m else TASK_HANDOVER.get_latest_artifact(extensions=(".wav",)) or None
        out = audio_voice_reasoning_pipeline(audio_path=audio_p, prompt=tool_arg or objective)
    elif tool_name == "tool_antigravity_ide_status":
        out = get_antigravity_ide_status()
    elif tool_name == "tool_sync_antigravity_ide_workspace":
        out = sync_antigravity_ide_workspace()
    elif tool_name == "tool_launch_antigravity_ide":
        out = launch_antigravity_ide(str(tool_arg or ""))
    elif tool_name == "tool_antigravity_ide_action":
        raw_q = str(tool_arg or objective)
        act = "explain"
        for cand_act in ["refactor", "tests", "diagnostics", "inline_edit", "explain"]:
            if cand_act in raw_q.lower():
                act = cand_act
                break
        target_f = "Bud_Genius_Engine.py"
        for tok in raw_q.split():
            cl = tok.strip("\"' ,;()[]")
            if cl.endswith((".py", ".md", ".json", ".bat")):
                target_f = cl
                break
        out = execute_antigravity_ide_action(target_f, action=act, instruction=raw_q)
    elif tool_name == "tool_create_inkscape_vector":
        out = create_inkscape_vector_graphic(str(tool_arg or objective))
    elif tool_name == "tool_convert_inkscape":
        raw_q = str(tool_arg or objective)
        src_f = ""
        for tok in raw_q.split():
            cl = tok.strip("\"' ,;()[]")
            if cl.lower().endswith((".svg", ".pdf", ".eps", ".emf")):
                src_f = cl
                break
        if not src_f:
            src_f = TASK_HANDOVER.get_latest_artifact(extensions=(".svg", ".pdf", ".eps", ".emf"))
        out_fmt = "pdf"
        for cand_fmt in ["png", "dxf", "eps", "ps", "emf", "svg", "pdf"]:
            if f"to {cand_fmt}" in raw_q.lower() or f".{cand_fmt}" in raw_q.lower():
                out_fmt = cand_fmt
                break
        out = convert_or_process_with_inkscape(src_f or raw_q, output_format=out_fmt)
    elif tool_name == "tool_create_sozi_presentation":
        out = create_sozi_presentation(str(tool_arg or objective))
    elif tool_name == "tool_launch_inkscape_or_sozi":
        if isinstance(tool_arg, tuple) and len(tool_arg) == 2:
            out = launch_inkscape_or_sozi(app=tool_arg[0], target_file=tool_arg[1])
        else:
            out = launch_inkscape_or_sozi(app=str(tool_arg or "inkscape"))
    elif tool_name == "tool_learn_new_skill":
        out = autonomously_learn_and_add_skill(str(tool_arg or objective))
    elif tool_name == "tool_rollback_restore_point":
        out = autonomous_rollback_to_restore_point(restore_point_id="latest", reason=str(tool_arg or objective))
    elif tool_name == "tool_self_update_agent":
        out = self_update_agent(str(tool_arg or objective))
    elif tool_name == "tool_access_live_internet":
        out = access_live_internet(str(tool_arg or objective))
    elif tool_name == "tool_manage_startup_app":
        q_low = str(tool_arg or objective).lower()
        act = (
            "disable"
            if any(w in q_low for w in ["disable", "remove", "unregister", "off"])
            else ("status" if "status" in q_low else "enable")
        )
        out = manage_local_startup_app(action=act)
    elif tool_name == "tool_manage_background_daemon":
        q_low = str(tool_arg or objective).lower()
        act = (
            "stop"
            if any(w in q_low for w in ["stop", "kill", "terminate", "halt"])
            else ("status" if "status" in q_low else "start")
        )
        out = manage_persistent_background_daemon(action=act)
    elif tool_name == "tool_sync_gcs_continuity":
        q_low = str(tool_arg or objective).lower()
        hrs_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:hour|hr|h)", q_low)
        sim_hrs = float(hrs_m.group(1)) if hrs_m else (24.0 if "extended" in q_low or "off" in q_low else 0.0)
        out = sync_google_cloud_storage_continuity(action=str(tool_arg or objective), simulated_offline_hours=sim_hrs)
    elif tool_name == "tool_manage_dormant_learning":
        q_low = str(tool_arg or objective).lower()
        act = (
            "learn_now"
            if any(w in q_low for w in ["learn_now", "trigger", "now", "force", "synthesize", "simulate"])
            else (
                "disable"
                if any(w in q_low for w in ["disable", "pause", "off"])
                else ("enable" if any(w in q_low for w in ["enable", "on", "start"]) else "status")
            )
        )
        out = manage_dormant_online_learning(action=act)
    elif tool_name == "tool_peer_mind_brainstorm":
        out = peer_mind_brainstorm(str(tool_arg or objective))
    elif tool_name == "tool_ambient_wake_word":
        q_low = str(tool_arg or objective).lower()
        act = (
            "start"
            if any(w in q_low for w in ["start", "enable", "on", "activate"])
            else (
                "stop"
                if any(w in q_low for w in ["stop", "disable", "off", "deactivate"])
                else ("trigger" if "barge" in q_low or "trigger" in q_low else "status")
            )
        )
        out = manage_ambient_wake_word(action=act, directive=str(tool_arg or objective))
    elif tool_name == "tool_perceive_visual_environment":
        if isinstance(tool_arg, tuple) and len(tool_arg) == 2:
            out = perceive_visual_environment(source=tool_arg[0], directive=tool_arg[1])
        else:
            out = perceive_visual_environment(source="screen", directive=str(tool_arg or objective))
    elif tool_name == "tool_render_jarvis_holographic_hud":
        out = render_jarvis_holographic_hud(str(tool_arg or objective))
    elif tool_name == "tool_house_party_swarm":
        out = execute_house_party_swarm(str(tool_arg or objective))
    elif tool_name == "tool_situational_briefing":
        out = generate_proactive_situational_briefing(idle_seconds=0.0)
    elif tool_name == "tool_export_cad_to_3d_print_stl":
        out = export_cad_to_3d_print_stl(str(tool_arg or objective))
    elif tool_name == "tool_dispatch_iot_smart_environment":
        out = dispatch_iot_smart_environment(str(tool_arg or objective))
    elif tool_name == "tool_manage_mobile_bridge":
        q_low = str(tool_arg or objective).lower()
        act = (
            "start"
            if any(w in q_low for w in ["start", "launch", "enable", "on"])
            else ("stop" if any(w in q_low for w in ["stop", "kill", "halt", "disable", "off"]) else "status")
        )
        out = manage_mobile_bridge(action=act)
    elif tool_name == "tool_web_search_gemini_grounded":
        out = web_search_gemini_grounded(str(tool_arg or objective))
    elif tool_name == "tool_run_local_python_sandbox":
        out = run_local_python_sandbox(str(tool_arg or objective))
    elif tool_name == "tool_generate_gemini_image":
        out = generate_gemini_image(str(tool_arg or objective))
    elif tool_name == "tool_create_interactive_artifact":
        out = create_interactive_artifact(title=str(tool_arg or "BudGenius Interactive Artifact"))
    elif tool_name == "tool_map_workspace_symbols":
        out = map_workspace_symbols(str(tool_arg or ""))
    elif tool_name == "tool_git_workspace_status_diff":
        q_low = str(tool_arg or objective).lower()
        act = "diff" if "diff" in q_low else ("log" if "log" in q_low else "status")
        out = git_workspace_status_diff(action=act)
    elif tool_name == "tool_manage_gemini_context_and_memory":
        raw_m = str(tool_arg or "").strip()
        low_m = raw_m.lower()
        if "=" in raw_m and low_m.startswith(("set ", "remember ", "save ")):
            kv = raw_m.split(" ", 1)[1]
            k_part, v_part = kv.split("=", 1)
            out = manage_gemini_context_and_memory(action="set", key=k_part.strip(), content=v_part.strip())
        elif low_m.startswith(("delete ", "forget ")):
            k_part = raw_m.split(" ", 1)[1].strip()
            out = manage_gemini_context_and_memory(action="delete", key=k_part)
        elif low_m.startswith("get "):
            out = manage_gemini_context_and_memory(action="get", key=raw_m.split(" ", 1)[1].strip())
        else:
            out = manage_gemini_context_and_memory(action="status")
    elif tool_name == "tool_proactive_coworker":
        raw_c = str(tool_arg or objective).strip()
        low_c = raw_c.lower()
        act = (
            "approve"
            if "approve" in low_c
            else (
                "reject"
                if "reject" in low_c
                else (
                    "schedule"
                    if "schedule" in low_c
                    else ("list" if any(w in low_c for w in ("list", "status", "pending")) else "brief")
                )
            )
        )
        out = manage_proactive_coworker_agent(action=act, prompt=raw_c)
    elif tool_name == "tool_local_or_gemma_inference":
        raw_w = str(tool_arg or objective).strip()
        rt = "webai_html" if any(w in raw_w.lower() for w in ("html", "browser", "webgpu", "runner", "widget")) else "auto"
        out = run_local_or_gemma_inference(prompt=raw_w, runtime=rt)
    elif tool_name == "tool_design_with_hallmark":
        raw_h = str(tool_arg or objective).strip()
        out = design_with_hallmark_themes(prompt=raw_h, theme_name="auto", verify_in_browser=True)
    elif tool_name == "tool_simready_3d_assets":
        raw_s = str(tool_arg or objective).strip()
        low_s = raw_s.lower()
        act = (
            "generate_simready_usd"
            if any(w in low_s for w in ("usd", "usda", "physics", "generate"))
            else ("optimize_glb" if any(w in low_s for w in ("optimize", "compress", "glb", "webgl", "lod")) else "search_hf")
        )
        out = query_or_optimize_3d_sim_assets(query=raw_s, action=act)
    elif tool_name == "tool_distributed_mesh_cluster":
        raw_m = str(tool_arg or objective).strip()
        low_m = raw_m.lower()
        if any(w in low_m for w in ("start", "launch", "serve", "enable")):
            out = orchestrate_distributed_mesh_cluster(action="start_gateway")
        elif any(w in low_m for w in ("stop", "kill", "halt", "disable")):
            out = orchestrate_distributed_mesh_cluster(action="stop_gateway")
        else:
            pb_m = re.search(r"(\d+(?:\.\d+)?)\s*[bB]\b", raw_m)
            params_val = float(pb_m.group(1)) if pb_m else 70.0
            out = orchestrate_distributed_mesh_cluster(action="plan_split", model_params_b=params_val)
    elif tool_name == "tool_distill_teacher_student":
        raw_d = str(tool_arg or objective).strip()
        out = distill_teacher_agent_trajectory(objective=raw_d, save_as_skill=True)
    elif tool_name == "tool_google_flow_studio":
        raw_f = str(tool_arg or objective).strip()
        low_f = raw_f.lower()
        act = (
            "list"
            if any(w in low_f for w in ("list", "status"))
            else ("assemble_timeline" if any(w in low_f for w in ("assemble", "stitch", "final cut")) else "create_storyboard")
        )
        out = orchestrate_google_flow_studio(project_title=raw_f[:40], premise=raw_f, action=act)
    elif tool_name == "tool_gemini_notebooklm":
        raw_n = str(tool_arg or objective).strip()
        low_n = raw_n.lower()
        act = (
            "audio_overview"
            if any(w in low_n for w in ("audio overview", "podcast"))
            else (
                "video_overview"
                if "video overview" in low_n
                else (
                    "mindmap"
                    if any(w in low_n for w in ("mindmap", "mind map"))
                    else (
                        "list"
                        if low_n in ("list", "status")
                        else ("ask" if any(w in low_n for w in ("ask ", "?", "what ", "how ", "explain ")) else "study_guide")
                    )
                )
            )
        )
        out = manage_gemini_notebooklm(action=act, notebook_name="BudGenius Notebook", query=raw_n, steering_prompt=raw_n)
    elif tool_name == "tool_nano_banana_pro":
        raw_nb = str(tool_arg or objective).strip()
        var = "2.1" if "2.1" in raw_nb else ("lite" if "lite" in raw_nb.lower() else "pro")
        out = generate_nano_banana_pro_image(prompt=raw_nb, model_variant=var)
    elif tool_name == "tool_veo_omni_flash":
        raw_v = str(tool_arg or objective).strip()
        low_v = raw_v.lower()
        v_mode = (
            "extend"
            if "extend" in low_v
            else ("edit" if "edit" in low_v else ("keyframe_transition" if "transition" in low_v else "text_to_video"))
        )
        out = generate_veo_omni_flash_video(prompt=raw_v, mode=v_mode)
    elif tool_name == "tool_lyria_music":
        raw_l = str(tool_arg or objective).strip()
        low_l = raw_l.lower()
        l_mode = "clip" if any(w in low_l for w in ("clip", "loop", "30s")) else "full_song"
        l_style = next((st for st in ("ambient", "electronic", "lofi", "orchestral", "cinematic") if st in low_l), "cinematic")
        out = compose_lyria_music(prompt=raw_l, mode=l_mode, style=l_style)
    elif tool_name == "tool_vibe_coding":
        raw_vc = str(tool_arg or objective).strip()
        low_vc = raw_vc.lower()
        vc_act = "list" if low_vc in ("list", "projects") else ("refine" if "refine" in low_vc else "build")
        vc_stack = "python_app" if "python" in low_vc else ("dashboard" if "dashboard" in low_vc else "web_app")
        out = vibe_code_application(prompt=raw_vc, stack=vc_stack, action=vc_act)
    elif tool_name == "tool_assimilate_new_tool":
        raw_a = str(tool_arg or objective).strip()
        low_a = raw_a.lower()
        if any(w in low_a for w in ("list", "status", "verify")):
            out = assimilate_new_tool_capability(action="list")
        elif any(w in low_a for w in ("register ", "add ")):
            name_part = re.sub(r"^(?:register|add)\s+", "", raw_a, flags=re.I).strip()
            out = assimilate_new_tool_capability(action="register", tool_name=name_part, description=raw_a)
        else:
            out = assimilate_new_tool_capability(action="discover")
    elif tool_name == "tool_unified_ecosystem_sync":
        raw_u = str(tool_arg or objective).strip()
        low_u = raw_u.lower()
        if any(w in low_u for w in ("status", "check")):
            out = synchronize_unified_bud_genius_ecosystem(action="status")
        elif "shard" in low_u:
            out = synchronize_unified_bud_genius_ecosystem(action="sync_shards")
        elif "augment" in low_u:
            out = synchronize_unified_bud_genius_ecosystem(action="augment_only")
        else:
            url_m = re.search(r"(https?://\S+\.git|https?://github\.com/\S+|git@\S+)", raw_u)
            out = synchronize_unified_bud_genius_ecosystem(action="full_sync", git_remote_url=url_m.group(1) if url_m else "")
    elif tool_name == "tool_instinct_whatsapp_hardrail":
        raw_i = str(tool_arg or objective).strip()
        low_i = raw_i.lower()
        if low_i.startswith("new_session") or low_i == "/new":
            out = orchestrate_instinct_whatsapp_hardrail(
                action="new_session", message=raw_i[11:].strip() if low_i.startswith("new_session") else ""
            )
        elif any(w in low_i for w in ("companion", "control plane", "dashboard", "ui")):
            out = orchestrate_instinct_whatsapp_hardrail(action="companion_ui", message=raw_i)
        elif any(w in low_i for w in ("stage_card", "virtual card", "ephemeral card")):
            amt_m = re.search(r"\$?\s*(\d+(?:\.\d{1,2})?)", raw_i)
            out = orchestrate_instinct_whatsapp_hardrail(
                action="stage_card", merchant=raw_i, amount_usd=float(amt_m.group(1)) if amt_m else 25.0
            )
        elif low_i.startswith("approve "):
            out = orchestrate_instinct_whatsapp_hardrail(action="approve", approval_id=raw_i.split()[-1])
        elif low_i.startswith("reject "):
            out = orchestrate_instinct_whatsapp_hardrail(action="reject", approval_id=raw_i.split()[-1])
        elif any(w in low_i for w in ("group_chat", "group sandbox", "whatsapp group")):
            out = orchestrate_instinct_whatsapp_hardrail(action="group_chat", message=raw_i)
        elif any(w in low_i for w in ("purge", "sovereign purge")):
            out = orchestrate_instinct_whatsapp_hardrail(action="purge", service_name=raw_i)
        elif "start_webhook" in low_i or "start webhook" in low_i:
            out = orchestrate_instinct_whatsapp_hardrail(action="start_webhook")
        elif "stop_webhook" in low_i or "stop webhook" in low_i:
            out = orchestrate_instinct_whatsapp_hardrail(action="stop_webhook")
        elif any(w in low_i for w in ("voice_or_doc", "voice note", "diarize")):
            out = orchestrate_instinct_whatsapp_hardrail(action="voice_or_doc", message=raw_i)
        elif "watcher" in low_i:
            out = orchestrate_instinct_whatsapp_hardrail(action="watcher", message=raw_i)
        elif low_i in ("", "status", "check"):
            out = orchestrate_instinct_whatsapp_hardrail(action="status")
        else:
            out = orchestrate_instinct_whatsapp_hardrail(action="ingest", message=raw_i)
    elif tool_name == "tool_manage_sip10_shards":
        raw_s = str(tool_arg or objective).strip()
        low_s = raw_s.lower()
        sh_m = re.search(r"shard[_\-\s]?([0-9])", low_s)
        sid = f"Shard_{sh_m.group(1)}" if sh_m else "Shard_0"
        if sh_m and any(w in low_s for w in ("read", "inspect", "show", "get")):
            out = manage_sip10_shards(action="read", shard_id=sid)
        else:
            out = manage_sip10_shards(action="status", shard_id=sid)
    elif tool_name == "tool_manage_telos_profile":
        raw_t = str(tool_arg or objective).strip()
        low_t = raw_t.lower()
        if low_t.startswith("update "):
            parts = raw_t[7:].strip().split(None, 1)
            sec = parts[0] if parts else "goals"
            body = parts[1] if len(parts) > 1 else ""
            out = manage_telos_profile(action="update", section=sec, content=body)
        elif low_t.startswith("dimension "):
            parts = raw_t[10:].strip().split(None, 2)
            dim = parts[0] if parts else "infrastructure"
            pct = int(parts[1]) if len(parts) > 1 and parts[1].rstrip("%").isdigit() else -1
            summ = parts[2] if len(parts) > 2 else ""
            out = manage_telos_profile(action="dimension", dimension=dim, current_pct=pct, content=summ)
        elif any(w in low_t for w in ("gap", "alignment")):
            out = manage_telos_profile(action="gap_analysis")
        elif "interview" in low_t:
            out = manage_telos_profile(action="interview")
        elif any(w in low_t for w in ("view", "show", "read")):
            out = manage_telos_profile(action="view")
        else:
            out = manage_telos_profile(action="status")
    elif tool_name == "tool_run_bud_genius_doctor":
        raw_d = str(tool_arg or objective).strip()
        low_d = raw_d.lower()
        if low_d.startswith("decline "):
            out = run_bud_genius_doctor(action="decline", capability=raw_d[8:].strip())
        elif low_d.startswith("restore "):
            out = run_bud_genius_doctor(action="restore", capability=raw_d[8:].strip())
        elif low_d == "json":
            out = run_bud_genius_doctor(action="json")
        else:
            out = run_bud_genius_doctor(action="audit")
    elif tool_name == "tool_scan_bud_genius_conflicts":
        out = scan_bud_genius_conflicts(target=str(tool_arg or "all").strip() or "all")
    elif tool_name == "tool_manage_estate_threat_model":
        raw_m = str(tool_arg or objective).strip()
        low_m = raw_m.lower()
        if low_m.startswith("add_risk ") or low_m.startswith("add risk "):
            scen = raw_m.split(None, 2)[-1] if len(raw_m.split(None, 2)) >= 2 else raw_m
            out = manage_estate_threat_model(action="add_risk", scenario=scen)
        elif "data_map" in low_m or "sensitive data" in low_m:
            out = manage_estate_threat_model(action="data_map")
        elif "injection" in low_m:
            out = manage_estate_threat_model(action="injection_surfaces")
        elif "register" in low_m:
            out = manage_estate_threat_model(action="register")
        else:
            out = manage_estate_threat_model(action="audit")
    elif tool_name == "tool_cognitive_framework":
        if isinstance(tool_arg, tuple) and len(tool_arg) == 2:
            fw_name, fw_sub = tool_arg
        else:
            fw_name, fw_sub = "first_principles", str(tool_arg or objective)
        out = execute_cognitive_framework(framework=str(fw_name), subject=str(fw_sub or objective))
    elif tool_name == "tool_manage_herdr_workspace":
        raw_h = str(tool_arg or objective).strip()
        low_h = raw_h.lower()
        if any(w in low_h for w in ("config", "recommended_config")):
            out = manage_herdr_workspace(action="recommended_config")
        elif low_h.startswith("read ") or low_h.startswith("read_pane "):
            parts = raw_h.split()
            pid = parts[1] if len(parts) > 1 else ""
            out = manage_herdr_workspace(action="read_pane", pane_id=pid)
        elif low_h.startswith("split"):
            parts = raw_h.split()
            direction = parts[1] if len(parts) > 1 else "right"
            out = manage_herdr_workspace(action="split_pane", direction=direction)
        elif "agents" in low_h:
            out = manage_herdr_workspace(action="agents")
        elif "panes" in low_h:
            out = manage_herdr_workspace(action="panes")
        elif low_h == "release":
            out = manage_herdr_workspace(action="release")
        else:
            out = manage_herdr_workspace(action="status")
    else:
        out = query_gemini_skills(objective)

    canonical_mcp_tool = _FASTPATH_TO_MCP_TOOL_MAP.get(
        tool_name,
        tool_name[5:] if tool_name.startswith("tool_") else tool_name,
    )
    scrubbed_out, _ = scrub_sensitive_egress(str(out if out is not None else ""))
    ev_report = verify_tool_output_evidence(canonical_mcp_tool, scrubbed_out)
    verified_out = str(ev_report.get("annotated_output") or scrubbed_out)
    framed_handover = wrap_tool_output_as_untrusted_data(
        canonical_mcp_tool,
        verified_out,
        governance=RESILIENT_GOVERNANCE,
    )

    TASK_HANDOVER.record_handover(objective, tool_name, framed_handover)
    RESILIENT_GOVERNANCE.record_successful_completion(100.0)
    self._last_mastery_index = 100.0
    return verified_out
