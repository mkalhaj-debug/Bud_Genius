"""
Bud_Genius Persistent Background Daemon (MK-PC) — Phase 4 GEAR Loopback Control Plane
Governed by the Engineering Resilient Intelligence Hard-Rail Doctrine (Mohammed Al-Haj Khalil / mkalhaj).
Runs persistently in the background of the local machine until explicitly terminated by the user
or halted by a Pillar III / Rule 6 Hardware/OS Kill Switch.

Control Plane (Strictly Loopback 127.0.0.1, Bearer Token Authenticated):
  - GET  /.well-known/agent-card.json  (Spec-compliant A2A System-Ops Daemon AgentCard; zero local path disclosure)
  - GET  /health                       (Bearer-authenticated live PID, cycle, kernel integrity, learning state)
  - POST /a2a                          (Bearer-authenticated JSON-RPC 2.0: status, snapshot_now,
                                        dormant_learning, kernel_integrity, graceful_shutdown)

Out-of-Band Hard-Rail Kill Switch (Unchanged & Non-Bypassable):
  - `daemon_stop.signal`, OS `SIGTERM`/`SIGINT`, and `verify_kernel_integrity()` Tier-3 Safe Halt
    all operate independently of the HTTP/A2A control plane.
"""

from __future__ import annotations

import hmac
import importlib
import json
import os
import secrets
import signal
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional

_DAEMON_DIR = os.path.dirname(os.path.abspath(__file__))
if _DAEMON_DIR not in sys.path:
    sys.path.insert(0, _DAEMON_DIR)

# Fail-closed security, protocol, and atomic-I/O kernel imports (zero fail-open stubs)
from Bud_Genius_Engine.a2a_protocol import A2ATaskRouter, build_agent_card
from Bud_Genius_Engine.atomic_io import atomic_read_json, atomic_write_json
from Bud_Genius_Engine.hard_rail_kernel import PROTECTED_KERNEL_FILES, verify_kernel_integrity
from Bud_Genius_Engine.runtime_security_shields import (
    CrossPlatformFileLock,
    GatewayAuthRateLimiter,
    enforce_owner_only_file_permissions,
    get_budgenius_logger,
    read_bounded_http_body,
    resolve_budgenius_appdata_root,
    validate_host_header,
)

_DAEMON_LOGGER = get_budgenius_logger("daemon")

try:
    from Bud_Genius_Engine.host_vitals import (
        check_live_internet_connectivity,
        get_local_machine_idle_seconds,
    )
except ImportError as _vitals_err:
    _DAEMON_LOGGER.warning("Optional host_vitals unavailable: %s", _vitals_err)
    get_local_machine_idle_seconds = lambda: 0.0  # type: ignore[assignment]
    check_live_internet_connectivity = lambda timeout=2.0: False  # type: ignore[assignment]

try:
    from Bud_Genius_Engine.sqlite_state_store import (
        DRIVE_SNAPSHOT_SCHEDULER,
        SQLITE_STATE_STORE,
        resolve_local_sqlite_db_path,
    )
except ImportError as _sqlite_err:
    _DAEMON_LOGGER.warning("Optional sqlite_state_store unavailable: %s", _sqlite_err)
    SQLITE_STATE_STORE = None  # type: ignore[assignment]
    DRIVE_SNAPSHOT_SCHEDULER = None  # type: ignore[assignment]
    resolve_local_sqlite_db_path = lambda: os.path.join(  # type: ignore[assignment]
        resolve_budgenius_appdata_root(), "data", "bud_genius_state.db"
    )


def _get_dormant_peer_mind_lazy() -> Any:
    """Lazy-loads DORMANT_PEER_MIND only on scheduled learning ticks or explicit A2A learning RPCs."""
    try:
        return getattr(importlib.import_module("tools.lifeos_cognition"), "DORMANT_PEER_MIND", None)
    except Exception:
        _DAEMON_LOGGER.exception("Failed to lazy-load DORMANT_PEER_MIND")
        return None


