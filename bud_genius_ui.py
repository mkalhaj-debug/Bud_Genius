"""
Bud_Genius 2.0 — Lightweight `pywebview` (Windows Edge WebView2) Desktop Shell (`bud_genius_ui.py`).

Architecture & Security Properties:
  - Launches a native OS WebView2 window backed by self-contained local HTML5/CSS3/ES6 assets (`ui_web/`).
  - Mounts `BudGeniusWebBridge` (`js_api=bridge`) with strict `SEC-02` path guards, `SEC-05` egress scrubbing,
    and asynchronous `UI_WORKER_POOL` dispatch so UI rendering remains non-blocking at 60 Hz.
  - Triggers non-blocking mobile Google Drive continuity catch-up (`reconcile_pending_mobile_drive_updates`)
    on startup and shuts down worker threads and cached SQLite WAL connections cleanly on exit.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from typing import Any, Dict, Optional, Sequence, Tuple

_ROOT_DIR = (
    os.path.abspath(sys._MEIPASS)
    if (getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))
    else os.path.dirname(os.path.abspath(__file__))
)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

import webview

from Bud_Genius_Engine import (
    DEPTH_0_DEFAULT_MODEL,
    GEMINI_PRO_SKILLS_REGISTRY,
    MCP_BRIDGE,
    UI_SELECTABLE_MODELS,
    UI_WORKER_POOL,
    get_budgenius_logger,
    reconcile_pending_mobile_drive_updates,
    resolve_workspace_root,
    shutdown_ui_worker_pool,
    verify_kernel_integrity,
)
from Bud_Genius_Engine.sqlite_state_store import close_thread_connections
from ui_web.bridge_api import (
    BudGeniusWebBridge,
    compute_responsive_layout_metrics,
    format_mobile_drive_sync_pills,
)

_UI_LOGGER = get_budgenius_logger("desktop_webview_ui")

DEFAULT_WINDOW_TITLE = "Bud_Genius 2.0"
DEFAULT_WINDOW_WIDTH = 1280
DEFAULT_WINDOW_HEIGHT = 820
MIN_WINDOW_SIZE: Tuple[int, int] = (760, 540)
WINDOW_BACKGROUND_COLOR = "#131314"
UI_DROPDOWN_MODELS: Tuple[str, ...] = UI_SELECTABLE_MODELS

_SHUTDOWN_LOCK = threading.Lock()
_SHUTDOWN_DONE = False


def resolve_ui_index_path(workspace_root: Optional[str] = None) -> str:
    """Resolves and verifies the self-contained local HTML5 shell entrypoint (`ui_web/index.html`)."""
    base_root = os.path.abspath(workspace_root) if workspace_root else resolve_workspace_root()
    index_path = os.path.abspath(os.path.join(base_root, "ui_web", "index.html"))
    if not os.path.isfile(index_path):
        raise FileNotFoundError(f"Missing Bud_Genius HTML5 shell asset: {index_path}")
    return index_path


def _startup_mobile_reconcile() -> Dict[str, Any]:
    """Runs idempotent offline mobile Google Drive catch-up on `UI_WORKER_POOL` at shell launch."""
    try:
        res = reconcile_pending_mobile_drive_updates()
        _UI_LOGGER.info(
            "Startup mobile Drive continuity check complete (reconciled=%s, conflicts=%s).",
            (res or {}).get("reconciled_count", 0),
            (res or {}).get("conflict_preserved_count", 0),
        )
        return res if isinstance(res, dict) else {}
    except Exception as exc:
        _UI_LOGGER.warning("Startup mobile Drive continuity check encountered an error: %s", exc)
        return {"status": "ERROR", "error": str(exc)}


def _shutdown_desktop_resources() -> None:
    """Idempotently closes background UI worker threads and cached SQLite WAL handles on window close."""
    global _SHUTDOWN_DONE
    with _SHUTDOWN_LOCK:
        if _SHUTDOWN_DONE:
            return
        _SHUTDOWN_DONE = True
    try:
        shutdown_ui_worker_pool()
    except Exception as exc:
        _UI_LOGGER.debug("UI_WORKER_POOL shutdown note: %s", exc)
    try:
        close_thread_connections(all_threads=True)
    except Exception as exc:
        _UI_LOGGER.debug("SQLite connection cleanup note: %s", exc)


def create_desktop_window(
    *,
    bridge: Optional[BudGeniusWebBridge] = None,
    width: int = DEFAULT_WINDOW_WIDTH,
    height: int = DEFAULT_WINDOW_HEIGHT,
) -> Tuple[Any, BudGeniusWebBridge]:
    """Creates and wires the `pywebview` Edge WebView2 desktop window and Hard-Rail JS API bridge."""
    global _SHUTDOWN_DONE
    with _SHUTDOWN_LOCK:
        _SHUTDOWN_DONE = False

    active_bridge = bridge if bridge is not None else BudGeniusWebBridge()
    index_path = resolve_ui_index_path()
    UI_WORKER_POOL.submit(_startup_mobile_reconcile)

    window = webview.create_window(
        DEFAULT_WINDOW_TITLE,
        url=index_path,
        js_api=active_bridge,
        width=int(width),
        height=int(height),
        min_size=MIN_WINDOW_SIZE,
        background_color=WINDOW_BACKGROUND_COLOR,
    )
    active_bridge._attach_window(window)
    window.events.closed += _shutdown_desktop_resources
    return window, active_bridge


def launch_desktop_ui(*, debug: bool = False) -> None:
    """Launches the `pywebview` Edge WebView2 desktop shell and blocks until the window closes."""
    create_desktop_window()
    try:
        webview.start(debug=bool(debug))
    finally:
        _shutdown_desktop_resources()


def run_headless_smoke_check(output_path: str = "") -> Dict[str, Any]:
    """Non-interactive smoke test verifying frozen/source workspace resolution, UI assets, and DEF-02 kernel seals."""
    try:
        ws_root = resolve_workspace_root()
        index_path = resolve_ui_index_path()
        kernel = verify_kernel_integrity(ws_root)
        lazy_plugin_ok = callable(MCP_BRIDGE.resolve_lazy_callable("read_local_file"))
        payload: Dict[str, Any] = {
            "frozen": bool(getattr(sys, "frozen", False)),
            "workspace_root": ws_root,
            "ui_index_path": index_path,
            "ui_index_exists": os.path.isfile(index_path),
            "bridge_class_ready": callable(BudGeniusWebBridge),
            "lazy_plugin_import_ok": lazy_plugin_ok,
            "tools_count": len(MCP_BRIDGE.list_mcp_tools()),
            "skills_count": len(GEMINI_PRO_SKILLS_REGISTRY),
            "kernel_integrity": kernel,
            "verified": bool(kernel.get("verified")) and os.path.isfile(index_path) and lazy_plugin_ok,
        }
        if output_path:
            os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as fp:
                json.dump(payload, fp, indent=2)
        if sys.stdout is not None:
            sys.stdout.write(json.dumps(payload, indent=2) + "\n")
        return payload
    finally:
        _shutdown_desktop_resources()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entrypoint invoked by `Bud_Genius.exe`, `python bud_genius_ui.py`, and `python main.py --ui`."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--smoke-test", action="store_true", default=False)
    parser.add_argument("--smoke-test-out", default="")
    parser.add_argument("--debug", action="store_true", default=False)
    args, _ = parser.parse_known_args(list(argv) if argv is not None else sys.argv[1:])
    if args.smoke_test:
        res = run_headless_smoke_check(args.smoke_test_out)
        return 0 if res.get("verified") else 1
    launch_desktop_ui(debug=bool(args.debug))
    return 0


__all__ = [
    "BudGeniusWebBridge",
    "DEFAULT_WINDOW_HEIGHT",
    "DEFAULT_WINDOW_TITLE",
    "DEFAULT_WINDOW_WIDTH",
    "DEPTH_0_DEFAULT_MODEL",
    "MIN_WINDOW_SIZE",
    "UI_DROPDOWN_MODELS",
    "WINDOW_BACKGROUND_COLOR",
    "compute_responsive_layout_metrics",
    "create_desktop_window",
    "format_mobile_drive_sync_pills",
    "launch_desktop_ui",
    "main",
    "resolve_ui_index_path",
    "run_headless_smoke_check",
]


if __name__ == "__main__":
    raise SystemExit(main())
