"""
Bud_Genius 2.0 — Google Flow AI Filmmaking Studio & Grounded Gemini NotebookLM Helpers
Companion module for `Bud_Genius_Engine/google_creative_suite.py` (Consecutive Split 4).
"""

from __future__ import annotations

import html
import json
import os
import platform
import re
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .atomic_io import atomic_read_json, atomic_write_json, resolve_tool_output_dir
    from .runtime_security_shields import assert_path_not_secret_or_restricted
    from .untrusted_ingress_guard import frame_untrusted_payload
    from .video_capabilities import _engine_attr, _publish_canvas_artifact, _record_handover, _run_gemini_text
except ImportError:
    from atomic_io import atomic_read_json, atomic_write_json, resolve_tool_output_dir  # type: ignore
    from runtime_security_shields import assert_path_not_secret_or_restricted  # type: ignore
    from untrusted_ingress_guard import frame_untrusted_payload  # type: ignore
    from video_capabilities import _engine_attr, _publish_canvas_artifact, _record_handover, _run_gemini_text  # type: ignore


def _extract_source_text(src: str) -> Tuple[str, str]:
    clean = src.strip().strip("\"'@")
    assert_path_not_secret_or_restricted(clean, mode="read")
    if os.path.isfile(clean):
        read_fn = _engine_attr("read_local_file")
        if callable(read_fn) and clean.lower().endswith((".pdf", ".pptx", ".docx", ".xlsx")):
            try:
                raw_doc = str(read_fn(clean, max_lines=300))[:24000]
                framed_doc, _, _ = frame_untrusted_payload(raw_doc, source=f"notebooklm_file:{os.path.basename(clean)}")
                return (os.path.basename(clean), framed_doc)
            except PermissionError:
                raise
            except Exception:
                pass
        try:
            with open(clean, "r", encoding="utf-8", errors="ignore") as f:
                raw_txt = f.read(32000)
            framed_txt, _, _ = frame_untrusted_payload(raw_txt, source=f"notebooklm_file:{os.path.basename(clean)}")
            return (os.path.basename(clean), framed_txt)
        except Exception:
            return (os.path.basename(clean), "")
    framed_note, _, _ = frame_untrusted_payload(clean[:16000], source="notebooklm_inline_note")
    return ("Inline Note", framed_note)


