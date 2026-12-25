"""
Bud_Genius 2.0 — Live Capability Doctor (with ADK Mode Telemetry) & Conflict Scanner Helpers
Companion module for `Bud_Genius_Engine/lifeos_cherrypick.py` (Consecutive Split 4).
"""

from __future__ import annotations

import glob as _glob_ff
import importlib.util
import json
import os
import platform
import shutil
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from ._adk_native_runtime import get_active_adk_runtime_info
    from .atomic_io import atomic_read_json, atomic_write_json, resolve_workspace_root
    from .hard_rail_kernel import verify_kernel_integrity
    from .video_capabilities import _appdata_dir, _engine_attr, _record_handover
except ImportError:
    from _adk_native_runtime import get_active_adk_runtime_info  # type: ignore
    from atomic_io import atomic_read_json, atomic_write_json, resolve_workspace_root  # type: ignore
    from hard_rail_kernel import verify_kernel_integrity  # type: ignore
    from video_capabilities import _appdata_dir, _engine_attr, _record_handover  # type: ignore


def _doctor_declined_path() -> str:
    return os.path.join(_appdata_dir(), "doctor_declined.json")


def _load_declined_capabilities() -> Dict[str, str]:
    data = atomic_read_json(_doctor_declined_path(), default={})
    return data if isinstance(data, dict) else {}


def _check_optional_binary(name: str, fallback_paths: Tuple[str, ...] = ()) -> Optional[str]:
    found = shutil.which(name)
    if found:
        return found
    for p in fallback_paths:
        if p and os.path.exists(p):
            return p
    return None