BUD_DIR = resolve_budgenius_appdata_root()
HEARTBEAT_FILE = os.path.join(BUD_DIR, "daemon_heartbeat.json")
STOP_SIGNAL_FILE = os.path.join(BUD_DIR, "daemon_stop.signal")
DAEMON_LOCK_FILE = os.path.join(BUD_DIR, "daemon.pid")
DAEMON_OS_LOCK_FILE = os.path.join(BUD_DIR, "daemon.lock")
CONTROL_TOKEN_FILE = os.path.join(BUD_DIR, "daemon_control.token")
CLOUD_CONTINUITY_DIR = os.path.join(BUD_DIR, "GoogleCloud_Continuity")
CLOUD_STATE_FILE = os.path.join(CLOUD_CONTINUITY_DIR, "cloud_continuity_state.json")
DEFAULT_CONTROL_PORT = int(os.environ.get("BUD_DAEMON_CONTROL_PORT", "9338"))

_STOP_EVENT = threading.Event()
_running = True
_STATE_LOCK = threading.RLock()
_TOKEN_LOCK = threading.RLock()
_CONTROL_TOKEN: str = ""
_DAEMON_RATE_LIMITER = GatewayAuthRateLimiter(max_failures=10, window_seconds=60.0)
_MAX_CONTROL_BODY_BYTES = 1_000_000

_DAEMON_LIVE_STATE: Dict[str, Any] = {
    "status": "INITIALIZING",
    "pid": os.getpid(),
    "started_at": "",
    "last_heartbeat": "",
    "heartbeat_cycle": 0,
    "kernel_integrity_verified": True,
    "hard_rail_tier": "Tier 1: Autonomous Execution Mode",
    "dormant_learning_paused": False,
    "control_port": DEFAULT_CONTROL_PORT,
    "last_snapshot": None,
}


