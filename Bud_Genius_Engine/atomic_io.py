"""
Bud_Genius Atomic I/O & UI Worker Pool Module (DEF-05 Remediation)
Eliminates Windows 11 cross-process/cross-thread [WinError 32] file-lock contention
across UI threads, background agents, and bud_genius_daemon.py via os.replace + os.fsync
with exponential backoff.
"""

import json
import logging
import os
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Optional

UI_WORKER_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="BudGeniusWorker")
_ATOMIC_IO_LOCK = threading.RLock()


_ATOMIC_LOGGER = logging.getLogger("bud_genius.atomic_io")
DEFAULT_TOOL_OUTPUT_ROOT = r"./workspace_data/Desktop_Outputs"


def _resolve_portable_default_output_root() -> str:
    drive, _ = os.path.splitdrive(DEFAULT_TOOL_OUTPUT_ROOT)
    if drive and os.path.isdir(drive + os.sep):
        return DEFAULT_TOOL_OUTPUT_ROOT
    return os.path.join(os.path.expanduser("~"), "BudGenius_Outputs")


def resolve_workspace_root() -> str:
    """Deterministically resolves the BudGenius workspace root regardless of current working directory."""
    env_ws = (os.environ.get("BUD_WORKSPACE_ROOT") or "").strip().strip("\"' ")
    if env_ws and os.path.isdir(env_ws):
        return os.path.abspath(env_ws)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return os.path.abspath(sys._MEIPASS)
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(here).lower() == "bud_genius_engine":
        return os.path.dirname(here)
    return here


def resolve_tool_output_root() -> str:
    """Deterministically resolves the canonical default tool output root directory (`B-09`).

    Priority:
    1. `BUD_TOOL_OUTPUT_DIR` environment variable (if set)
    2. `settings.json` -> `tool_output_root` (if set)
    3. `DEFAULT_TOOL_OUTPUT_ROOT` (when drive exists) or neutral `~/BudGenius_Outputs`
    """
    cand = (os.environ.get("BUD_TOOL_OUTPUT_DIR") or "").strip().strip("\"' ")
    if not cand:
        try:
            appdata_override = (os.environ.get("BUD_APPDATA_DIR") or "").strip().strip("\"' ")
            if appdata_override:
                cfg_path = os.path.join(appdata_override, "settings.json")
            else:
                appdata = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
                cfg_path = os.path.join(appdata, "BudGenius", "settings.json")
            if os.path.isfile(cfg_path):
                with open(cfg_path, "r", encoding="utf-8") as cf:
                    cfg = json.load(cf)
                if isinstance(cfg, dict):
                    cand = str(cfg.get("tool_output_root") or "").strip().strip("\"' ")
        except Exception as cfg_err:
            _ATOMIC_LOGGER.debug("resolve_tool_output_root settings probe fallback: %s", cfg_err)
            cand = ""
    target = os.path.normpath(cand or _resolve_portable_default_output_root())
    try:
        os.makedirs(target, exist_ok=True)
        return target
    except OSError as mk_err:
        _ATOMIC_LOGGER.debug("Primary output root '%s' unavailable (%s); falling back to workspace/home.", target, mk_err)
        neutral_home = os.path.join(os.path.expanduser("~"), "BudGenius_Outputs")
        try:
            os.makedirs(neutral_home, exist_ok=True)
            return neutral_home
        except OSError:
            fallback = os.path.join(resolve_workspace_root(), "Desktop_Outputs")
            os.makedirs(fallback, exist_ok=True)
            return fallback


def resolve_tool_output_dir(*subfolders: str) -> str:
    """Resolves and ensures a subdirectory inside the default tool output root."""
    root = resolve_tool_output_root()
    parts = [s.strip("\\/ ") for s in subfolders if s and str(s).strip("\\/ ")]
    out_dir = os.path.join(root, *parts) if parts else root
    os.makedirs(out_dir, exist_ok=True)
    return out_dir


def atomic_write_json(target_path: str, data: Any, retries: int = 5, indent: int = 2) -> bool:
    """DEF-05: Writes JSON atomically via temp file + fsync + os.replace with exponential backoff."""
    abs_target = os.path.abspath(target_path)
    directory = os.path.dirname(abs_target)
    os.makedirs(directory, exist_ok=True)
    with _ATOMIC_IO_LOCK:
        fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=indent, ensure_ascii=False)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            for attempt in range(max(1, retries)):
                try:
                    os.replace(tmp_path, abs_target)
                    return True
                except PermissionError:
                    if attempt == retries - 1:
                        raise
                    time.sleep(0.05 * (2 ** attempt))
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
    return False


def atomic_read_json(target_path: str, default: Any = None, retries: int = 4) -> Any:
    """DEF-05: Reads JSON safely with retry backoff against concurrent atomic replacements."""
    abs_target = os.path.abspath(target_path)
    if not os.path.exists(abs_target):
        return default
    for attempt in range(max(1, retries)):
        try:
            with open(abs_target, "r", encoding="utf-8") as f:
                return json.load(f)
        except (PermissionError, json.JSONDecodeError, OSError):
            if attempt == retries - 1:
                return default
            time.sleep(0.03 * (2 ** attempt))
    return default


def dispatch_ui_background_task(
    fn: Callable[..., Any],
    *args: Any,
    tk_widget: Optional[Any] = None,
    on_complete: Optional[Callable[[Any], None]] = None,
    on_error: Optional[Callable[[Exception], None]] = None,
    **kwargs: Any
):
    """DEF-05: Submits blocking I/O or subprocess work to UI_WORKER_POOL and marshals callbacks via self.after(0, ...)."""
    def _runner():
        try:
            res = fn(*args, **kwargs)
            if on_complete is not None:
                if tk_widget is not None and hasattr(tk_widget, "after"):
                    tk_widget.after(0, lambda r=res: on_complete(r))
                else:
                    on_complete(res)
            return res
        except Exception as exc:
            if on_error is not None:
                if tk_widget is not None and hasattr(tk_widget, "after"):
                    tk_widget.after(0, lambda e=exc: on_error(e))
                else:
                    on_error(exc)
            return None

    return UI_WORKER_POOL.submit(_runner)


def shutdown_ui_worker_pool():
    """Non-blocking shutdown of UI_WORKER_POOL so closed GUI processes exit cleanly."""
    try:
        UI_WORKER_POOL.shutdown(wait=False, cancel_futures=True)
    except TypeError:
        try:
            UI_WORKER_POOL.shutdown(wait=False)
        except Exception as err_legacy:
            _ATOMIC_LOGGER.debug("UI_WORKER_POOL legacy shutdown warning: %s", err_legacy)
    except Exception as err_shut:
        _ATOMIC_LOGGER.debug("UI_WORKER_POOL shutdown warning: %s", err_shut)