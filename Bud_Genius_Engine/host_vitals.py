"""
Bud_Genius 2.0 — Lightweight Host Vitals & Connectivity Probes
Decouples `bud_genius_daemon.py`, `bud_genius_ui.py`, and background schedulers from
importing the full engine or tool plugins just to check OS idle time or internet liveness.
"""

from __future__ import annotations

import ctypes
import os
import platform
import socket


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


def _get_budgenius_appdata_dir() -> str:
    override = os.environ.get("BUD_APPDATA_DIR", "").strip().strip("\"' ")
    if override:
        d = os.path.abspath(override)
    else:
        local_app = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app:
            d = os.path.join(local_app, "BudGenius")
        elif os.name == "nt":
            d = os.path.join(os.path.expanduser("~"), "AppData", "Local", "BudGenius")
        else:
            d = os.path.join(os.path.expanduser("~"), ".budgenius")
    os.makedirs(d, exist_ok=True)
    return d


def get_local_machine_idle_seconds() -> float:
    """Measures user keyboard/mouse inactivity on Windows via Win32 GetLastInputInfo."""
    if platform.system() != "Windows":
        return 0.0
    try:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            tick_now = ctypes.windll.kernel32.GetTickCount()
            elapsed_ms = (tick_now - lii.dwTime) & 0xFFFFFFFF
            return round(max(0.0, elapsed_ms / 1000.0), 2)
    except Exception:
        pass
    return 0.0


def check_live_internet_connectivity(timeout: float = 2.0) -> bool:
    """Fast non-blocking TCP socket reachability check to Google DNS / HTTPS."""
    for host, port in [("8.8.8.8", 53), ("1.1.1.1", 53), ("generativelanguage.googleapis.com", 443)]:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except Exception:
            continue
    return False