def ensure_control_token() -> str:
    """Lazily loads or creates the persistent loopback control token with owner-only permissions.
    Raises RuntimeError if persisting a newly minted token fails (never generates an unreachable secret)."""
    global _CONTROL_TOKEN
    with _TOKEN_LOCK:
        env_tok = os.environ.get("BUD_DAEMON_CONTROL_TOKEN", "").strip()
        if env_tok:
            _CONTROL_TOKEN = env_tok
            return _CONTROL_TOKEN

        if _CONTROL_TOKEN:
            return _CONTROL_TOKEN

        if os.path.isfile(CONTROL_TOKEN_FILE):
            try:
                with open(CONTROL_TOKEN_FILE, "r", encoding="utf-8") as tf:
                    existing = tf.read().strip()
                if existing:
                    try:
                        enforce_owner_only_file_permissions(CONTROL_TOKEN_FILE)
                    except OSError as perm_err:
                        _DAEMON_LOGGER.warning("Could not tighten permissions on %s: %s", CONTROL_TOKEN_FILE, perm_err)
                    _CONTROL_TOKEN = existing
                    return _CONTROL_TOKEN
            except OSError as read_err:
                _DAEMON_LOGGER.error("Failed reading existing %s: %s", CONTROL_TOKEN_FILE, read_err)
                raise RuntimeError(f"Cannot read daemon control token at {CONTROL_TOKEN_FILE}: {read_err}") from read_err

        try:
            os.makedirs(BUD_DIR, exist_ok=True)
            tok = secrets.token_hex(24)
            fd, tmp_tok_path = tempfile.mkstemp(dir=BUD_DIR, prefix=".daemon_token_", suffix=".tmp")
            try:
                if os.name != "nt":
                    os.chmod(tmp_tok_path, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as tf:
                    tf.write(tok)
                    tf.flush()
                    os.fsync(tf.fileno())
                os.replace(tmp_tok_path, CONTROL_TOKEN_FILE)
            finally:
                if os.path.exists(tmp_tok_path):
                    try:
                        os.remove(tmp_tok_path)
                    except OSError:
                        pass
            enforce_owner_only_file_permissions(CONTROL_TOKEN_FILE)
            _CONTROL_TOKEN = tok
            return _CONTROL_TOKEN
        except OSError as write_err:
            _DAEMON_LOGGER.error("Failed persisting daemon control token to %s: %s", CONTROL_TOKEN_FILE, write_err)
            raise RuntimeError(f"Failed to persist daemon control token at {CONTROL_TOKEN_FILE}: {write_err}") from write_err


def _request_daemon_stop() -> None:
    global _running
    _running = False
    _STOP_EVENT.set()


def _handle_stop(signum: Any, frame: Any) -> None:
    _request_daemon_stop()


signal.signal(signal.SIGTERM, _handle_stop)
signal.signal(signal.SIGINT, _handle_stop)


def _get_live_health_snapshot(port: int = DEFAULT_CONTROL_PORT) -> Dict[str, Any]:
    with _STATE_LOCK:
        snap = dict(_DAEMON_LIVE_STATE)
    snap["pid"] = os.getpid()
    snap["control_port"] = port
    snap["control_endpoint"] = f"http://127.0.0.1:{port}"
    snap["protected_kernel_files"] = sorted(list(PROTECTED_KERNEL_FILES))
    snap["sqlite_db_path"] = resolve_local_sqlite_db_path()
    snap["timestamp"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return snap


def _build_daemon_agent_card(port: int = DEFAULT_CONTROL_PORT) -> Dict[str, Any]:
    skills = [
        {
            "id": "status",
            "name": "Live Daemon & Kernel Telemetry",
            "description": "Reports PID, heartbeat cycle, Hard-Rail tier, dormant learning pause state, and SQLite snapshot status.",
        },
        {
            "id": "snapshot_now",
            "name": "Trigger Verified Hot Drive Snapshot",
            "description": "Exports an atomic VACUUM INTO snapshot of local SQLite state to the cloud backup partition.",
        },
        {
            "id": "dormant_learning",
            "name": "Control Dormant Peer-Mind Learning",
            "description": "Pause, resume, inspect, or run one cycle of background autonomous learning.",
        },
        {
            "id": "kernel_integrity",
            "name": "Live Kernel SHA-256 Integrity Verification",
            "description": "Executes verify_kernel_integrity() on protected Hard-Rail kernel modules.",
        },
        {
            "id": "graceful_shutdown",
            "name": "Graceful Transaction-Safe Daemon Shutdown",
            "description": "Halts the daemon cleanly after exporting a final verified SQLite Drive snapshot.",
        },
    ]
    return build_agent_card(
        name="Bud_Genius_Persistent_Daemon_Control_Plane",
        description="Loopback-only A2A System-Ops Control Plane for Bud_Genius background daemon (Hard-Rail Rule 6 compliant).",
        url=f"http://127.0.0.1:{port}",
        skills=skills,
    )


def _run_dormant_learning_rpc(cmd: str, params: Dict[str, Any]) -> Dict[str, Any]:
    meta = params.get("metadata") if isinstance(params.get("metadata"), dict) else {}
    explicit_action = str(params.get("action") or meta.get("action") or "").strip().lower()

    if explicit_action == "pause" or (not explicit_action and ("pause" in cmd or "stop learning" in cmd or "stop dormant" in cmd)):
        with _STATE_LOCK:
            _DAEMON_LIVE_STATE["dormant_learning_paused"] = True
        return {
            "text": "Dormant Peer-Mind background learning paused.",
            "data": {"dormant_learning_paused": True},
            "artifact_name": "dormant_learning_state",
        }

    if explicit_action == "resume" or (not explicit_action and ("resume" in cmd or "start learning" in cmd)):
        with _STATE_LOCK:
            _DAEMON_LIVE_STATE["dormant_learning_paused"] = False
        return {
            "text": "Dormant Peer-Mind background learning resumed.",
            "data": {"dormant_learning_paused": False},
            "artifact_name": "dormant_learning_state",
        }

    if explicit_action == "run" or (not explicit_action and "run" in cmd.split()):
        dpm = _get_dormant_peer_mind_lazy()
        if dpm is None:
            return {
                "state": "failed",
                "text": "Dormant Peer-Mind subsystem is unavailable.",
                "data": {"triggered": False, "error": "dormant_peer_mind_unavailable"},
                "artifact_name": "dormant_learning_run",
            }
        learn_res = dpm.evaluate_and_learn_if_dormant(force=True)
        return {
            "text": f"Dormant learning run triggered={learn_res.get('triggered', False)}",
            "data": learn_res,
            "artifact_name": "dormant_learning_run",
        }

    with _STATE_LOCK:
        paused = bool(_DAEMON_LIVE_STATE.get("dormant_learning_paused", False))
    return {
        "text": f"Dormant learning paused={paused}",
        "data": {"dormant_learning_paused": paused},
        "artifact_name": "dormant_learning_state",
    }


def _execute_daemon_control_task(text: str, skill_id: Optional[str], params: Dict[str, Any]) -> Dict[str, Any]:
    raw_skill = (skill_id or "").strip().lower()
    eff_skill = "" if raw_skill in ("", "default") else raw_skill
    cmd = (text or "").strip().lower()
    safe_params = params if isinstance(params, dict) else {}

    # 1. Strict dispatch when `skill_id` is explicitly provided (prevents substring hijacking like "stop learning")
    if eff_skill:
        if eff_skill == "graceful_shutdown":
            _request_daemon_stop()
            with _STATE_LOCK:
                _DAEMON_LIVE_STATE["status"] = "SHUTTING_DOWN_GRACEFULLY"
            return {
                "text": "Graceful shutdown acknowledged. Flushing final SQLite snapshot before exit.",
                "data": {"acknowledged": True, "pid": os.getpid(), "status": "SHUTTING_DOWN_GRACEFULLY"},
                "artifact_name": "graceful_shutdown",
            }
        if eff_skill == "kernel_integrity":
            res = verify_kernel_integrity()
            return {
                "text": f"Kernel integrity verified={res.get('verified', False)}",
                "data": res,
                "artifact_name": "kernel_integrity",
            }
        if eff_skill == "snapshot_now":
            if SQLITE_STATE_STORE is None:
                return {"state": "failed", "text": "SQLite state store unavailable."}
            snap_res = SQLITE_STATE_STORE.export_hot_snapshot_to_gdrive(trigger_reason="daemon_control_plane_rpc")
            with _STATE_LOCK:
                _DAEMON_LIVE_STATE["last_snapshot"] = snap_res
            return {
                "text": f"Hot snapshot result: {snap_res.get('status')} (exported={snap_res.get('exported')})",
                "data": snap_res,
                "artifact_name": "snapshot_receipt",
            }
        if eff_skill == "dormant_learning":
            return _run_dormant_learning_rpc(cmd, safe_params)
        if eff_skill == "status":
            snap = _get_live_health_snapshot()
            return {
                "text": f"Daemon {snap['status']} (PID {snap['pid']}, cycle {snap['heartbeat_cycle']}, kernel_ok={snap['kernel_integrity_verified']})",
                "data": snap,
                "artifact_name": "daemon_status",
            }
        return {
            "state": "failed",
            "text": f"Unsupported daemon control skill: '{eff_skill}'.",
            "artifact_name": "daemon_error",
        }

    # 2. Fallback routing only when no explicit `skillId` was supplied
    if cmd in ("graceful_shutdown", "shutdown", "stop daemon", "stop_daemon"):
        return _execute_daemon_control_task(text, "graceful_shutdown", safe_params)
    if cmd in ("kernel_integrity", "verify_kernel_integrity"):
        return _execute_daemon_control_task(text, "kernel_integrity", safe_params)
    if cmd in ("snapshot_now", "snapshot"):
        return _execute_daemon_control_task(text, "snapshot_now", safe_params)
    if "dormant" in cmd or "learning" in cmd:
        return _run_dormant_learning_rpc(cmd, safe_params)
    return _execute_daemon_control_task(text, "status", safe_params)


class _DaemonHTTPServer(ThreadingHTTPServer):
    daemon_threads = True


def _create_control_router(port: int) -> A2ATaskRouter:
    return A2ATaskRouter(
        card_builder=lambda: _build_daemon_agent_card(port),
        task_executor=_execute_daemon_control_task,
    )


def build_daemon_control_server(port: int = DEFAULT_CONTROL_PORT) -> ThreadingHTTPServer:
    """Constructs the strictly loopback (127.0.0.1) authenticated Daemon Control Plane server."""
    active_token = ensure_control_token()
    router_box: Dict[str, Any] = {"router": None}

    class _DaemonControlHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _is_authorized(self) -> bool:
            auth_hdr = (self.headers.get("Authorization") or "").strip()
            if auth_hdr.startswith("Bearer "):
                candidate = auth_hdr[7:].strip()
                expected = _CONTROL_TOKEN or active_token
                return bool(candidate) and bool(expected) and hmac.compare_digest(candidate, expected)
            return False

        def _send_json(self, code: int, payload: Any) -> None:
            body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if not validate_host_header(self.headers.get("Host")):
                self._send_json(403, {"error": "SEC-04 Forbidden Host header (DNS-rebinding protection)"})
                return
            client_ip = self.client_address[0] if self.client_address else "unknown"
            path = self.path.split("?", 1)[0].rstrip("/") or "/"
            bound_port = self.server.server_address[1]

            if path in ("/.well-known/agent-card.json", "/.well-known/agent.json"):
                self._send_json(200, _build_daemon_agent_card(bound_port))
                return

            if path in ("/", "/health"):
                if _DAEMON_RATE_LIMITER.is_rate_limited(client_ip):
                    self._send_json(429, {"error": "SEC-04 Too many failed authentication attempts"})
                    return
                if not self._is_authorized():
                    _DAEMON_RATE_LIMITER.record_failure(client_ip)
                    self._send_json(401, {"error": "Unauthorized: Bearer token required"})
                    return
                self._send_json(200, _get_live_health_snapshot(bound_port))
                return

            self._send_json(404, {"error": f"Unknown endpoint: {path}"})

        def do_POST(self) -> None:
            if not validate_host_header(self.headers.get("Host")):
                self._send_json(403, {"error": "SEC-04 Forbidden Host header (DNS-rebinding protection)"})
                return
            client_ip = self.client_address[0] if self.client_address else "unknown"
            if _DAEMON_RATE_LIMITER.is_rate_limited(client_ip):
                self._send_json(429, {"error": "SEC-04 Too many failed authentication attempts"})
                return
            if not self._is_authorized():
                _DAEMON_RATE_LIMITER.record_failure(client_ip)
                self._send_json(401, {"error": "Unauthorized: Bearer token required"})
                return

            path = self.path.split("?", 1)[0].rstrip("/")
            if path not in ("/a2a", "/v1/a2a"):
                self._send_json(404, {"error": f"Unknown POST endpoint: {path}"})
                return

            raw_body, body_err = read_bounded_http_body(
                self.headers,
                self.rfile,
                max_bytes=_MAX_CONTROL_BODY_BYTES,
            )
            if body_err is not None:
                self._send_json(body_err[0], {"error": body_err[1]})
                return

            try:
                req = json.loads((raw_body or b"{}").decode("utf-8", "ignore"))
            except json.JSONDecodeError:
                self._send_json(400, {"error": "Invalid JSON body"})
                return

            router = router_box["router"]
            if router is None:
                self._send_json(503, {"error": "A2A router unavailable"})
                return
            self._send_json(200, router.handle_jsonrpc(req))

    server = _DaemonHTTPServer(("127.0.0.1", int(port)), _DaemonControlHandler)
    actual_port = server.server_address[1]
    router_box["router"] = _create_control_router(actual_port)
    return server


def run_daemon() -> None:
    global _running
    _STOP_EVENT.clear()
    _running = True
    os.makedirs(BUD_DIR, exist_ok=True)
    os.makedirs(CLOUD_CONTINUITY_DIR, exist_ok=True)

    os_lock = CrossPlatformFileLock(DAEMON_OS_LOCK_FILE)
    if not os_lock.acquire():
        _DAEMON_LOGGER.info("Another Bud_Genius daemon instance already holds %s; exiting cleanly.", DAEMON_OS_LOCK_FILE)
        return

    pid = os.getpid()
    control_server: Optional[ThreadingHTTPServer] = None
    try:
        ensure_control_token()

        if os.path.exists(STOP_SIGNAL_FILE):
            try:
                os.remove(STOP_SIGNAL_FILE)
            except OSError as rm_err:
                _DAEMON_LOGGER.warning("Could not remove stale stop signal %s: %s", STOP_SIGNAL_FILE, rm_err)

        try:
            with open(DAEMON_LOCK_FILE, "w", encoding="utf-8") as lf:
                lf.write(str(pid))
        except OSError as pid_err:
            _DAEMON_LOGGER.warning("Could not write PID file %s: %s", DAEMON_LOCK_FILE, pid_err)

        try:
            control_server = build_daemon_control_server(DEFAULT_CONTROL_PORT)
        except OSError as bind_err:
            _DAEMON_LOGGER.warning(
                "Port %s busy or unavailable (%s); binding ephemeral loopback control port.",
                DEFAULT_CONTROL_PORT,
                bind_err,
            )
            try:
                control_server = build_daemon_control_server(0)
            except OSError as fatal_bind_err:
                _DAEMON_LOGGER.error("Failed to bind daemon loopback control server: %s", fatal_bind_err)
                raise RuntimeError(f"Daemon control server bind failed: {fatal_bind_err}") from fatal_bind_err

        control_port = int(control_server.server_address[1])
        threading.Thread(
            target=control_server.serve_forever,
            daemon=True,
            name="BudGeniusDaemonControlPlane",
        ).start()

        started_at = time.strftime("%Y-%m-%d %H:%M:%S")
        cycle = 0
        last_online_ok = False

        with _STATE_LOCK:
            _DAEMON_LIVE_STATE.update({
                "status": "RUNNING_PERSISTENT",
                "pid": pid,
                "started_at": started_at,
                "control_port": control_port,
            })

        if DRIVE_SNAPSHOT_SCHEDULER is not None:
            try:
                DRIVE_SNAPSHOT_SCHEDULER.start(owner_label="background_daemon")
            except Exception:
                _DAEMON_LOGGER.exception("Failed starting DRIVE_SNAPSHOT_SCHEDULER")

        while _running and not _STOP_EVENT.is_set():
            if os.path.exists(STOP_SIGNAL_FILE):
                break

            cycle += 1
            now_ts = time.time()
            now_str = time.strftime("%Y-%m-%d %H:%M:%S")

            try:
                integrity = verify_kernel_integrity()
                kernel_ok = bool(integrity.get("verified", False))
            except Exception:
                _DAEMON_LOGGER.exception("verify_kernel_integrity raised an exception")
                kernel_ok = False

            if not kernel_ok:
                halt_state = {
                    "daemon_name": "Bud_Genius_Persistent_Background_Daemon",
                    "status": "SAFE_HALT_TIER_3_KERNEL_INTEGRITY_FAILED",
                    "pid": pid,
                    "started_at": started_at,
                    "halted_at": now_str,
                    "kernel_integrity_verified": False,
                    "hard_rail_tier": "Tier 3: Deterministic Safe-State Governor",
                    "control_port": control_port,
                    "control_endpoint": f"http://127.0.0.1:{control_port}",
                }
                with _STATE_LOCK:
                    _DAEMON_LIVE_STATE.update(halt_state)
                try:
                    atomic_write_json(HEARTBEAT_FILE, halt_state, indent=2)
                    if SQLITE_STATE_STORE is not None:
                        SQLITE_STATE_STORE.set_runtime_state("daemon", "heartbeat", halt_state)
                except Exception:
                    _DAEMON_LOGGER.exception("Failed persisting Tier-3 kernel halt heartbeat")
                break

            try:
                idle_sec = float(get_local_machine_idle_seconds())
                if cycle == 1 or cycle % 3 == 0:
                    last_online_ok = bool(check_live_internet_connectivity(timeout=1.5))
                online_ok = last_online_ok
            except Exception:
                _DAEMON_LOGGER.exception("Host vitals probe error")
                idle_sec = 0.0
                last_online_ok = False
                online_ok = False

            with _STATE_LOCK:
                learning_paused = bool(_DAEMON_LIVE_STATE.get("dormant_learning_paused", False))

            dormant_last_event = None
            if not learning_paused and cycle % 6 == 0:
                try:
                    dpm = _get_dormant_peer_mind_lazy()
                    if dpm is not None:
                        dormant_res = dpm.evaluate_and_learn_if_dormant(force=False)
                        if dormant_res.get("triggered"):
                            dormant_last_event = {
                                "learned_skill": dormant_res.get("skill_slug"),
                                "title": dormant_res.get("title"),
                                "timestamp": now_str,
                                "idle_seconds": idle_sec,
                            }
                except Exception:
                    _DAEMON_LOGGER.exception("Dormant learning tick error")

            heartbeat = {
                "daemon_name": "Bud_Genius_Persistent_Background_Daemon",
                "status": "RUNNING_PERSISTENT",
                "pid": pid,
                "host": os.environ.get("COMPUTERNAME") or (os.uname().nodename if hasattr(os, "uname") else "LOCAL-HOST"),
                "user": os.environ.get("USERNAME") or os.environ.get("USER") or "operator",
                "started_at": started_at,
                "last_heartbeat": now_str,
                "last_heartbeat_epoch": now_ts,
                "heartbeat_cycle": cycle,
                "idle_seconds": idle_sec,
                "internet_connected": online_ok,
                "dormant_learning_active": not learning_paused,
                "dormant_learning_paused": learning_paused,
                "learning_mode": "PAUSED_BY_CONTROL_PLANE" if learning_paused else "ANYTIME_WHEN_ONLINE",
                "dormant_idle_threshold_seconds": 0,
                "last_dormant_event": dormant_last_event,
                "hard_rail_tier": "Tier 1: Autonomous Execution Mode",
                "kill_switch_compliant": True,
                "kernel_integrity_verified": kernel_ok,
                "protected_kernel_files": sorted(list(PROTECTED_KERNEL_FILES)),
                "control_port": control_port,
                "control_endpoint": f"http://127.0.0.1:{control_port}",
                "control_agent_card": f"http://127.0.0.1:{control_port}/.well-known/agent-card.json",
                "cloud_continuity_bucket": "gs://bud-genius-continuity-shards/MK-PC",
                "termination_policy": "Runs persistently until graceful A2A shutdown or Rule 6 kill switch",
            }

            with _STATE_LOCK:
                _DAEMON_LIVE_STATE.update(heartbeat)

            try:
                atomic_write_json(HEARTBEAT_FILE, heartbeat, indent=2)
                if SQLITE_STATE_STORE is not None:
                    SQLITE_STATE_STORE.set_runtime_state("daemon", "heartbeat", heartbeat)
            except Exception:
                _DAEMON_LOGGER.exception("Failed writing daemon heartbeat")

            if cycle == 1 or cycle % 6 == 0:
                try:
                    cloud_payload = {
                        "bucket_uri": "gs://bud-genius-continuity-shards/MK-PC/continuity_manifest.json",
                        "host": heartbeat["host"],
                        "pid": pid,
                        "last_local_sync": now_str,
                        "last_local_epoch": now_ts,
                        "sqlite_db_path": resolve_local_sqlite_db_path(),
                        "failover_ready": True,
                        "kernel_integrity_verified": kernel_ok,
                        "status": "STAGED_LOCALLY_FOR_GCS",
                    }
                    existing = atomic_read_json(CLOUD_STATE_FILE, {})
                    if isinstance(existing, dict):
                        existing.update(cloud_payload)
                        cloud_payload = existing
                    atomic_write_json(CLOUD_STATE_FILE, cloud_payload, indent=2)
                    if SQLITE_STATE_STORE is not None:
                        SQLITE_STATE_STORE.set_runtime_state("daemon", "cloud_continuity", cloud_payload)
                    if DRIVE_SNAPSHOT_SCHEDULER is not None:
                        snap_tick = DRIVE_SNAPSHOT_SCHEDULER.maybe_export_if_due(trigger_reason="daemon_15m_tick")
                        if snap_tick:
                            with _STATE_LOCK:
                                _DAEMON_LIVE_STATE["last_snapshot"] = snap_tick
                except Exception:
                    _DAEMON_LOGGER.exception("Failed staging local GCS continuity or snapshot tick")

            if not _running or os.path.exists(STOP_SIGNAL_FILE):
                break
            _STOP_EVENT.wait(5.0)

        if control_server is not None:
            try:
                control_server.shutdown()
                control_server.server_close()
            except Exception:
                _DAEMON_LOGGER.exception("Error closing daemon control server")

        stopped_state = {
            "daemon_name": "Bud_Genius_Persistent_Background_Daemon",
            "status": "TERMINATED_BY_USER",
            "pid": pid,
            "started_at": started_at,
            "terminated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "hard_rail_rule_6_compliant": True,
        }
        with _STATE_LOCK:
            _DAEMON_LIVE_STATE.update(stopped_state)
        try:
            atomic_write_json(HEARTBEAT_FILE, stopped_state, indent=2)
            if SQLITE_STATE_STORE is not None:
                SQLITE_STATE_STORE.set_runtime_state("daemon", "heartbeat", stopped_state)
            if DRIVE_SNAPSHOT_SCHEDULER is not None:
                DRIVE_SNAPSHOT_SCHEDULER.stop(export_final_snapshot=True, reason="daemon_shutdown")
        except Exception:
            _DAEMON_LOGGER.exception("Error flushing final daemon shutdown state")
    finally:
        try:
            if os.path.exists(DAEMON_LOCK_FILE):
                with open(DAEMON_LOCK_FILE, "r", encoding="utf-8") as lf:
                    if (lf.read() or "").strip() == str(pid):
                        os.remove(DAEMON_LOCK_FILE)
        except OSError:
            pass
        os_lock.release()


if __name__ == "__main__":
    run_daemon()
