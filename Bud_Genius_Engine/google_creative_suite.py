"""
Bud_Genius Google Creative Suite, NotebookLM, Vibe Coding & Automated Tool Assimilation Module
Strictly powered by the official google-genai SDK (pure Google Gemini / Gemma / Nano Banana /
Omni Flash / Veo / Lyria 3.5 backbone — zero OpenAI or Anthropic SDK dependencies).
"""

import base64
import html
import importlib
import json
import math
import os
import platform
import py_compile
import re
import shutil
import struct
import subprocess
import sys
import time
import wave
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .atomic_io import atomic_read_json, atomic_write_json, resolve_workspace_root, resolve_tool_output_dir
    from .hard_rail_kernel import assert_target_not_protected, require_hard_rail_clearance, RESILIENT_GOVERNANCE
    from .runtime_security_shields import assert_path_not_secret_or_restricted
    from .untrusted_ingress_guard import frame_untrusted_payload
    from .video_capabilities import (
        _appdata_dir,
        _engine_attr,
        _publish_canvas_artifact,
        _record_handover,
        _run_gemini_text,
        _verify_html_in_real_browser,
        _HALLMARK_THEMES,
        _select_hallmark_theme,
    )
except ImportError:
    from atomic_io import atomic_read_json, atomic_write_json, resolve_workspace_root, resolve_tool_output_dir
    from hard_rail_kernel import assert_target_not_protected, require_hard_rail_clearance, RESILIENT_GOVERNANCE
    from runtime_security_shields import assert_path_not_secret_or_restricted
    from untrusted_ingress_guard import frame_untrusted_payload
    from video_capabilities import (
        _appdata_dir,
        _engine_attr,
        _publish_canvas_artifact,
        _record_handover,
        _run_gemini_text,
        _verify_html_in_real_browser,
        _HALLMARK_THEMES,
        _select_hallmark_theme,
    )