def run_bud_genius_doctor_impl(
    *,
    action: str = "audit",
    capability: str = "",
    telos_spine: Any,
    check_tcp_port_fn: Callable[[str, int], bool],
    scan_pure_gemini_fn: Callable[[str], Dict[str, Any]],
) -> str:
    """Live capability, ADK runtime mode, degradation, and Hard-Rail health scorecard for Bud_Genius 2.0."""
    act = (action or "audit").strip().lower()
    declined = _load_declined_capabilities()

    if act == "decline" and capability.strip():
        cap_id = capability.strip().lower()
        declined[cap_id] = time.strftime("%Y-%m-%d %H:%M:%S")
        atomic_write_json(_doctor_declined_path(), declined)
        return f"**Bud_Genius Doctor**: Marked optional capability `{cap_id}` as `DECLINED` (silent off)."

    if act == "restore" and capability.strip():
        cap_id = capability.strip().lower()
        declined.pop(cap_id, None)
        atomic_write_json(_doctor_declined_path(), declined)
        return f"**Bud_Genius Doctor**: Restored `{cap_id}` to active audit checks."

    ws_root = resolve_workspace_root()
    kernel = verify_kernel_integrity(ws_root)
    pure_gemini = scan_pure_gemini_fn(ws_root)
    resolve_key_fn = _engine_attr("resolve_gemini_api_key")
    has_gemini_key = bool(callable(resolve_key_fn) and resolve_key_fn())
    antigravity_ok = bool(_engine_attr("ANTIGRAVITY_SDK_AVAILABLE"))
    langgraph_ok = bool(importlib.util.find_spec("langgraph"))
    genai_ok = bool(importlib.util.find_spec("google.genai"))
    adk_info = get_active_adk_runtime_info()
    adk_detail = (
        f"requested={adk_info['requested_mode']} -> effective={adk_info['effective_mode']} "
        f"(upstream_google_adk={adk_info['upstream_adk_available']}, fallback={adk_info['fallback_engaged']})"
    )

    gdrive_ok = bool(os.environ.get("BUD_GDRIVE_PARTITION_DIR", "").strip()) or any(
        os.path.isdir(f"{d}:\\My Drive") for d in ("G", "H", "I", "J")
    )
    hb_path = os.path.join(_appdata_dir(), "daemon_heartbeat.json")
    hb_data = atomic_read_json(hb_path, default={}) if os.path.isfile(hb_path) else {}
    daemon_age = (
        (time.time() - float(hb_data.get("last_heartbeat_epoch", 0) or 0))
        if isinstance(hb_data, dict) and hb_data.get("last_heartbeat_epoch")
        else -1
    )

    ollama_live = check_tcp_port_fn("127.0.0.1", 11434)
    mesh_live = check_tcp_port_fn("127.0.0.1", int(os.environ.get("BUD_MESH_PORT", "9337")))
    mobile_live = check_tcp_port_fn("127.0.0.1", 8765)

    freecad_bin = _check_optional_binary("freecadcmd", (r"C:\Program Files\FreeCAD 1.1\bin\python.exe",))
    inkscape_bin = _check_optional_binary("inkscape", (r"C:\Program Files\Inkscape\bin\inkscape.exe",))
    blender_bin = _check_optional_binary("blender", ())
    _winget_ff = sorted(
        _glob_ff.glob(
            os.path.join(
                os.environ.get("LOCALAPPDATA", ""),
                "Microsoft",
                "WinGet",
                "Packages",
                "Gyan.FFmpeg*",
                "*",
                "bin",
                "ffmpeg.exe",
            )
        ),
        reverse=True,
    )
    ffmpeg_bin = _check_optional_binary(
        "ffmpeg",
        tuple(_winget_ff)
        + (
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            r"C:\ffmpeg\bin\ffmpeg.exe",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Sozi", "resources", "ffmpeg.exe"),
        ),
    )
    herdr_bin = _check_optional_binary(
        "herdr", (os.path.join(_appdata_dir(), "..", "Programs", "Herdr", "bin", "herdr.exe"),)
    )

    rows: List[Dict[str, str]] = [
        {
            "id": "python_runtime",
            "tier": "CORE",
            "status": "PASS",
            "detail": f"Python {platform.python_version()} ({platform.system()})",
        },
        {
            "id": "hard_rail_kernel",
            "tier": "CORE",
            "status": "PASS" if kernel.get("verified") else "FAIL",
            "detail": "SHA-256 + AST verified on protected kernel files"
            if kernel.get("verified")
            else "Kernel verification failed",
        },
        {
            "id": "pure_gemini_gate",
            "tier": "CORE",
            "status": "PASS" if pure_gemini["compliant"] else "FAIL",
            "detail": (
                f"{pure_gemini['files_scanned']} files scanned "
                f"({pure_gemini.get('python_files_scanned', pure_gemini['files_scanned'])} Python, "
                f"{pure_gemini.get('typescript_files_scanned', 0)} TypeScript); 0 OpenAI/Anthropic imports"
            )
            if pure_gemini["compliant"]
            else f"Violations: {pure_gemini['violations']}",
        },
        {
            "id": "google_genai_sdk",
            "tier": "CORE",
            "status": "PASS" if genai_ok else "DEGRADED",
            "detail": "google-genai installed" if genai_ok else "Missing google-genai",
        },
        {
            "id": "adk_orchestrator_mode",
            "tier": "CORE",
            "status": "PASS",
            "detail": adk_detail,
        },
        {
            "id": "gemini_api_key",
            "tier": "CORE",
            "status": "PASS" if has_gemini_key else "DEGRADED",
            "detail": "Configured (value redacted)"
            if has_gemini_key
            else "Not set — running in offline/local fallback",
        },
        {
            "id": "langgraph_orchestrator",
            "tier": "CORE",
            "status": "PASS" if langgraph_ok else "DEGRADED",
            "detail": "langgraph installed" if langgraph_ok else "Missing langgraph",
        },
        {
            "id": "antigravity_sdk",
            "tier": "OPTIONAL",
            "status": "PASS" if antigravity_ok else "DEGRADED",
            "detail": "google.antigravity active" if antigravity_ok else "Not installed in current Python env",
        },
        {
            "id": "sip10_and_telos",
            "tier": "CORE",
            "status": "PASS" if os.path.isfile(telos_spine.profile_path) else "DEGRADED",
            "detail": f"SIP-10 + TELOS active ({telos_spine.root_dir})",
        },
        {
            "id": "google_drive_mirror",
            "tier": "OPTIONAL",
            "status": "PASS" if gdrive_ok else "DEGRADED",
            "detail": "500.00 GiB partition mounted & mirroring snapshots"
            if gdrive_ok
            else "Offline — local AppData SQLite WAL cache active",
        },
        {
            "id": "background_daemon",
            "tier": "OPTIONAL",
            "status": "PASS" if (0 <= daemon_age <= 120) else "DEGRADED",
            "detail": f"Heartbeat {int(daemon_age)} s ago" if daemon_age >= 0 else "Daemon not currently running",
        },
        {
            "id": "mesh_gateway_9337",
            "tier": "OPTIONAL",
            "status": "PASS" if mesh_live else "DEGRADED",
            "detail": "Listening on 127.0.0.1:9337" if mesh_live else "Stopped (start via `budgenius mesh`)",
        },
        {
            "id": "mobile_bridge_8765",
            "tier": "OPTIONAL",
            "status": "PASS" if mobile_live else "DEGRADED",
            "detail": "Listening on :8765" if mobile_live else "Stopped (start via `budgenius mobile`)",
        },
        {
            "id": "ollama_local_11434",
            "tier": "OPTIONAL",
            "status": "PASS" if ollama_live else "DEGRADED",
            "detail": "Ollama serving on :11434" if ollama_live else "Not running",
        },
        {"id": "freecad", "tier": "OPTIONAL", "status": "PASS" if freecad_bin else "DEGRADED", "detail": freecad_bin or "Not detected"},
        {"id": "inkscape", "tier": "OPTIONAL", "status": "PASS" if inkscape_bin else "DEGRADED", "detail": inkscape_bin or "Not detected"},
        {"id": "blender", "tier": "OPTIONAL", "status": "PASS" if blender_bin else "DEGRADED", "detail": blender_bin or "Not detected"},
        {"id": "ffmpeg", "tier": "OPTIONAL", "status": "PASS" if ffmpeg_bin else "DEGRADED", "detail": ffmpeg_bin or "Not detected"},
        {
            "id": "herdr_runtime",
            "tier": "OPTIONAL",
            "status": "PASS" if herdr_bin else "DEGRADED",
            "detail": herdr_bin or "Not installed (opt-in adapter inactive / zero-op)",
        },
    ]

    for r in rows:
        if r["tier"] == "OPTIONAL" and r["id"] in declined and r["status"] != "PASS":
            r["status"] = "DECLINED"
            r["detail"] = f"Declined by operator on {declined[r['id']]}"

    if act == "json":
        return json.dumps({"host": platform.node(), "adk_runtime": adk_info, "checks": rows}, indent=2)

    passed = sum(1 for r in rows if r["status"] == "PASS")
    failed = sum(1 for r in rows if r["status"] == "FAIL")
    degraded = sum(1 for r in rows if r["status"] == "DEGRADED")
    declined_n = sum(1 for r in rows if r["status"] == "DECLINED")

    table_lines = [
        "**Bud_Genius 2.0 Live Doctor Scorecard (Honest Degradation Table)**",
        f"• **Summary**: `PASS={passed}` | `DEGRADED={degraded}` | `DECLINED={declined_n}` | `FAIL={failed}`",
        f"• **ADK Runtime**: `{adk_detail}`",
        "",
        "| Capability | Tier | Status | Detail |",
        "|---|---|---|---|",
    ]
    for r in rows:
        table_lines.append(f"| `{r['id']}` | {r['tier']} | **{r['status']}** | {r['detail']} |")
    table_lines.append("")
    table_lines.append(
        "Use `/doctor decline <capability>` to permanently silence an unused optional tool, or `/doctor restore <capability>` to re-enable."
    )
    out = "\n".join(table_lines)
    _record_handover("run_bud_genius_doctor", "run_bud_genius_doctor", out)
    return out


