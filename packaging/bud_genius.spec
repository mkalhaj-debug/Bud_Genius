# -*- mode: python ; coding: utf-8 -*-
"""
Bud_Genius 2.0 (v2.0.1) — PyInstaller Windows x64 (--onedir, --windowed) Specification.
Bundles the pywebview Edge WebView2 HTML5/CSS3/ES6 shell, Bud_Genius_Engine, lazy MCP tools,
externalized Markdown skills, and DEF-02 protected kernel files with zero secrets or Tkinter bloat.
"""

import os
from PyInstaller.utils.hooks import (
    collect_all,
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

_SPEC_DIR = os.path.abspath(SPECPATH)
_REPO_ROOT = os.path.abspath(os.path.join(_SPEC_DIR, ".."))

_FORBIDDEN_DIRS = {
    "__pycache__",
    ".git",
    ".venv",
    "venv",
    "env",
    "build",
    "dist",
    "logs",
    "restore_points",
    "legacy_json_backup",
}

_FORBIDDEN_EXACT_NAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "credentials.json",
    "token.json",
    "service_account.json",
    "application_default_credentials.json",
    "settings.json",
    "learned_skills.json",
    "assimilated_tools.json",
    "doctor_declined.json",
    "daemon_heartbeat.json",
}

_FORBIDDEN_EXTENSIONS = (
    ".db",
    ".db-wal",
    ".db-shm",
    ".sqlite",
    ".sqlite3",
    ".token",
    ".key",
    ".pem",
    ".pfx",
    ".p12",
    ".kdbx",
    ".log",
    ".pid",
    ".signal",
    ".pyc",
    ".pyo",
    ".tmp",
    ".bak",
)


def _is_safe_bundled_data_file(filename: str) -> bool:
    low = filename.lower()
    if low == ".env.example":
        return True
    if low in _FORBIDDEN_EXACT_NAMES or low.startswith(".env.") or low.startswith("bud_genius_state"):
        return False
    if low.endswith(_FORBIDDEN_EXTENSIONS):
        return False
    return True


def _collect_clean_workspace_dir(rel_dir: str) -> list[tuple[str, str]]:
    """Collects non-secret static assets from `rel_dir` preserving directory layout under `_MEIPASS`."""
    src_root = os.path.join(_REPO_ROOT, *rel_dir.split("/"))
    collected: list[tuple[str, str]] = []
    if not os.path.isdir(src_root):
        return collected
    for cur_root, dirs, files in os.walk(src_root):
        dirs[:] = sorted(d for d in dirs if d not in _FORBIDDEN_DIRS)
        rel_dest = os.path.relpath(cur_root, _REPO_ROOT)
        for fn in sorted(files):
            if not _is_safe_bundled_data_file(fn):
                continue
            collected.append((os.path.join(cur_root, fn), rel_dest))
    return collected


datas: list[tuple[str, str]] = []
binaries: list[tuple[str, str]] = []
hiddenimports: list[str] = [
    # Lazy-loaded MCP domain tool modules & internal tool helpers
    "tools",
    "tools.os_filesystem",
    "tools.cad_3d_engineering",
    "tools.creative_media_suite",
    "tools.quant_trading",
    "tools.workspace_comms",
    "tools.mesh_cluster",
    "tools.lifeos_cognition",
    "tools._shared",
    "tools._antigravity_ide_helpers",
    "tools._inkscape_sozi_helpers",
    "tools._peermind_curriculum_data",
    # UI Bridge & Companion daemons/gateways
    "ui_web",
    "ui_web.bridge_api",
    "bud_genius_daemon",
    "bud_genius_mobile_bridge",
    "bud_genius_mesh_gateway",
    "comms_daemon",
    # WebView2 / Python.NET / Google GenAI runtime backbones
    "webview",
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "clr",
    "pythonnet",
    "clr_loader",
    "cffi",
    "google.genai",
    "google.genai.types",
]

