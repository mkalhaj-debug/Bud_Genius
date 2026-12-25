"""
Bud_Genius - Autonomous Communications Daemon Node
Thin compatibility entrypoint delegating to comms_daemon.AutonomousCommsDaemon
so .env credential loading, partial-batch recovery, and Hard-Rail attachment checks
remain unified in a single source of truth.
"""

import os
import sys
import threading

_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from comms_daemon import (
    AutonomousCommsDaemon,
    CommsConfig,
    log_event,
    process_outbound_queue,
    process_inbound_telemetry,
)


def daemon_loop(stop_event: threading.Event = None):
    daemon = AutonomousCommsDaemon(config=CommsConfig)
    stop_sig = os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
        "BudGenius",
        "comms_daemon_stop.signal",
    )
    ev = stop_event or threading.Event()

    def _watch_stop_signal():
        import time
        while not ev.is_set():
            if os.path.exists(stop_sig):
                ev.set()
                break
            time.sleep(1.0)

    watcher = threading.Thread(target=_watch_stop_signal, daemon=True)
    watcher.start()
    daemon.daemon_loop(stop_event=ev)


if __name__ == "__main__":
    daemon_loop()