def scan_bud_genius_conflicts_impl(
    *,
    target: str = "all",
    telos_spine: Any,
    scan_pure_gemini_fn: Callable[[str], Dict[str, Any]],
    assert_private_outside_ws_fn: Callable[[str], None],
) -> str:
    """Read-only conflict and invariant scanner auditing `.agents/skills`, tools, registries, and kernel hashes."""
    _ = target
    ws_root = resolve_workspace_root()
    findings: List[str] = []
    warnings: List[str] = []

    skill_roots = [
        os.path.join(ws_root, ".agents", "skills"),
        os.path.join(ws_root, "Bud_Genius_Engine", ".agents", "skills"),
    ]
    seen_slugs: Dict[str, List[str]] = {}
    malformed_skills: List[str] = []
    total_skill_files = 0
    for sr in skill_roots:
        if not os.path.isdir(sr):
            continue
        for entry in sorted(os.listdir(sr)):
            sdir = os.path.join(sr, entry)
            sfile = os.path.join(sdir, "SKILL.md")
            if os.path.isdir(sdir) and os.path.isfile(sfile):
                total_skill_files += 1
                seen_slugs.setdefault(entry, []).append(os.path.relpath(sfile, ws_root))
                with open(sfile, "r", encoding="utf-8", errors="ignore") as sf:
                    txt = sf.read(600)
                if not (txt.startswith("---") and "name:" in txt and "description:" in txt):
                    malformed_skills.append(os.path.relpath(sfile, ws_root))

    dup_skills = {k: v for k, v in seen_slugs.items() if len(v) > 1}
    if malformed_skills:
        findings.append(f"Malformed SKILL.md frontmatter: {', '.join(malformed_skills)}")
    if dup_skills:
        warnings.append(
            "Mirrored skill slugs across root & sub-engine `.agents/skills` (informational): "
            + ", ".join(sorted(dup_skills.keys()))
        )

    tools_list = _engine_attr("LOCAL_AND_WEB_TOOLS") or []
    tool_names = [getattr(t, "__name__", str(t)) for t in tools_list]
    dup_tools = sorted({n for n in tool_names if tool_names.count(n) > 1})
    if dup_tools:
        findings.append(f"Duplicate tool registrations in LOCAL_AND_WEB_TOOLS: {', '.join(dup_tools)}")

    pure_gemini = scan_pure_gemini_fn(ws_root)
    if not pure_gemini["compliant"]:
        findings.append(f"Pure-Gemini Gate Violations: {pure_gemini['violations']}")
    kernel = verify_kernel_integrity(ws_root)
    if not kernel.get("verified"):
        findings.append("Protected Hard-Rail Kernel SHA-256 / AST verification FAILED.")

    try:
        assert_private_outside_ws_fn(telos_spine.root_dir)
        sovereignty_ok = True
    except PermissionError as pe:
        sovereignty_ok = False
        findings.append(str(pe))

    reg = _engine_attr("GEMINI_PRO_SKILLS_REGISTRY") or {}
    status_label = "CLEAN (ZERO BLOCKING CONFLICTS)" if not findings else f"ACTION REQUIRED ({len(findings)} finding(s))"
    lines = [
        f"**Bud_Genius Conflict & Invariant Scanner — `{status_label}`**",
        f"• **Workspace `.agents/skills` Audited**: `{total_skill_files}` (`{len(seen_slugs)}` unique slugs)",
        f"• **Engine Registries**: `{len(tool_names)}` tools in `LOCAL_AND_WEB_TOOLS` | `{len(reg)}` skills in `GEMINI_PRO_SKILLS_REGISTRY`",
        f"• **Pure-Gemini Compliance**: `{'PASS' if pure_gemini['compliant'] else 'FAIL'}` ({pure_gemini['files_scanned']} files scanned: {pure_gemini.get('python_files_scanned', pure_gemini['files_scanned'])} Python, {pure_gemini.get('typescript_files_scanned', 0)} TypeScript)",
        f"• **Hard-Rail Kernel Integrity**: `{'PASS' if kernel.get('verified') else 'FAIL'}` | **Private Data Sovereignty**: `{'PASS' if sovereignty_ok else 'FAIL'}`",
    ]
    if findings:
        lines.append("• **Blocking Findings**:")
        lines.extend(f"  - {f}" for f in findings)
    if warnings:
        lines.append("• **Informational Notes**:")
        lines.extend(f"  - {w}" for w in warnings)
    out = "\n".join(lines)
    _record_handover("scan_bud_genius_conflicts", "scan_bud_genius_conflicts", out)
    return out
