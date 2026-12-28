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

import os
import sys
import threading
from typing import Any, Dict, Optional, Tuple

_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

import webview

from Bud_Genius_Engine import (
    DEPTH_0_DEFAULT_MODEL,
    UI_SELECTABLE_MODELS,
    UI_WORKER_POOL,
    get_budgenius_logger,
    reconcile_pending_mobile_drive_updates,
    shutdown_ui_worker_pool,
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


def resolve_ui_index_path(workspace_root: str = _ROOT_DIR) -> str:
    """Resolves and verifies the self-contained local HTML5 shell entrypoint (`ui_web/index.html`)."""
    index_path = os.path.abspath(os.path.join(workspace_root, "ui_web", "index.html"))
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


def main() -> None:
    """Entrypoint invoked by `python bud_genius_ui.py` and `python main.py --ui`."""
    launch_desktop_ui(debug=False)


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
]


if __name__ == "__main__":
    main()
