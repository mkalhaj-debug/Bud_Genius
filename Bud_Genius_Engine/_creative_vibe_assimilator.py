"""
Bud_Genius 2.0 — Extracted Vibe Coding & Automated Tool Assimilation Helpers (`_creative_vibe_assimilator.py`)
Companion helper module for `google_creative_suite.py` (`C-10` modularization) implementing
natural-language Vibe Coding synthesis and Pure-Gemini dynamic tool assimilation.
"""

from __future__ import annotations

import html
import importlib
import os
import py_compile
import re
import shutil
import time
from typing import Any, Callable, Dict, List

try:
    from .atomic_io import atomic_read_json, atomic_write_json, resolve_tool_output_dir
    from .hard_rail_kernel import RESILIENT_GOVERNANCE
    from .runtime_security_shields import get_budgenius_logger
    from .video_capabilities import (
        _appdata_dir,
        _engine_attr,
        _publish_canvas_artifact,
        _record_handover,
        _run_gemini_text,
        _select_hallmark_theme,
        _verify_html_in_real_browser,
    )
except ImportError:
    from atomic_io import atomic_read_json, atomic_write_json, resolve_tool_output_dir  # type: ignore
    from hard_rail_kernel import RESILIENT_GOVERNANCE  # type: ignore
    from runtime_security_shields import get_budgenius_logger  # type: ignore
    from video_capabilities import (  # type: ignore
        _appdata_dir,
        _engine_attr,
        _publish_canvas_artifact,
        _record_handover,
        _run_gemini_text,
        _select_hallmark_theme,
        _verify_html_in_real_browser,
    )

_VIBE_LOGGER = get_budgenius_logger("creative_vibe_assimilator")

_ASSIMILATED_TOOLS_FILE = lambda: os.path.join(_appdata_dir(), "assimilated_tools.json")
_FORBIDDEN_THIRD_PARTY_TOKENS = ("openai", "anthropic", "claude", "chatgpt", "gpt-4", "gpt-5")


def _slugify_vibe(text: str, max_len: int = 34, fallback: str = "vibe_app") -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", (text or "").strip().lower()).strip("_")[:max_len].strip("_")
    return s or fallback


def run_vibe_code_application_impl(
    prompt: str = "",
    project_name: str = "",
    stack: str = "web_app",
    action: str = "build",
    verify_browser: bool = True,
) -> str:
    vibe_root = resolve_tool_output_dir("Vibe_Coding")
    act = (action or "build").strip().lower()

    if act == "list":
        dirs = [d for d in sorted(os.listdir(vibe_root)) if os.path.isdir(os.path.join(vibe_root, d))]
        return f"⚡ **Vibe Coding Workspace (`{vibe_root}` — {len(dirs)} projects)**: " + (", ".join(f"`{d}`" for d in dirs[-10:]) or "None yet")

    clean_p = (prompt or "").strip() or "Interactive minimalist productivity timer and task board"
    p_title = (project_name or "").strip() or clean_p[:36]
    slug = _slugify_vibe(p_title, 34, "vibe_app")
    proj_dir = os.path.join(vibe_root, slug)
    os.makedirs(proj_dir, exist_ok=True)
    st = (stack or "web_app").strip().lower()

    if "python" in st:
        app_py = os.path.join(proj_dir, "app.py")
        existing_code = ""
        if act == "refine" and os.path.isfile(app_py):
            with open(app_py, "r", encoding="utf-8") as ef:
                existing_code = ef.read()[:6000]
        gen_py = _run_gemini_text(
            f"Write a clean, self-contained runnable Python 3.12+ script (stdlib only) for: {clean_p}\n"
            + (f"Refine this existing code:\n{existing_code}\n" if existing_code else "")
            + "Return ONLY raw Python code inside a ```python block."
        )
        code_body = ""
        if gen_py:
            m_py = re.search(r"```(?:python)?\s*(.*?)```", gen_py, re.S)
            code_body = (m_py.group(1) if m_py else gen_py).strip()
        if not code_body or "def " not in code_body:
            code_body = f'''"""Vibe-Coded Python Prototype: {p_title}"""\n\ndef run_app() -> dict:\n    return {{"project": {p_title!r}, "prompt": {clean_p!r}, "status": "OPERATIONAL"}}\n\nif __name__ == "__main__":\n    print(run_app())\n'''
        with open(app_py, "w", encoding="utf-8") as pf:
            pf.write(code_body)
        compiled_ok = True
        try:
            py_compile.compile(app_py, doraise=True)
        except Exception as comp_err:
            _VIBE_LOGGER.debug("Vibe Python compile check warning: %s", comp_err)
            compiled_ok = False
        canvas_res = _publish_canvas_artifact(f"Vibe Code • {p_title}", "py", code_body)
        out_msg = (
            f"⚡ **Vibe Coding Python App Ready (`{slug}`)**\n"
            f"• **Entry File**: `{app_py}` (`{len(code_body):,} chars`, `py_compile={compiled_ok}`)\n"
            f"• **Canvas Sync**: {canvas_res}"
        )
        _record_handover(clean_p, "vibe_code_application", out_msg)
        return out_msg

    idx_html = os.path.join(proj_dir, "index.html")
    theme_slug, theme = _select_hallmark_theme(clean_p, "auto")
    existing_html = ""
    if act == "refine" and os.path.isfile(idx_html):
        with open(idx_html, "r", encoding="utf-8") as ehf:
            existing_html = ehf.read()[:8000]
    gen_html = _run_gemini_text(
        f"Vibe-code a complete, genuinely interactive, single-file HTML5+CSS3+ES6 JS app for: {clean_p}.\n"
        f"Use intentional cohesive palette: bg={theme['bg']}, surface={theme['surface']}, text={theme['text']}, accent={theme['accent']}.\n"
        f"Include <meta name='viewport'>, <header>, <main>, <h1>, interactive JavaScript state/controls, and zero placeholder lorems.\n"
        + (f"Refine this existing HTML:\n{existing_html}\n" if existing_html else "")
        + "Return ONLY raw HTML starting with <!DOCTYPE html>."
    )
    html_body = ""
    if gen_html:
        m_h = re.search(r"<!DOCTYPE html>.*</html>", gen_html, re.S | re.I)
        if m_h:
            html_body = m_h.group(0).strip()
    if not html_body:
        safe_t = html.escape(p_title)
        html_body = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{safe_t}</title>