def _resolve_ffmpeg_exe() -> Optional[str]:
    found = shutil.which("ffmpeg")
    if found and os.path.isfile(found):
        return found
    import glob as _glob_ff
    winget_ff = sorted(
        _glob_ff.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "*", "bin", "ffmpeg.exe")),
        reverse=True,
    )
    candidates = winget_ff + [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        r"C:\ffmpeg\bin\ffmpeg.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Sozi", "resources", "ffmpeg.exe"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def _get_genai_client(timeout_ms: int = 120000) -> Optional[Any]:
    resolve_key = _engine_attr("resolve_gemini_api_key")
    create_client = _engine_attr("_create_genai_client")
    if not callable(resolve_key) or not callable(create_client):
        return None
    key = resolve_key()
    if not key:
        return None
    try:
        return create_client(key, timeout_ms=timeout_ms, max_attempts=1)
    except Exception:
        return None


def _slugify(text: str, max_len: int = 38, fallback: str = "item") -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", (text or "").lower()).strip("_")[:max_len]
    return s or fallback


def _upload_file_for_interaction(client: Any, filepath: str) -> Optional[Tuple[str, str]]:
    """Uploads a local media file via the Google GenAI Files API after enforcing SEC-02 & DEF-02 path guards."""
    if not filepath:
        return None
    assert_path_not_secret_or_restricted(filepath, mode="read")
    assert_target_not_protected(filepath)
    if not os.path.isfile(filepath):
        return None
    ext = os.path.splitext(filepath)[1].lower()
    mime_map = {
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
        ".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
        ".mp3": "audio/mpeg", ".wav": "audio/wav", ".pdf": "application/pdf",
    }
    mime = mime_map.get(ext, "application/octet-stream")
    try:
        uploaded = client.files.upload(file=filepath)
        uri = getattr(uploaded, "uri", None)
        name = getattr(uploaded, "name", None)
        if name:
            for _ in range(12):
                info = client.files.get(name=name)
                st = str(getattr(info, "state", "ACTIVE")).upper()
                if "ACTIVE" in st:
                    uri = getattr(info, "uri", uri)
                    break
                if "FAILED" in st:
                    return None
                time.sleep(0.5)
        if uri:
            return (uri, mime)
    except Exception:
        return None
    return None


def _decode_media_bytes(data: Any) -> Optional[bytes]:
    if isinstance(data, (bytes, bytearray)):
        return bytes(data)
    if isinstance(data, str) and data:
        try:
            return base64.b64decode(data)
        except Exception:
            return None
    return None


def _synthesize_fallback_music_wav(out_path: str, style: str = "cinematic", duration_sec: float = 6.0) -> str:
    """Synthesizes a clean harmonic polyphonic WAV motif locally when Lyria API quota is unavailable."""
    sr = 22050
    total_samples = int(sr * max(2.0, min(15.0, duration_sec)))
    style_chords = {
        "cinematic": [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66), (220.0, 277.18, 329.63)],
        "ambient": [(196.0, 293.66, 392.0), (220.0, 329.63, 440.0), (164.81, 246.94, 329.63), (196.0, 293.66, 392.0)],
        "electronic": [(130.81, 196.0, 261.63), (146.83, 220.0, 293.66), (164.81, 246.94, 329.63), (196.0, 293.66, 392.0)],
        "lofi": [(261.63, 329.63, 392.0, 493.88), (220.0, 261.63, 329.63, 392.0), (174.61, 220.0, 261.63, 329.63), (196.0, 246.94, 293.66, 349.23)],
    }
    chords = style_chords.get((style or "cinematic").lower(), style_chords["cinematic"])
    seg_len = max(1, total_samples // len(chords))

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with wave.open(out_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(total_samples):
            t = i / sr
            chord = chords[min(len(chords) - 1, i // seg_len)]
            pos_in_seg = (i % seg_len) / seg_len
            env = min(1.0, pos_in_seg * 10.0) * min(1.0, (1.0 - pos_in_seg) * 8.0 + 0.15)
            val = sum(math.sin(2.0 * math.pi * f * t) for f in chord) / max(1, len(chord))
            sample = int(max(-1.0, min(1.0, val * env * 0.45)) * 32767)
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))
    return out_path


# ==============================================================================
# 1. Nano Banana Pro & Nano Banana 2.1 (Image Synthesis, Text Rendering & Fusion)
# ==============================================================================

@require_hard_rail_clearance("generate_nano_banana_pro_image", high_impact=False)
def generate_nano_banana_pro_image(
    prompt: str = "",
    model_variant: str = "pro",
    reference_images: str = "",
    aspect_ratio: str = "16:9",
    edit_instruction: str = "",
    output_filename: str = ""
) -> str:
    """Generates or edits high-fidelity PNG visuals via Nano Banana Pro (gemini-3-pro-image) & Nano Banana 2.1 (up to 14 reference images).

    Args:
        prompt: Visual scene, product mockup, typography poster, or storyboard keyframe prompt.
        model_variant: 'pro' (gemini-3-pro-image), '2.1' (gemini-nano-banana-2.1 multi-image fusion), or 'lite' (gemini-3.1-flash-lite-image).
        reference_images: Optional comma-separated local image file paths (up to 14) for character/object continuity.
        aspect_ratio: Target aspect ratio such as '16:9', '9:16', '1:1', or '4:3'.
        edit_instruction: Optional targeted precision edit instruction when refining a reference image.
        output_filename: Optional PNG filename inside Generated Media folder.
    """
    clean_p = (prompt or "").strip() or "Cinematic high-detail studio visual with crisp typography"
    if edit_instruction and edit_instruction.strip():
        clean_p = f"{clean_p}. Precision edit: {edit_instruction.strip()}"

    media_dir = resolve_tool_output_dir("Generated_Media", "nano_banana")
    slug = _slugify(clean_p, 36, "nano_banana")
    fname = os.path.basename(output_filename.strip()) if output_filename else f"{slug}_{int(time.time())}.png"
    if not fname.lower().endswith(".png"):
        fname += ".png"
    out_path = os.path.join(media_dir, fname)

    refs = [p.strip().strip("\"'@") for p in re.split(r"[,;\n]+", reference_images or "") if p.strip() and os.path.isfile(p.strip().strip("\"'@"))][:14]
    var_l = (model_variant or "pro").strip().lower()
    if refs or "2.1" in var_l:
        model_order = ["gemini-nano-banana-2.1", "gemini-3-pro-image", "gemini-3.1-flash-image", "gemini-3.1-flash-lite-image"]
    elif "lite" in var_l:
        model_order = ["gemini-3.1-flash-lite-image", "gemini-3.1-flash-image", "gemini-nano-banana-2.1", "gemini-3-pro-image"]
    else:
        model_order = ["gemini-3-pro-image", "gemini-nano-banana-2.1", "gemini-3.1-flash-image", "gemini-3.1-flash-lite-image"]

    client = _get_genai_client(timeout_ms=18000)
    is_unhealthy = _engine_attr("_is_model_unhealthy")
    mark_unhealthy = _engine_attr("_mark_model_unhealthy")

    def _extract_interaction_bytes(inter_obj: Any, attr_name: str, type_key: str) -> Optional[bytes]:
        direct = getattr(inter_obj, attr_name, None)
        b = _decode_media_bytes(getattr(direct, "data", None)) if direct else None
        if b:
            return b
        for item in (getattr(inter_obj, "outputs", None) or []):
            if str(getattr(item, "type", "")).lower() == type_key or getattr(item, "mime_type", "").startswith(f"{type_key}/"):
                b = _decode_media_bytes(getattr(item, "data", None))
                if b:
                    return b
        return None

    if client is not None:
        input_payload: Any = clean_p if not refs else []
        if refs and hasattr(client, "interactions"):
            for rf in refs:
                up = _upload_file_for_interaction(client, rf)
                if up:
                    input_payload.append({"type": "image", "uri": up[0], "mime_type": up[1]})
            input_payload.append({"type": "text", "text": f"{clean_p} (Aspect ratio: {aspect_ratio})"})

        for m in model_order:
            if callable(is_unhealthy) and is_unhealthy(m):
                continue
            # Primary path: Interactions API (Nano Banana Pro / 2.1)
            if hasattr(client, "interactions"):
                try:
                    interaction = client.interactions.create(
                        model=m,
                        input=input_payload,
                        response_format={"type": "image", "aspect_ratio": aspect_ratio},
                    )
                    img_bytes = _extract_interaction_bytes(interaction, "output_image", "image")
                    if img_bytes:
                        with open(out_path, "wb") as f:
                            f.write(img_bytes)
                        out_msg = (
                            f"🍌 **Nano Banana Pro Visual Generated (`{m}`)**\n"
                            f"• **Saved PNG**: `{out_path}` (`{len(img_bytes):,} B`)\n"
                            f"• **Aspect Ratio**: `{aspect_ratio}` | **Reference Ingredients**: `{len(refs)}`\n"
                            f"• **Interaction ID**: `{getattr(interaction, 'id', 'N/A')}`"
                        )
                        _record_handover(clean_p, "generate_nano_banana_pro_image", out_msg)
                        return out_msg
                except Exception as exc:
                    err_s = str(exc)
                    if callable(mark_unhealthy) and any(k in err_s for k in ("429", "503", "504", "403", "404", "RESOURCE_EXHAUSTED", "NOT_FOUND")):
                        mark_unhealthy(m, 300.0)
                        continue
            # Secondary path: generate_content multimodal IMAGE response
            try:
                from google.genai import types as _gt
                resp = client.models.generate_content(
                    model=m,
                    contents=f"{clean_p} (Aspect ratio: {aspect_ratio})",
                    config=_gt.GenerateContentConfig(response_modalities=["IMAGE"]),
                )
                for cand in (getattr(resp, "candidates", None) or []):
                    for part in (getattr(getattr(cand, "content", None), "parts", None) or []):
                        inline = getattr(part, "inline_data", None)
                        raw_b = _decode_media_bytes(getattr(inline, "data", None)) if inline else None
                        if raw_b:
                            with open(out_path, "wb") as f:
                                f.write(raw_b)
                            out_msg = (
                                f"🍌 **Nano Banana Pro Visual Generated (`{m}`)**\n"
                                f"• **Saved PNG**: `{out_path}` (`{len(raw_b):,} B`)\n"
                                f"• **Aspect Ratio**: `{aspect_ratio}` | **Reference Ingredients**: `{len(refs)}`"
                            )
                            _record_handover(clean_p, "generate_nano_banana_pro_image", out_msg)
                            return out_msg
            except Exception as exc:
                err_s = str(exc)
                if callable(mark_unhealthy) and any(k in err_s for k in ("429", "503", "504", "404", "RESOURCE_EXHAUSTED", "NOT_FOUND")):
                    mark_unhealthy(m, 300.0)
                continue

    # Deterministic local vector/PNG studio fallback via Inkscape when image quota/tier is restricted
    vec_fn = _engine_attr("create_inkscape_vector_graphic")
    vec_out = vec_fn(clean_p) if callable(vec_fn) else f"Visual brief staged at `{out_path}`."
    out_msg = (
        f"🍌 **Nano Banana Pro Studio (`{model_order[0]}` • Local Vector Fallback Active)**\n"
        f"• **Prompt**: {clean_p}\n"
        f"• **Reference Ingredients Staged**: `{len(refs)}` | **Target Ratio**: `{aspect_ratio}`\n"
        f"{vec_out}"
    )
    _record_handover(clean_p, "generate_nano_banana_pro_image", out_msg)
    return out_msg


# ==============================================================================
# 2. Veo / Gemini Omni 1.2 Flash Video Generation, Transitions & Editing
# ==============================================================================

@require_hard_rail_clearance("generate_veo_omni_flash_video", high_impact=False)
def generate_veo_omni_flash_video(
    prompt: str = "",
    mode: str = "text_to_video",
    duration_seconds: int = 10,
    resolution: str = "720p",
    aspect_ratio: str = "16:9",
    first_frame: str = "",
    last_frame: str = "",
    reference_images: str = "",
    source_video: str = "",
    previous_interaction_id: str = "",
    strip_audio: bool = False
) -> str:
    """Generates, interpolates, extends (up to 30s), or edits videos via Gemini Omni 1.2 Flash (gemini-omni-1.2-flash / Veo workflow).

    Args:
        prompt: Cinematic scene, motion, camera, or video edit instruction.
        mode: 'text_to_video', 'first_frame', 'keyframe_transition', 'extend', 'edit', or 'r2v'.
        duration_seconds: Clip duration in seconds (3-15 for generation, 3-10 for keyframe transition/extension).
        resolution: Output resolution ('360p', '720p', '1080p', or '4k').
        aspect_ratio: '16:9' (landscape) or '9:16' (portrait).
        first_frame: Optional path to starting keyframe image.
        last_frame: Optional path to ending keyframe image (requires first_frame).
        reference_images: Optional comma-separated reference image paths (up to 6).
        source_video: Optional path to source MP4 clip for editing or extension.
        previous_interaction_id: Optional prior Omni Flash interaction ID for turn-by-turn edits/extensions.
        strip_audio: If True, strips source video audio via ffmpeg for full sound regeneration.
    """
    clean_p = (prompt or "").strip() or "Cinematic sweeping camera shot at golden hour with atmospheric depth"
    clean_mode = (mode or "text_to_video").strip().lower()
    max_d = 10 if (clean_mode in ("keyframe_transition", "extend") or (first_frame and last_frame)) else 15
    dur_int = max(3, min(max_d, int(duration_seconds or 10)))
    res_clean = (resolution or "720p").strip().lower()
    if res_clean not in ("360p", "720p", "1080p", "4k"):
        res_clean = "720p"
    ar_clean = "9:16" if "9:16" in str(aspect_ratio) else "16:9"

    vid_dir = resolve_tool_output_dir("Generated_Media", "video")
    slug = _slugify(clean_p, 34, "omni_video")
    out_mp4 = os.path.join(vid_dir, f"{slug}_{int(time.time())}.mp4")

    # Strip audio via ffmpeg if requested on local source video
    ffmpeg_exe = _resolve_ffmpeg_exe()
    active_src_vid = source_video.strip().strip("\"'@") if source_video else ""
    if strip_audio and active_src_vid and os.path.isfile(active_src_vid) and ffmpeg_exe:
        muted_p = os.path.join(vid_dir, f"{slug}_muted.mp4")
        try:
            subprocess.run(
                [ffmpeg_exe, "-y", "-i", active_src_vid, "-an", "-c:v", "copy", muted_p],
                capture_output=True, timeout=20,
                creationflags=0x08000000 if platform.system() == "Windows" else 0,
            )
            if os.path.isfile(muted_p):
                active_src_vid = muted_p
        except Exception:
            pass

    client = _get_genai_client(timeout_ms=90000)
    is_unhealthy = _engine_attr("_is_model_unhealthy")
    mark_unhealthy = _engine_attr("_mark_model_unhealthy")
    api_err_note = ""
    omni_candidates = ("gemini-omni-1.2-flash", "gemini-omni-flash-preview")

    if client is not None and hasattr(client, "interactions"):
        parts: List[Dict[str, Any]] = []
        if first_frame and os.path.isfile(first_frame):
            u1 = _upload_file_for_interaction(client, first_frame)
            if u1:
                parts.append({"type": "image", "uri": u1[0], "mime_type": u1[1]})
        if last_frame and os.path.isfile(last_frame):
            u2 = _upload_file_for_interaction(client, last_frame)
            if u2:
                parts.append({"type": "image", "uri": u2[0], "mime_type": u2[1]})
        for rf in [x.strip().strip("\"'@") for x in re.split(r"[,;\n]+", reference_images or "") if x.strip()][:6]:
            if os.path.isfile(rf):
                ur = _upload_file_for_interaction(client, rf)
                if ur:
                    parts.append({"type": "image", "uri": ur[0], "mime_type": ur[1]})
        if active_src_vid and os.path.isfile(active_src_vid):
            uv = _upload_file_for_interaction(client, active_src_vid)
            if uv:
                parts.append({"type": "video", "uri": uv[0], "mime_type": uv[1]})

        role_prompt = clean_p
        if clean_mode == "extend" and "extend" not in role_prompt.lower():
            role_prompt = f"Extend this video. {role_prompt}"
        elif first_frame and last_frame:
            role_prompt = f"{role_prompt}. Use the first image as the starting frame and the second image as the final frame."
        elif first_frame:
            role_prompt = f"{role_prompt}. Use the first image as the starting frame."
        parts.append({"type": "text", "text": role_prompt})

        v_cfg: Dict[str, Any] = {"type": "video", "delivery": "uri", "duration": f"{dur_int}s", "resolution": res_clean}
        if clean_mode != "extend":
            v_cfg["aspect_ratio"] = ar_clean

        for omni_m in omni_candidates:
            if callable(is_unhealthy) and is_unhealthy(omni_m):
                continue
            try:
                kwargs: Dict[str, Any] = {"model": omni_m, "input": parts, "response_format": v_cfg}
                if previous_interaction_id:
                    kwargs["previous_interaction_id"] = previous_interaction_id

                interaction = client.interactions.create(**kwargs)
                out_vid = getattr(interaction, "output_video", None)
                vid_uri = getattr(out_vid, "uri", None) if out_vid else None
                if not vid_uri:
                    for item in (getattr(interaction, "outputs", None) or []):
                        if str(getattr(item, "type", "")).lower() == "video" and getattr(item, "uri", None):
                            vid_uri = item.uri
                            break
                if vid_uri:
                    v_bytes = client.files.download(file=vid_uri)
                    with open(out_mp4, "wb") as f:
                        f.write(v_bytes)
                    out_msg = (
                        f"🎬 **Veo / Gemini Omni Flash Video Generated (`{omni_m}`)**\n"
                        f"• **Saved MP4**: `{out_mp4}` (`{len(v_bytes):,} B`)\n"
                        f"• **Specs**: `{dur_int}s` | `{res_clean}` | `{ar_clean}` | Mode=`{clean_mode}`\n"
                        f"• **Interaction ID**: `{getattr(interaction, 'id', 'N/A')}` (pass to extend/edit turn-by-turn)"
                    )
                    _record_handover(clean_p, "generate_veo_omni_flash_video", out_msg)
                    return out_msg
            except Exception as exc:
                api_err_note = str(exc)[:180]
                if callable(mark_unhealthy) and any(k in api_err_note for k in ("429", "503", "504", "404", "403", "RESOURCE_EXHAUSTED", "NOT_FOUND")):
                    mark_unhealthy(omni_m, 300.0)
                continue

    # Local FFmpeg pre-visualization clip + production spec fallback when API tier restricts video generation
    ffmpeg_rendered = False
    if ffmpeg_exe:
        w, h = (1280, 720) if ar_clean == "16:9" else (720, 1280)
        try:
            proc = subprocess.run(
                [
                    ffmpeg_exe, "-y", "-f", "lavfi", "-i", f"color=c=#131722:s={w}x{h}:d={min(dur_int, 4)}",
                    "-f", "lavfi", "-i", f"sine=frequency=220:duration={min(dur_int, 4)}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out_mp4
                ],
                capture_output=True, timeout=20,
                creationflags=0x08000000 if platform.system() == "Windows" else 0,
            )
            ffmpeg_rendered = (proc.returncode == 0 and os.path.isfile(out_mp4))
        except Exception:
            ffmpeg_rendered = False

    manifest_p = os.path.join(vid_dir, f"{slug}_omni_spec.json")
    atomic_write_json(manifest_p, {
        "model": "gemini-omni-1.2-flash",
        "mode": clean_mode,
        "prompt": clean_p,
        "duration": f"{dur_int}s",
        "resolution": res_clean,
        "aspect_ratio": ar_clean,
        "first_frame": first_frame,
        "last_frame": last_frame,
        "ffmpeg_preview_mp4": out_mp4 if ffmpeg_rendered else "",
        "api_notice": api_err_note or "API video generation ready when billing/region allows gemini-omni-1.2-flash",
    })
    out_msg = (
        f"🎬 **Veo / Gemini Omni 1.2 Flash Pipeline (`{clean_mode}` • `{dur_int}s` `{res_clean}` `{ar_clean}`)**\n"
        f"• **Production Spec**: `{manifest_p}`\n"
        f"• **Local FFmpeg Clip**: `{out_mp4 if ffmpeg_rendered else 'Not rendered'}` (`ffmpeg` available=`{bool(ffmpeg_exe)}`)\n"
        f"• **Model Target**: `gemini-omni-1.2-flash` via Interactions API{(' (' + api_err_note[:100] + ')') if api_err_note else ''}"
    )
    _record_handover(clean_p, "generate_veo_omni_flash_video", out_msg)
    return out_msg


# ==============================================================================
# 3. Google Lyria 3.5 Music & Score Synthesis
# ==============================================================================

@require_hard_rail_clearance("compose_lyria_music", high_impact=False)
def compose_lyria_music(
    prompt: str = "",
    mode: str = "full_song",
    style: str = "cinematic",
    lyrics_hint: str = "",
    output_filename: str = ""
) -> str:
    """Composes full-length tracks or 30s clips via Google Lyria 3.5 (lyria-3.5 / lyria-3-clip-preview) with local harmonic WAV fallback.

    Args:
        prompt: Musical mood, instrumentation, tempo, and arrangement description.
        mode: 'full_song' (lyria-3.5) or 'clip' (lyria-3-clip-preview 30s loop).
        style: Musical style hint ('cinematic', 'ambient', 'electronic', 'lofi', 'orchestral').
        lyrics_hint: Optional lyric theme or vocal cue.
        output_filename: Optional target audio filename.
    """
    clean_p = (prompt or "").strip() or f"Inspiring {style} instrumental score with layered strings and soft percussion"
    full_prompt = f"{clean_p}. Style: {style}." + (f" Lyrics/Vocals direction: {lyrics_hint}" if lyrics_hint else "")
    aud_dir = resolve_tool_output_dir("Generated_Media", "audio")
    slug = _slugify(clean_p, 34, "lyria_score")
    model_id = "lyria-3-clip-preview" if "clip" in (mode or "").lower() else "lyria-3.5"

    client = _get_genai_client(timeout_ms=90000)
    is_unhealthy = _engine_attr("_is_model_unhealthy")
    mark_unhealthy = _engine_attr("_mark_model_unhealthy")
    api_note = ""

    if client is not None and hasattr(client, "interactions") and not (callable(is_unhealthy) and is_unhealthy(model_id)):
        try:
            interaction = client.interactions.create(model=model_id, input=full_prompt)
            out_aud = getattr(interaction, "output_audio", None)
            aud_bytes = _decode_media_bytes(getattr(out_aud, "data", None)) if out_aud else None
            if aud_bytes:
                mp3_name = os.path.basename(output_filename.strip()) if output_filename else f"{slug}_{int(time.time())}.mp3"
                if not mp3_name.lower().endswith((".mp3", ".wav")):
                    mp3_name += ".mp3"
                out_mp3 = os.path.join(aud_dir, mp3_name)
                with open(out_mp3, "wb") as af:
                    af.write(aud_bytes)
                lyrics_txt = (getattr(interaction, "output_text", None) or "").strip()
                out_msg = (
                    f"🎵 **Google Lyria 3.5 Music Composed (`{model_id}`)**\n"
                    f"• **Audio File**: `{out_mp3}` (`{len(aud_bytes):,} B`)\n"
                    f"• **Style**: `{style}` | **Mode**: `{mode}`"
                    + (f"\n• **Lyrics / Arrangement**:\n{lyrics_txt[:450]}" if lyrics_txt else "")
                )
                _record_handover(clean_p, "compose_lyria_music", out_msg)
                return out_msg
        except Exception as exc:
            api_note = str(exc)[:160]
            if callable(mark_unhealthy) and any(k in api_note for k in ("429", "503", "504", "404", "403", "RESOURCE_EXHAUSTED", "NOT_FOUND")):
                mark_unhealthy(model_id, 300.0)

    # Local harmonic WAV fallback + Gemini arrangement sheet so a real playable soundtrack is always created
    wav_name = os.path.basename(output_filename.strip()) if output_filename else f"{slug}_{int(time.time())}.wav"
    if not wav_name.lower().endswith(".wav"):
        wav_name = os.path.splitext(wav_name)[0] + ".wav"
    out_wav = os.path.join(aud_dir, wav_name)
    _synthesize_fallback_music_wav(out_wav, style=style, duration_sec=6.0)
    arrangement = _run_gemini_text(
        f"Write a concise 4-line musical arrangement sheet (BPM, key, instrumentation, progression) for Lyria 3.5 prompt: {full_prompt}"
    ) or f"Key: A minor | Tempo: 96 BPM | Instrumentation: {style} synth pads, warm strings, subtle percussion."

    out_msg = (
        f"🎵 **Lyria 3.5 Studio Score (`{model_id}` • Local Harmonic WAV Rendered)**\n"
        f"• **Playable Audio File**: `{out_wav}` (`{os.path.getsize(out_wav):,} B`)\n"
        f"• **Arrangement Sheet**:\n{arrangement}"
        + (f"\n• **API Tier Note**: `{api_note[:100]}`" if api_note else "")
    )
    _record_handover(clean_p, "compose_lyria_music", out_msg)
    return out_msg


# ==============================================================================
# 4 & 5. Google Flow Studio & NotebookLM (`_creative_notebook_and_flow.py` — Consecutive Split 4)
# ==============================================================================

try:
    from ._creative_notebook_and_flow import (  # noqa: F401
        _extract_source_text,
        run_gemini_notebooklm_impl,
        run_google_flow_studio_impl,
    )
except ImportError:
    from _creative_notebook_and_flow import (  # type: ignore # noqa: F401
        _extract_source_text,
        run_gemini_notebooklm_impl,
        run_google_flow_studio_impl,
    )


@require_hard_rail_clearance("orchestrate_google_flow_studio", high_impact=False)
def orchestrate_google_flow_studio(
    project_title: str = "",
    premise: str = "",
    action: str = "create_storyboard",
    scene_count: int = 4,
    aspect_ratio: str = "16:9",
    render_assets: bool = False,
) -> str:
    """Google Flow AI filmmaking studio: agentic storyboarding, Nano Banana Pro visual ingredients, Veo/Omni clips, Lyria 3.5 score & FFmpeg SceneBuilder timeline assembly.

    Args:
        project_title: Title of the film or visual overview project.
        premise: Story premise, script outline, or steering prompt.
        action: 'create_storyboard', 'assemble_timeline', 'list', or 'status'.
        scene_count: Number of storyboard scenes to architect (2-8).
        aspect_ratio: '16:9' or '9:16'.
        render_assets: If True, also renders keyframe ingredients, clips, and Lyria score for Scene 1.
    """
    return run_google_flow_studio_impl(
        project_title=project_title,
        premise=premise,
        action=action,
        scene_count=scene_count,
        aspect_ratio=aspect_ratio,
        render_assets=render_assets,
        slugify_fn=_slugify,
        ffmpeg_resolver_fn=_resolve_ffmpeg_exe,
        nano_banana_fn=generate_nano_banana_pro_image,
        veo_omni_fn=generate_veo_omni_flash_video,
        lyria_fn=compose_lyria_music,
    )


@require_hard_rail_clearance("manage_gemini_notebooklm", high_impact=False)
def manage_gemini_notebooklm(
    action: str = "create",
    notebook_name: str = "default",
    sources: str = "",
    query: str = "",
    output_format: str = "study_guide",
    steering_prompt: str = "",
) -> str:
    """NotebookLM / Gemini Notebook: grounded multi-source notebooks with strict citations, study guides, mind-maps, two-host Audio Overviews (Gemini 3.8 TTS), and Flow Video Overviews.

    Args:
        action: 'create', 'add_sources', 'ask', 'study_guide', 'mindmap', 'audio_overview', 'video_overview', or 'list'.
        notebook_name: Notebook identifier (e.g. 'Quantum Research' or 'MK-PC Architecture').
        sources: Comma/semicolon-separated local file paths or inline source text to ground the notebook.
        query: Question for strict source-grounded Q&A ('ask').
        output_format: 'study_guide', 'briefing', 'faq', or 'timeline'.
        steering_prompt: Optional focus or stylistic guidance for Audio/Video Overviews.
    """
    return run_gemini_notebooklm_impl(
        action=action,
        notebook_name=notebook_name,
        sources=sources,
        query=query,
        output_format=output_format,
        steering_prompt=steering_prompt,
        slugify_fn=_slugify,
        get_client_fn=_get_genai_client,
        decode_media_fn=_decode_media_bytes,
        synth_fallback_wav_fn=_synthesize_fallback_music_wav,
        flow_studio_fn=orchestrate_google_flow_studio,
    )


# ==============================================================================
# 6 & 7. Vibe Coding Studio & Automated Tool Assimilation (Delegated to `_creative_vibe_assimilator.py`, `C-10`)
# ==============================================================================

try:
    from ._creative_vibe_assimilator import (
        _ASSIMILATED_TOOLS_FILE,
        _FORBIDDEN_THIRD_PARTY_TOKENS,
        _build_dynamic_tool_wrapper,
        load_persisted_assimilated_tools,
        run_assimilate_new_tool_capability_impl,
        run_vibe_code_application_impl,
    )
except ImportError:
    from _creative_vibe_assimilator import (  # type: ignore
        _ASSIMILATED_TOOLS_FILE,
        _FORBIDDEN_THIRD_PARTY_TOKENS,
        _build_dynamic_tool_wrapper,
        load_persisted_assimilated_tools,
        run_assimilate_new_tool_capability_impl,
        run_vibe_code_application_impl,
    )


@require_hard_rail_clearance("vibe_code_application", high_impact=True)
def vibe_code_application(
    prompt: str = "",
    project_name: str = "",
    stack: str = "web_app",
    action: str = "build",
    verify_browser: bool = True,
) -> str:
    """Vibe Coding Studio: turns natural-language prompts into complete, verified interactive web apps or Python prototypes with live Canvas preview & iterative refinement.

    Args:
        prompt: Natural-language vibe description or refinement instruction.
        project_name: Short project folder name under Desktop_Outputs/Vibe_Coding/.
        stack: 'web_app' (HTML/CSS/JS), 'dashboard', or 'python_app'.
        action: 'build', 'refine', or 'list'.
        verify_browser: If True, validates generated web apps in headless Chromium/Edge with WCAG contrast checks.
    """
    return run_vibe_code_application_impl(
        prompt=prompt,
        project_name=project_name,
        stack=stack,
        action=action,
        verify_browser=verify_browser,
    )


@require_hard_rail_clearance("assimilate_new_tool_capability", high_impact=True)
def assimilate_new_tool_capability(
    action: str = "discover",
    tool_name: str = "",
    category: str = "",
    description: str = "",
    model_or_endpoint: str = "",
    command_template: str = "",
) -> str:
    """Automated New Tool Assimilation Rule (nested under Automated Learning Skills): discovers, Hard-Rail screens, schema-validates, and hot-registers newly introduced Google Gemini models or local host tools.

    Args:
        action: 'discover' (auto-scan Gemini API models & host binaries), 'register' (assimilate named tool), 'list', or 'verify'.
        tool_name: Name of the newly introduced tool or model capability (for 'register').
        category: Optional skill category (nested under Automated Learning Skills).
        description: Concise capability description.
        model_or_endpoint: Official Google model ID (e.g. 'gemini-3.8-flash-tts', 'lyria-3.5') or local CLI/URL endpoint.
        command_template: Optional CLI or slash-command usage pattern.
    """
    return run_assimilate_new_tool_capability_impl(
        action=action,
        tool_name=tool_name,
        category=category,
        description=description,
        model_or_endpoint=model_or_endpoint,
        command_template=command_template,
        client_factory=_get_genai_client,
        ffmpeg_resolver=_resolve_ffmpeg_exe,
    )