# Required workspace data trees & DEF-02 protected kernel source files for frozen SHA-256 verification
for _rel_tree in ("ui_web", "skills", ".agents", "assets", "tools"):
    datas.extend(_collect_clean_workspace_dir(_rel_tree))

datas.append((os.path.join(_REPO_ROOT, "Bud_Genius_Engine", "hard_rail_kernel.py"), "Bud_Genius_Engine"))
datas.append((os.path.join(_REPO_ROOT, "bud_genius_daemon.py"), "."))

# Collect WebView2 DLLs, pythonnet/clr_loader runtime assemblies, and TLS CA bundle
datas.extend(collect_data_files("webview"))
binaries.extend(collect_dynamic_libs("webview"))
datas.extend(collect_data_files("certifi"))

for _net_pkg in ("pythonnet", "clr_loader"):
    _d, _b, _h = collect_all(_net_pkg)
    datas.extend(_d)
    binaries.extend(_b)
    hiddenimports.extend(_h)

for _sub_pkg in ("Bud_Genius_Engine", "tools", "ui_web", "webview", "google.genai"):
    hiddenimports.extend(collect_submodules(_sub_pkg))

try:
    hiddenimports.extend(collect_submodules("google.antigravity"))
except Exception:
    pass

# Deduplicate hiddenimports while preserving deterministic order
_seen_hi: set[str] = set()
_unique_hiddenimports: list[str] = []
for _mod in hiddenimports:
    if _mod and _mod not in _seen_hi:
        _seen_hi.add(_mod)
        _unique_hiddenimports.append(_mod)

excludes = [
    "tkinter",
    "_tkinter",
    "customtkinter",
    "pytest",
    "_pytest",
    "pip",
    "setuptools",
    "wheel",
    "PyInstaller",
    "auto_py_to_exe",
    "IPython",
    "jupyter",
    "notebook",
    "matplotlib",
    "scipy",
    "torch",
    "tensorflow",
    "cv2",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "wx",
    "pandas",
    "gevent",
    "pocketsphinx",
    "pandas.tests",
    "numpy.tests",
    "test_gear_eval_suite",
    "test_bud_genius_100_final_polish",
    "test_final_100_polish",
    "test_sqlite_500gb_partition",
    "test_herdr_bridge",
    "test_lifeos_cherrypick",
    "test_langgraph_agent",
    "test_freecad_cad_pdf",
    "stress_test",
    "dispatch_test",
]

_ICON_CANDIDATE = os.path.join(_REPO_ROOT, "assets", "bud_genius.ico")
_ICON_PATH = _ICON_CANDIDATE if os.path.isfile(_ICON_CANDIDATE) else None

a = Analysis(
    [os.path.join(_REPO_ROOT, "bud_genius_ui.py")],
    pathex=[_REPO_ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=_unique_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# Strip non-Windows x64 binaries (Linux/macOS FLAC, Android JAR, x86/ARM64 WebView2 loaders)
# and unused 37 MiB offline PocketSphinx acoustic model data while keeping flac-win32.exe & win-x64 WebView2.
_PRUNE_SUBSTRINGS = (
    "speech_recognition\\pocketsphinx-data",
    "speech_recognition/pocketsphinx-data",
    "speech_recognition\\flac-linux",
    "speech_recognition/flac-linux",
    "speech_recognition\\flac-mac",
    "speech_recognition/flac-mac",
    "pywebview-android.jar",
    "webbrowserinterop.x86.dll",
    "runtimes\\win-x86\\",
    "runtimes/win-x86/",
    "runtimes\\win-arm64\\",
    "runtimes/win-arm64/",
)


def _keep_toc_entry(entry: tuple) -> bool:
    dest_norm = str(entry[0] or "").lower()
    src_norm = str(entry[1] or "").lower() if len(entry) > 1 else ""
    return not any(tok in dest_norm or tok in src_norm for tok in _PRUNE_SUBSTRINGS)


a.datas = [e for e in a.datas if _keep_toc_entry(e)]
a.binaries = [e for e in a.binaries if _keep_toc_entry(e)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Bud_Genius",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=_ICON_PATH,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Bud_Genius",
)
