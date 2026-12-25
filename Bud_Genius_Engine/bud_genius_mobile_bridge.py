"""
Bud_Genius 2.0 - Android Pocket Node & Mobile Bridge Gateway (Unified Engine Submodule Facade)
Maintains 100% `__all__` and singleton/callable object parity with root `bud_genius_mobile_bridge.py`
across both LAN HTTPS/TLS Pocket Node mode and Standalone Google Drive + Gemini API mode (`F-02`).
"""

from __future__ import annotations

import os
import sys
from typing import Any

_PARENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PARENT not in sys.path:
    sys.path.insert(0, _PARENT)

import bud_genius_mobile_bridge as _ROOT_MOBILE_BRIDGE
from bud_genius_mobile_bridge import (
    StandaloneDriveMobileClient,
    _get_lan_ip,
    build_mobile_agent_card,
    ensure_self_signed_mobile_tls_cert,
    get_mobile_bridge_status,
    read_standalone_mobile_drive_state,
    reconcile_pending_mobile_drive_updates,
    resolve_mobile_drive_sync_dirs,
    stage_standalone_mobile_drive_update,
    start_mobile_bridge,
    stop_mobile_bridge,
)

__all__ = list(_ROOT_MOBILE_BRIDGE.__all__)


def __getattr__(name: str) -> Any:
    return getattr(_ROOT_MOBILE_BRIDGE, name)