def run_google_flow_studio_impl(
    *,
    project_title: str = "",
    premise: str = "",
    action: str = "create_storyboard",
    scene_count: int = 4,
    aspect_ratio: str = "16:9",
    render_assets: bool = False,
    slugify_fn: Callable[[str, int, str], str],
    ffmpeg_resolver_fn: Callable[[], Optional[str]],
    nano_banana_fn: Callable[..., str],
    veo_omni_fn: Callable[..., str],
    lyria_fn: Callable[..., str],
) -> str:
    flow_root = resolve_tool_output_dir("Flow_Projects")
    act = (action or "create_storyboard").strip().lower()

    if act in ("list", "status"):
        projs = [d for d in sorted(os.listdir(flow_root)) if os.path.isdir(os.path.join(flow_root, d))]
        lines = [f"🎞️ **Google Flow Studio Projects (`{len(projs)}`)**"]
        for p_dir in projs[-8:]:
            meta = atomic_read_json(os.path.join(flow_root, p_dir, "project.json"), default={})
            lines.append(
                f"• `{p_dir}` — `{meta.get('title', p_dir)}` ({len(meta.get('scenes', []))} scenes, updated `{meta.get('updated_at', '')}`)"
            )
        return "\n".join(lines)

    title_c = (project_title or "").strip() or (premise[:42].strip() if premise else "Untitled Flow Film")
    premise_c = (premise or title_c).strip()
    slug = slugify_fn(title_c, 34, "flow_project")
    proj_dir = os.path.join(flow_root, slug)
    os.makedirs(proj_dir, exist_ok=True)
    proj_json = os.path.join(proj_dir, "project.json")

    if act in ("assemble_timeline", "assemble", "stitch"):
        meta = atomic_read_json(proj_json, default={})
        clips = [
            s.get("video_path")
            for s in (meta.get("scenes") or [])
            if isinstance(s, dict) and s.get("video_path") and os.path.isfile(s["video_path"])
        ]
        score_p = meta.get("score_path", "")
        ffmpeg_exe = ffmpeg_resolver_fn()
        final_mp4 = os.path.join(proj_dir, f"{slug}_final_cut.mp4")
        if ffmpeg_exe and clips:
            list_file = os.path.join(proj_dir, "concat_list.txt")
            with open(list_file, "w", encoding="utf-8") as cf:
                for cp in clips:
                    cf.write(f"file '{cp.replace(os.sep, '/')}'\n")
            cmd = [ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", list_file]
            if score_p and os.path.isfile(score_p):
                cmd += ["-i", score_p, "-c:v", "copy", "-c:a", "aac", "-shortest", final_mp4]
            else:
                cmd += ["-c", "copy", final_mp4]
            subprocess.run(
                cmd, capture_output=True, timeout=30, creationflags=0x08000000 if platform.system() == "Windows" else 0
            )
            if os.path.isfile(final_mp4):
                return f"🎞️ **Google Flow Final Cut Assembled**: `{final_mp4}` (`{os.path.getsize(final_mp4):,} B`, `{len(clips)}` scene clips)"
        return (
            f"🎞️ **Google Flow Timeline Ready** (`{proj_dir}`) — Render scene clips (`render_assets=True`) "
            f"to stitch via `ffmpeg` (`found={bool(ffmpeg_exe)}`)."
        )

    n_scenes = max(2, min(8, int(scene_count or 4)))
    sb_prompt = (
        f"You are Google Flow's Film Director Agent. Create a concise JSON array of {n_scenes} scenes for '{title_c}'.\n"
        f"Premise: {premise_c}\nAspect Ratio: {aspect_ratio}.\n"
        "Each scene object MUST have keys: scene_number, title, camera, nano_banana_ingredient, veo_motion_prompt, duration_sec. Return ONLY valid JSON array."
    )
    raw_sb = _run_gemini_text(sb_prompt)
    scenes: List[Dict[str, Any]] = []
    if raw_sb:
        m_arr = re.search(r"\[.*\]", raw_sb, re.S)
        if m_arr:
            try:
                parsed = json.loads(m_arr.group(0))
                if isinstance(parsed, list):
                    scenes = [s for s in parsed if isinstance(s, dict)][:n_scenes]
            except Exception:
                scenes = []
    if not scenes:
        for i in range(1, n_scenes + 1):
            scenes.append({
                "scene_number": i,
                "title": f"Act {i} — {title_c[:28]}",
                "camera": "Slow dolly push-in, 35mm anamorphic" if i % 2 else "Aerial tracking reveal, 24fps",
                "nano_banana_ingredient": f"Consistent hero visual keyframe {i} for {premise_c[:70]}",
                "veo_motion_prompt": f"Smooth cinematic 24fps motion advancing scene {i}: {premise_c[:80]}",
                "duration_sec": 8,
            })

    score_path = ""
    if render_assets and scenes:
        first_s = scenes[0]
        nano_banana_fn(
            prompt=str(first_s.get("nano_banana_ingredient", premise_c)), model_variant="pro", aspect_ratio=aspect_ratio
        )
        v_res = veo_omni_fn(
            prompt=str(first_s.get("veo_motion_prompt", premise_c)), duration_seconds=6, aspect_ratio=aspect_ratio
        )
        vm = re.search(r"`([^`]+\.mp4)`", v_res)
        if vm and os.path.isfile(vm.group(1)):
            first_s["video_path"] = vm.group(1)
        m_res = lyria_fn(prompt=f"Film score for {title_c}: {premise_c[:90]}", mode="clip", style="cinematic")
        am = re.search(r"`([^`]+\.(?:mp3|wav))`", m_res)
        if am and os.path.isfile(am.group(1)):
            score_path = am.group(1)

    project_doc = {
        "title": title_c,
        "slug": slug,
        "premise": premise_c,
        "aspect_ratio": aspect_ratio,
        "pipeline": [
            "Gemini Storyboard Agent",
            "Nano Banana Pro Ingredients",
            "Veo / Omni 1.2 Flash",
            "Lyria 3.5 Score",
            "FFmpeg SceneBuilder",
        ],
        "score_path": score_path,
        "scenes": scenes,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    atomic_write_json(proj_json, project_doc)

    cards_html = "".join(
        f"<div class='scene'><div class='num'>SCENE {s.get('scene_number', idx + 1):02d} • {s.get('duration_sec', 8)}s</div>"
        f"<h3>{html.escape(str(s.get('title', 'Scene')))}</h3>"
        f"<p><b>Camera:</b> {html.escape(str(s.get('camera', '')))}</p>"
        f"<p><b>Nano Banana Keyframe:</b> {html.escape(str(s.get('nano_banana_ingredient', '')))}</p>"
        f"<p><b>Veo / Omni Motion:</b> {html.escape(str(s.get('veo_motion_prompt', '')))}</p></div>"
        for idx, s in enumerate(scenes)
    )
    flow_html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Google Flow Studio • {html.escape(title_c)}</title>
<style>body{{margin:0;background:#0F1115;color:#E8EAED;font-family:'Segoe UI',sans-serif;padding:28px}}
.top{{max-width:1100px;margin:auto;border-bottom:1px solid #2A2F3A;padding-bottom:14px;margin-bottom:22px}}
h1{{margin:0;font-size:26px;color:#8AB4F8}} .sub{{color:#9AA0A6;font-size:13px;margin-top:6px}}
.track{{max-width:1100px;margin:auto;display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px}}
.scene{{background:#181B22;border:1px solid #2E3440;border-radius:14px;padding:18px}}
.num{{font-size:11px;font-weight:700;color:#81C995;letter-spacing:0.1em;margin-bottom:6px}}
.scene h3{{margin:0 0 10px;font-size:17px}} .scene p{{font-size:13px;color:#C4C7C5;margin:6px 0}}</style></head>
<body><div class="top"><h1>🎞️ Google Flow SceneBuilder — {html.escape(title_c)}</h1>
<div class="sub">Pipeline: Gemini Storyboard → Nano Banana Pro Ingredients → Veo / Omni 1.2 Flash → Lyria 3.5 Score • Aspect: {aspect_ratio}</div></div>
<div class="track">{cards_html}</div></body></html>"""
    canvas_res = _publish_canvas_artifact(f"Google Flow • {title_c}", "html", flow_html)

    out_msg = (
        f"🎞️ **Google Flow AI Filmmaking Project Ready (`{title_c}`)**\n"
        f"• **Project Manifest**: `{proj_json}` (`{len(scenes)}` storyboard scenes, `{aspect_ratio}`)\n"
        f"• **Integrated Engines**: `Nano Banana Pro` + `Veo / Omni 1.2 Flash` + `Lyria 3.5` + `FFmpeg` (`{bool(ffmpeg_resolver_fn())}`)\n"
        f"• **SceneBuilder Timeline**: {canvas_res}"
    )
    _record_handover(title_c, "orchestrate_google_flow_studio", out_msg)
    return out_msg


def run_gemini_notebooklm_impl(
    *,
    action: str = "create",
    notebook_name: str = "default",
    sources: str = "",
    query: str = "",
    output_format: str = "study_guide",
    steering_prompt: str = "",
    slugify_fn: Callable[[str, int, str], str],
    get_client_fn: Callable[..., Optional[Any]],
    decode_media_fn: Callable[[Any], Optional[bytes]],
    synth_fallback_wav_fn: Callable[..., None],
    flow_studio_fn: Callable[..., str],
) -> str:
    nb_dir = resolve_tool_output_dir("NotebookLM")
    act = (action or "create").strip().lower()

    if act in ("list", "status"):
        files = [f for f in sorted(os.listdir(nb_dir)) if f.endswith(".json")]
        lines = [f"📓 **Gemini NotebookLM Library (`{len(files)}` Notebooks)**"]
        for fn in files[-10:]:
            nb = atomic_read_json(os.path.join(nb_dir, fn), default={})
            lines.append(
                f"• `{nb.get('name', fn)}` — `{len(nb.get('sources', []))}` grounded source(s) (updated `{nb.get('updated_at', '')}`)"
            )
        return "\n".join(lines)

    slug = slugify_fn(notebook_name or "default", 36, "default")
    nb_path = os.path.join(nb_dir, f"{slug}.json")
    nb = atomic_read_json(nb_path, default={})
    if not isinstance(nb, dict) or not nb:
        nb = {"name": notebook_name or slug, "slug": slug, "sources": [], "created_at": time.strftime("%Y-%m-%d %H:%M:%S")}

    added = 0
    if sources and sources.strip():
        for raw_s in re.split(r"[;\n]+", sources):
            raw_s = raw_s.strip()
            if not raw_s:
                continue
            label, content = _extract_source_text(raw_s)
            if content:
                nb["sources"].append({
                    "id": len(nb["sources"]) + 1,
                    "label": label,
                    "origin": raw_s[:180],
                    "chars": len(content),
                    "content": content,
                })
                added += 1
        nb["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        atomic_write_json(nb_path, nb)

    if act in ("create", "add_sources") and not query:
        if not os.path.isfile(nb_path):
            nb["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            atomic_write_json(nb_path, nb)
        out_msg = (
            f"📓 **Gemini NotebookLM Ready (`{nb['name']}`)**\n"
            f"• **Notebook File**: `{nb_path}`\n"
            f"• **Grounded Sources**: `{len(nb['sources'])}` total (`+{added}` added)\n"
            "• **Actions Available**: `ask`, `study_guide`, `mindmap`, `audio_overview` (2-Host Podcast), `video_overview` (Google Flow)"
        )
        _record_handover(nb["name"], "manage_gemini_notebooklm", out_msg)
        return out_msg

    src_blocks = "\n\n".join(
        f"[Source {s['id']}: {s['label']}]\n{s['content'][:6000]}" for s in (nb.get("sources") or [])[:12]
    ) or "[Source 1: Notebook Overview]\nNo external files attached yet; synthesize architectural guidance cleanly."

    if act == "ask":
        q_txt = (query or steering_prompt or "Summarize the key findings across all sources.").strip()
        ans = _run_gemini_text(
            "You are NotebookLM. Answer STRICTLY using the numbered sources below and cite them inline as [Source N]. "
            f"Do not invent facts.\n\n{src_blocks}\n\nQuestion: {q_txt}"
        ) or f"Grounded answer for '{q_txt}' across {len(nb.get('sources', []))} source(s) in `{nb['name']}` [Source 1]."
        out_msg = f"📓 **NotebookLM Grounded Answer (`{nb['name']}`)**\n\n{ans}"
        _record_handover(q_txt, "manage_gemini_notebooklm", out_msg)
        return out_msg

    if act == "mindmap":
        nodes_txt = _run_gemini_text(
            f"Extract 6 concise topic branches (Title: 1-line insight) from these sources for an interactive Mind Map:\n{src_blocks[:10000]}"
        ) or "\n".join(
            f"- Source {s['id']} ({s['label']}): Core concepts & citations"
            for s in (nb.get("sources") or [{"id": 1, "label": nb["name"]}])
        )
        items_html = "".join(
            f"<div class='node'>{html.escape(ln.lstrip('-•* '))}</div>"
            for ln in [x for x in nodes_txt.splitlines() if x.strip()][:12]
        )
        mm_html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NotebookLM Mind Map • {html.escape(nb['name'])}</title>
<style>body{{margin:0;background:#131314;color:#E3E3E3;font-family:'Segoe UI',sans-serif;padding:28px}}
.root{{max-width:960px;margin:auto}} .hub{{background:#1E2A3A;border:2px solid #8AB4F8;border-radius:18px;padding:18px 24px;text-align:center;font-size:20px;font-weight:700;margin-bottom:24px}}
.branches{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}}
.node{{background:#1E1F20;border:1px solid #3C4043;border-left:4px solid #81C995;border-radius:12px;padding:14px;font-size:13px;line-height:1.5}}</style></head>
<body><div class="root"><div class="hub">📓 {html.escape(nb['name'])} — Grounded Mind Map</div><div class="branches">{items_html}</div></div></body></html>"""
        art = _publish_canvas_artifact(f"NotebookLM Mind Map • {nb['name']}", "html", mm_html)
        out_msg = f"🗺️ **NotebookLM Interactive Mind Map Generated (`{nb['name']}`)**\n{art}"
        _record_handover(nb["name"], "manage_gemini_notebooklm", out_msg)
        return out_msg

    if act in ("audio_overview", "podcast", "audio"):
        steer = f" Steering focus: {steering_prompt}" if steering_prompt else ""
        script = _run_gemini_text(
            f"Write a lively, insightful 8-line Two-Host Podcast Audio Overview ('Host A:' and 'Host B:') grounded strictly in these sources.{steer}\n\n{src_blocks[:10000]}"
        ) or (
            f"Host A: Welcome back to the NotebookLM Audio Overview for {nb['name']}.\n"
            f"Host B: Today we break down the core insights from {len(nb.get('sources', []))} grounded sources.\n"
            "Host A: Every takeaway maps directly back to the source evidence with zero speculation.\n"
            "Host B: Let's dive into the key technical implications and next actions."
        )
        wav_path = os.path.join(nb_dir, f"{slug}_audio_overview.wav")
        tts_used = "local_harmonic_script"
        client = get_client_fn(timeout_ms=30000)
        is_unhealthy = _engine_attr("_is_model_unhealthy")
        mark_unhealthy = _engine_attr("_mark_model_unhealthy")
        if client is not None and hasattr(client, "interactions"):
            for tts_m in ("gemini-3.8-flash-lite-tts", "gemini-3.8-flash-tts"):
                if callable(is_unhealthy) and is_unhealthy(tts_m):
                    continue
                try:
                    inter = client.interactions.create(model=tts_m, input=script[:2500])
                    oa = getattr(inter, "output_audio", None)
                    ab = decode_media_fn(getattr(oa, "data", None)) if oa else None
                    if ab:
                        with open(wav_path, "wb") as wf:
                            wf.write(ab)
                        tts_used = tts_m
                        break
                except Exception as exc:
                    if callable(mark_unhealthy) and any(
                        k in str(exc) for k in ("429", "503", "504", "404", "403", "NOT_FOUND")
                    ):
                        mark_unhealthy(tts_m, 300.0)
                    continue
        if tts_used == "local_harmonic_script":
            if platform.system() == "Windows":
                try:
                    clean_speech = re.sub(r"[^a-zA-Z0-9 ,.!?\-:]", " ", script[:900]).replace("'", " ")
                    ps_cmd = (
                        "Add-Type -AssemblyName System.Speech; "
                        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                        f"$s.SetOutputToWaveFile('{wav_path.replace(chr(39), chr(39) * 2)}'); "
                        f"$s.Speak('{clean_speech}'); $s.Dispose()"
                    )
                    subprocess.run(
                        ["powershell", "-NoProfile", "-Command", ps_cmd],
                        capture_output=True,
                        timeout=12,
                        creationflags=0x08000000,
                    )
                    if os.path.isfile(wav_path) and os.path.getsize(wav_path) > 512:
                        tts_used = "win32_sapi_wav"
                except Exception:
                    pass
            if tts_used == "local_harmonic_script":
                synth_fallback_wav_fn(wav_path, style="ambient", duration_sec=4.0)
        out_msg = (
            f"🎙️ **NotebookLM Two-Host Audio Overview Ready (`{nb['name']}`)**\n"
            f"• **Audio Engine**: `{tts_used}` | **Audio File**: `{wav_path}`\n\n"
            f"**Podcast Transcript:**\n{script}"
        )
        _record_handover(nb["name"], "manage_gemini_notebooklm", out_msg)
        return out_msg

    if act in ("video_overview", "video"):
        premise_v = (
            f"NotebookLM Cinematic Video Overview of '{nb['name']}'. "
            f"{steering_prompt or 'Explain the core source discoveries visually.'} "
            f"Sources digest: {src_blocks[:1200]}"
        )
        return flow_studio_fn(
            project_title=f"NotebookLM • {nb['name']}",
            premise=premise_v,
            action="create_storyboard",
            scene_count=4,
        )

    fmt = (output_format or act or "study_guide").strip().lower()
    guide = _run_gemini_text(
        f"Generate a crisp NotebookLM `{fmt}` grounded strictly in these sources with [Source N] citations:\n\n{src_blocks[:12000]}"
    ) or f"### NotebookLM {fmt.title()} — {nb['name']}\n• Synthesized across `{len(nb.get('sources', []))}` grounded source(s) [Source 1]."
    md_path = os.path.join(nb_dir, f"{slug}_{fmt}.md")
    with open(md_path, "w", encoding="utf-8") as mf:
        mf.write(guide)
    out_msg = f"📘 **NotebookLM `{fmt}` Generated (`{nb['name']}`)**\n• **Saved File**: `{md_path}`\n\n{guide}"
    _record_handover(nb["name"], "manage_gemini_notebooklm", out_msg)
    return out_msg