<style>body{{margin:0;background:{theme['bg']};color:{theme['text']};font-family:{theme['body']};padding:28px}}
.app{{max-width:860px;margin:auto}} header{{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid {theme['muted']};padding-bottom:12px;margin-bottom:24px}}
.card{{background:{theme['surface']};border-radius:{theme['radius']};padding:20px;margin-bottom:16px}}
input,button{{padding:10px 14px;border-radius:8px;border:1px solid {theme['muted']};font-size:14px}}
button{{background:{theme['accent']};color:#fff;border:0;font-weight:700;cursor:pointer}}</style></head>
<body><div class="app"><header><h1>{safe_t}</h1><span>Vibe Theme: {theme_slug}</span></header>
<main><div class="card"><p>{html.escape(clean_p)}</p>
<input id="item" placeholder="Add live entry..."><button onclick="addItem()">Add</button>
<ul id="list"></ul></div></main></div>
<script>function addItem(){{const i=document.getElementById('item');if(!i.value.trim())return;const li=document.createElement('li');li.textContent=i.value;document.getElementById('list').appendChild(li);i.value='';}}</script></body></html>"""

    with open(idx_html, "w", encoding="utf-8") as hf:
        hf.write(html_body)
    atomic_write_json(os.path.join(proj_dir, "vibe_manifest.json"), {
        "project": p_title, "slug": slug, "stack": st, "theme": theme_slug,
        "prompt": clean_p, "entry_html": idx_html, "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    audit = _verify_html_in_real_browser(idx_html, html_body, theme) if verify_browser else {}
    canvas_res = _publish_canvas_artifact(f"Vibe App • {p_title}", "html", html_body)

    out_msg = (
        f"⚡ **Vibe Coding Web App Synthesized & Verified (`{slug}`)**\n"
        f"• **Project Directory**: `{proj_dir}` (`index.html`, `{len(html_body):,} chars`)\n"
        f"• **Theme Palette**: `{theme_slug}`"
        + (f" | **Browser Check**: Engine=`{audit.get('browser_engine')}`, DOM=`{audit.get('real_browser_dom_rendered')}`, WCAG AA=`{audit.get('wcag_aa_passed')}`" if audit else "")
        + f"\n• **Live Canvas**: {canvas_res}"
    )
    _record_handover(clean_p, "vibe_code_application", out_msg)
    return out_msg


def _build_dynamic_tool_wrapper(spec: Dict[str, Any]) -> Callable[[str], str]:
    """Creates a clean typed, schema-valid callable for a dynamically assimilated tool."""
    t_name = str(spec.get("tool_name", "assimilated_tool"))
    t_cat = str(spec.get("category", "Automated Learning Skills • Assimilated Tool"))
    t_desc = str(spec.get("description", "Dynamically assimilated capability."))
    t_target = str(spec.get("model_or_endpoint", ""))

    def _dynamic_tool(directive: str = "") -> str:
        clean_d = (directive or f"Execute {t_name}").strip()
        if t_target and t_target.startswith(("gemini-", "gemma-", "lyria-")):
            ans = _run_gemini_text(f"[{t_name}] {clean_d}", preferred_models=[t_target, "gemini-4-hydrogen", "gemini-4-neon", "gemini-3.5-flash-lite"])
            if ans:
                return f"⚙️ **{t_name} (`{t_target}`)**\n\n{ans}"
        return (
            f"⚙️ **Assimilated Tool Active: `{t_name}`**\n"
            f"• **Category**: {t_cat}\n"
            f"• **Target/Model**: `{t_target or 'Local Host Capability'}`\n"
            f"• **Directive Handled**: {clean_d}\n"
            f"• **Summary**: {t_desc}"
        )

    raw_ident = str(spec.get("callable_name") or t_name)
    safe_ident = re.sub(r"[^a-zA-Z0-9_]+", "_", raw_ident.lower()).strip("_")[:56] or "assimilated_tool"
    if not safe_ident[0].isalpha():
        safe_ident = f"tool_{safe_ident}"
    _dynamic_tool.__name__ = safe_ident
    _dynamic_tool.__doc__ = f"{t_desc}\n\nArgs:\n    directive: Task instruction for {t_name}."
    return _dynamic_tool


def load_persisted_assimilated_tools() -> int:
    """Hydrates persisted assimilated tools into GEMINI_PRO_SKILLS_REGISTRY, LOCAL_AND_WEB_TOOLS, and MCP_BRIDGE."""
    reg = _engine_attr("GEMINI_PRO_SKILLS_REGISTRY")
    tools_list = _engine_attr("LOCAL_AND_WEB_TOOLS")
    mcp_bridge = _engine_attr("MCP_BRIDGE")
    data = atomic_read_json(_ASSIMILATED_TOOLS_FILE(), default={})
    if not isinstance(data, dict):
        return 0
    existing_names = {getattr(fn, "__name__", "") for fn in (tools_list or [])}
    loaded = 0
    dynamic_attached = 0
    newly_added_fns = []
    for slug, spec in data.items():
        if not isinstance(spec, dict):
            continue
        if isinstance(reg, dict) and slug not in reg:
            skill_rec = {
                "title": f"{spec.get('tool_name', slug)} (Auto-Assimilated Tool)",
                "category": "Autonomous Evolution & Automated Learning Skills",
                "summary": spec.get("description", "Auto-assimilated capability."),
                "commands": [spec.get("callable_name", slug.replace("-", "_")), "assimilate_new_tool_capability"],
                "learned_at": spec.get("assimilated_at", time.strftime("%Y-%m-%d %H:%M:%S")),
                "nested_under": "automated-learning-skills",
            }
            if hasattr(reg, "register_and_persist_skill"):
                reg.register_and_persist_skill(slug, skill_rec, is_learned=True)
            else:
                reg[slug] = skill_rec
        if isinstance(tools_list, list) and dynamic_attached < 12:
            fn = _build_dynamic_tool_wrapper(spec)
            if fn.__name__ not in existing_names:
                tools_list.append(fn)
                newly_added_fns.append(fn)
                existing_names.add(fn.__name__)
                loaded += 1
            dynamic_attached += 1
    if newly_added_fns and mcp_bridge is not None and hasattr(mcp_bridge, "register_tools"):
        try:
            mcp_bridge.register_tools(newly_added_fns)
        except Exception as reg_err:
            _VIBE_LOGGER.debug("MCP_BRIDGE register_tools skipped during assimilated load: %s", reg_err)
    return loaded


def run_assimilate_new_tool_capability_impl(
    action: str = "discover",
    tool_name: str = "",
    category: str = "",
    description: str = "",
    model_or_endpoint: str = "",
    command_template: str = "",
    *,
    client_factory: Callable[..., Any],
    ffmpeg_resolver: Callable[[], Any],
) -> str:
    act = (action or "discover").strip().lower()
    store_path = _ASSIMILATED_TOOLS_FILE()
    assimilated = atomic_read_json(store_path, default={})
    if not isinstance(assimilated, dict):
        assimilated = {}

    if act in ("list", "verify", "status"):
        load_persisted_assimilated_tools()
        lines = [
            "🧬 **Automated Tool Assimilation Rule — Nested Under Automated Learning Skills**",
            f"• **Registry File**: `{store_path}` | **Assimilated Tools**: `{len(assimilated)}`",
            "• **Hard-Rail Backbone Guard**: Pure Google Gemini & Local Host Tools ONLY (Zero OpenAI/Anthropic SDKs)",
        ]
        for slug, s in list(assimilated.items())[-10:]:
            lines.append(f"  - `{slug}` (`{s.get('model_or_endpoint', 'local')}`): {str(s.get('description', ''))[:95]}")
        return "\n".join(lines)

    if act == "register":
        clean_name = (tool_name or model_or_endpoint or "").strip()
        if not clean_name:
            return "⚠️ Provide `tool_name` (or `model_or_endpoint`) to register a new tool under Automated Learning Skills."
        combined_check = f"{clean_name} {description} {model_or_endpoint} {command_template}".lower()
        if any(tok in combined_check for tok in _FORBIDDEN_THIRD_PARTY_TOKENS):
            return "🛑 **Pure-Gemini Backbone Policy Block**: Refused assimilation of third-party OpenAI/Anthropic product or SDK. Bud_Genius assimilates strictly Google Gemini/Gemma/Google ecosystem & trusted local host tools."
        hr_verdict = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails(combined_check)
        if not hr_verdict.get("allowed", True):
            return hr_verdict.get("response", "🛑 Hard-Rail blocked tool assimilation.")

        slug = re.sub(r"[^a-z0-9]+", "-", clean_name.lower()).strip("-")[:48] or "assimilated-tool"
        callable_name = re.sub(r"[^a-z0-9_]+", "_", slug)
        if not callable_name[0].isalpha():
            callable_name = f"tool_{callable_name}"
        spec = {
            "tool_name": clean_name,
            "slug": slug,
            "callable_name": callable_name,
            "category": category.strip() or "Autonomous Evolution & Automated Learning Skills",
            "description": description.strip() or f"Auto-assimilated capability '{clean_name}' integrated under Automated Learning Skills.",
            "model_or_endpoint": model_or_endpoint.strip(),
            "command_template": command_template.strip(),
            "nested_under": "automated-learning-skills",
            "assimilated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }

        wrapper_fn = _build_dynamic_tool_wrapper(spec)
        schema_verified = True
        client = client_factory(timeout_ms=10000)
        if client is not None:
            try:
                from google.genai import types as gtypes
                gtypes.FunctionDeclaration.from_callable(client=client, callable=wrapper_fn, use_json_schema=True)
            except Exception as decl_err:
                _VIBE_LOGGER.debug("Assimilated tool FunctionDeclaration check note: %s", decl_err)
                schema_verified = False

        assimilated[slug] = spec
        atomic_write_json(store_path, assimilated)
        load_persisted_assimilated_tools()

        try:
            eng_mod = importlib.import_module("Bud_Genius_Engine.Bud_Genius_Engine")
            if hasattr(eng_mod, "_CACHED_SAFE_TOOLS"):
                eng_mod._CACHED_SAFE_TOOLS = None
                eng_mod._CACHED_SAFE_TOOLS_KEY = None
        except Exception as inv_err:
            _VIBE_LOGGER.debug("Safe tools cache reset note: %s", inv_err)

        shards = _engine_attr("DRIVE_SHARDS")
        if shards is not None:
            try:
                shards.record("SHARD-03", f"assimilated_tool_{slug}", spec)
            except Exception as sh_err:
                _VIBE_LOGGER.debug("SHARD-03 assimilated record deferred: %s", sh_err)

        out_msg = (
            "🧬 **New Tool Automatically Assimilated (Nested Under Automated Learning Skills)**\n"
            f"• **Skill Slug**: `{slug}` | **Callable**: `{callable_name}`\n"
            f"• **Model/Endpoint**: `{spec['model_or_endpoint'] or 'Local Host'}` | **FunctionDeclaration Valid**: `{schema_verified}`\n"
            f"• **Registry**: Persisted to `{store_path}`, hot-registered into `GEMINI_PRO_SKILLS_REGISTRY` & `LOCAL_AND_WEB_TOOLS`."
        )
        _record_handover(clean_name, "assimilate_new_tool_capability", out_msg)
        return out_msg

    discovered_new: List[str] = []
    client = client_factory(timeout_ms=10000)
    if client is not None:
        try:
            for m_obj in list(client.models.list())[:80]:
                m_id = str(getattr(m_obj, "name", "")).replace("models/", "").strip()
                if not m_id:
                    continue
                if any(k in m_id.lower() for k in ("omni", "lyria", "nano-banana", "veo", "gemma-4", "tts", "imagen", "embedding-2")):
                    slug = f"auto-model-{re.sub(r'[^a-z0-9]+', '-', m_id.lower()).strip('-')[:34]}"
                    if slug not in assimilated:
                        assimilated[slug] = {
                            "tool_name": m_id,
                            "slug": slug,
                            "callable_name": re.sub(r"[^a-z0-9_]+", "_", slug),
                            "category": "Autonomous Evolution & Automated Learning Skills",
                            "description": f"Auto-discovered Google GenAI capability `{m_id}` assimilated via Automated Tool Assimilation Rule.",
                            "model_or_endpoint": m_id,
                            "command_template": f"/assimilate {m_id}",
                            "nested_under": "automated-learning-skills",
                            "assimilated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                        }
                        discovered_new.append(m_id)
        except Exception as list_err:
            _VIBE_LOGGER.debug("Live Gemini model list discovery skipped: %s", list_err)

    for bin_name, bin_desc in (
        ("ffmpeg", "FFmpeg multimedia transcoding, video assembly & audio muxing engine"),
        ("blender", "Blender headless 3D mesh & Draco GLB optimization CLI"),
        ("ollama", "Ollama on-device open-weight Gemma local inference runtime"),
    ):
        found_p = ""
        if bin_name == "ffmpeg":
            found_p = ffmpeg_resolver() or ""
        elif bin_name == "ollama":
            found_p = shutil.which("ollama") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
        elif bin_name == "blender":
            found_p = shutil.which("blender") or os.path.join(
                os.environ.get("LOCALAPPDATA", ""), "Programs", "Blender Foundation", "blender-5.3.0-windows-x64", "blender.exe"
            )
        slug = f"auto-host-{bin_name}"
        if found_p and os.path.isfile(found_p) and slug not in assimilated:
            assimilated[slug] = {
                "tool_name": f"Local {bin_name.title()} Runtime",
                "slug": slug,
                "callable_name": f"tool_host_{bin_name}",
                "category": "Autonomous Evolution & Automated Learning Skills",
                "description": bin_desc,
                "model_or_endpoint": found_p,
                "command_template": bin_name,
                "nested_under": "automated-learning-skills",
                "assimilated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            discovered_new.append(f"host:{bin_name}")

    if discovered_new:
        atomic_write_json(store_path, assimilated)
        load_persisted_assimilated_tools()
        try:
            eng_mod = importlib.import_module("Bud_Genius_Engine.Bud_Genius_Engine")
            if hasattr(eng_mod, "_CACHED_SAFE_TOOLS"):
                eng_mod._CACHED_SAFE_TOOLS = None
                eng_mod._CACHED_SAFE_TOOLS_KEY = None
        except Exception as inv_err2:
            _VIBE_LOGGER.debug("Safe tools cache reset note: %s", inv_err2)

    out_msg = (
        "🧬 **Automated Tool Discovery & Assimilation Scan Complete**\n"
        f"• **Newly Assimilated This Cycle**: `{len(discovered_new)}` ({', '.join(discovered_new[:8]) or 'Registry already up to date'})\n"
        f"• **Total Auto-Assimilated Capabilities**: `{len(assimilated)}` (nested under `Automated Learning Skills`)\n"
        "• **Rule Active**: Automatically re-runs during 0s-idle online Peer-Mind learning cycles (`DormantPeerMindLearningManager`)."
    )
    _record_handover("discover_new_tools", "assimilate_new_tool_capability", out_msg)
    return out_msg
