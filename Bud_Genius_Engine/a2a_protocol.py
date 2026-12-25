"""
Bud_Genius 2.0 — Phase 3: Google GEAR Agent-to-Agent (A2A) Protocol Core
Implements standardized A2A discovery & JSON-RPC 2.0 task exchange across:
  - Local Mesh LLM & Skippy Cluster Gateway (`bud_genius_mesh_gateway.py`)
  - Android Pocket Node & Mobile Bridge (`bud_genius_mobile_bridge.py`)
  - Persistent Background Daemon Control Plane (`bud_genius_daemon.py`)

Endpoints & Methods:
  - GET  /.well-known/agent-card.json  (Standard A2A AgentCard manifest)
  - POST /a2a                          (JSON-RPC 2.0: tasks/send, tasks/get, tasks/cancel,
                                        agent/authenticatedExtendedCard)

Hard-Rail Invariants:
  - Constant-time Bearer token verification on all mutating / task endpoints.
  - Pre-execution Hard-Rail screening (`RESILIENT_GOVERNANCE`) on every incoming A2A task text.
"""

from __future__ import annotations

import ipaddress
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Callable, Dict, List, Optional

try:
    from .hard_rail_kernel import RESILIENT_GOVERNANCE
    from .runtime_security_shields import (
        get_budgenius_logger,
        scrub_sensitive_egress,
        scrub_sensitive_structure,
    )
    from .untrusted_ingress_guard import inspect_and_frame_untrusted_input
except ImportError:
    from hard_rail_kernel import RESILIENT_GOVERNANCE
    from runtime_security_shields import (
        get_budgenius_logger,
        scrub_sensitive_egress,
        scrub_sensitive_structure,
    )
    from untrusted_ingress_guard import inspect_and_frame_untrusted_input

_A2A_LOGGER = get_budgenius_logger("a2a_protocol")


A2A_PROTOCOL_VERSION = "0.2.5"


def build_agent_card(
    *,
    name: str,
    description: str,
    url: str,
    skills: List[Dict[str, Any]],
    version: str = "2.0.0-gear",
    provider_org: str = "Bud_Genius (mkalhaj)",
    streaming: bool = False,
    push_notifications: bool = False,
    require_bearer: bool = True,
) -> Dict[str, Any]:
    """Builds a standards-compliant A2A AgentCard JSON document (`/.well-known/agent-card.json`)."""
    return {
        "protocolVersion": A2A_PROTOCOL_VERSION,
        "name": name,
        "description": description,
        "url": url.rstrip("/"),
        "version": version,
        "provider": {"organization": provider_org},
        "capabilities": {
            "streaming": bool(streaming),
            "pushNotifications": bool(push_notifications),
            "stateTransitionHistory": True,
        },
        "authentication": {
            "schemes": ["bearer"] if require_bearer else ["none"],
        },
        "defaultInputModes": ["text/plain", "application/json"],
        "defaultOutputModes": ["text/plain", "application/json"],
        "skills": skills,
        "hardRailDoctrine": {
            "governedBy": "Engineering Resilient Intelligence (mkalhaj)",
            "rulesEnforced": ["Rule 4 Honest Boundary", "Rule 5/6 IP Red Line", "50% Diagnostic Floor"],
        },
    }


def extract_a2a_message_text(params: Dict[str, Any]) -> str:
    """Extracts plain text or JSON payload from an A2A `tasks/send` params object."""
    if not isinstance(params, dict):
        return ""
    msg = params.get("message")
    if isinstance(msg, dict):
        parts = msg.get("parts") or []
        texts: List[str] = []
        for p in parts:
            if not isinstance(p, dict):
                continue
            if p.get("type") == "text" and p.get("text"):
                texts.append(str(p["text"]))
            elif "text" in p and p["text"]:
                texts.append(str(p["text"]))
            elif "data" in p and p["data"] is not None:
                texts.append(json.dumps(p["data"], ensure_ascii=False))
        if texts:
            return "\n".join(texts).strip()
    if isinstance(params.get("text"), str):
        return params["text"].strip()
    if isinstance(params.get("directive"), str):
        return params["directive"].strip()
    return ""


_DEFAULT_A2A_STORE = object()


def _resolve_default_a2a_sqlite_store() -> Optional[Any]:
    try:
        from .sqlite_state_store import SQLITE_STATE_STORE
        return SQLITE_STATE_STORE
    except ImportError:
        try:
            from sqlite_state_store import SQLITE_STATE_STORE  # type: ignore
            return SQLITE_STATE_STORE
        except Exception as exc:
            _A2A_LOGGER.warning("SQLite A2A store unavailable; falling back to in-memory store: %s", exc)
            return None


class A2ATaskRouter:
    """Thread-safe A2A JSON-RPC 2.0 server router with Hard-Rail screening and persistent SQLite WAL task store."""

    def __init__(
        self,
        *,
        card_builder: Callable[[], Dict[str, Any]],
        task_executor: Callable[[str, Optional[str], Dict[str, Any]], Dict[str, Any]],
        max_tasks: int = 200,
        enforce_hard_rails: bool = True,
        store: Any = _DEFAULT_A2A_STORE,
    ) -> None:
        self._card_builder = card_builder
        self._task_executor = task_executor
        self._max_tasks = max(20, int(max_tasks))
        self._enforce_hard_rails = enforce_hard_rails
        self._store = _resolve_default_a2a_sqlite_store() if store is _DEFAULT_A2A_STORE else store
        self._lock = threading.RLock()
        self._tasks: Dict[str, Dict[str, Any]] = {}

    def get_agent_card(self) -> Dict[str, Any]:
        return self._card_builder()

    def _cache_in_memory(self, task_id: str, task_obj: Dict[str, Any]) -> None:
        with self._lock:
            self._tasks[task_id] = task_obj
            if len(self._tasks) > self._max_tasks:
                oldest = next(iter(self._tasks))
                self._tasks.pop(oldest, None)

    def _store_task(self, task_id: str, task_obj: Dict[str, Any]) -> None:
        self._cache_in_memory(task_id, task_obj)
        if self._store is not None and hasattr(self._store, "upsert_a2a_task"):
            try:
                self._store.upsert_a2a_task(task_obj, max_retained=max(200, self._max_tasks * 5))
            except Exception:
                _A2A_LOGGER.exception("Failed persisting A2A task '%s' to SQLite store", task_id)

    def _load_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        if not task_id:
            return None
        if self._store is not None and hasattr(self._store, "get_a2a_task"):
            try:
                persisted = self._store.get_a2a_task(task_id)
                if isinstance(persisted, dict):
                    self._cache_in_memory(task_id, persisted)
                    return persisted
            except Exception:
                _A2A_LOGGER.exception("Failed reading A2A task '%s' from SQLite store", task_id)
        with self._lock:
            cached = self._tasks.get(task_id)
            return dict(cached) if isinstance(cached, dict) else None

    def handle_jsonrpc(self, req: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(req, dict):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid JSON-RPC request object."},
            }

        req_id = req.get("id")
        method = str(req.get("method") or "").strip()
        params = req.get("params") if isinstance(req.get("params"), dict) else {}

        if method == "agent/authenticatedExtendedCard":
            return {"jsonrpc": "2.0", "id": req_id, "result": self.get_agent_card()}

        if method == "tasks/get":
            task_id = str(params.get("id") or "").strip()
            found = self._load_task(task_id)
            if not found:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32001, "message": f"Task not found: {task_id}"},
                }
            return {"jsonrpc": "2.0", "id": req_id, "result": found}

        if method == "tasks/cancel":
            task_id = str(params.get("id") or "").strip()
            found = self._load_task(task_id)
            if not found:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32001, "message": f"Task not found: {task_id}"},
                }
            found["status"] = {
                "state": "canceled",
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "message": "Canceled via A2A tasks/cancel.",
            }
            self._store_task(task_id, found)
            return {"jsonrpc": "2.0", "id": req_id, "result": found}

        if method in ("tasks/send", "message/send"):
            task_id = str(params.get("id") or f"task-{uuid.uuid4().hex[:12]}")
            session_id = str(params.get("sessionId") or f"sess-{uuid.uuid4().hex[:8]}")
            skill_id = str(params.get("skillId") or (params.get("metadata") or {}).get("skillId") or "").strip() or None
            text = extract_a2a_message_text(params)
            now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

            task_obj: Dict[str, Any] = {
                "id": task_id,
                "sessionId": session_id,
                "status": {"state": "working", "timestamp": now_iso},
                "artifacts": [],
                "metadata": {"skillId": skill_id or "default"},
            }
            self._store_task(task_id, task_obj)

            # Mandatory Hard-Rail & DEF-03 pre-execution screening on every incoming A2A directive
            if self._enforce_hard_rails and text:
                verdict: Optional[Dict[str, Any]] = None
                if RESILIENT_GOVERNANCE is not None:
                    verdict = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails(text)
                elif inspect_and_frame_untrusted_input is not None:
                    verdict = inspect_and_frame_untrusted_input(text, source="a2a_rpc", block_on_hijack=True)
                if verdict is not None and not verdict.get("allowed", True):
                    hr_state = "input-required" if float(verdict.get("weight_pct", 0.0)) >= 50.0 else "failed"
                    task_obj["status"] = {
                        "state": hr_state,
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "hardRailStatus": verdict.get("status"),
                        "weightPct": verdict.get("weight_pct", 0.0),
                    }
                    task_obj["artifacts"] = [{
                        "name": "hard_rail_verdict",
                        "parts": [{"type": "text", "text": str(verdict.get("response", "Hard-Rail blocked."))}],
                    }]
                    self._store_task(task_id, task_obj)
                    return {"jsonrpc": "2.0", "id": req_id, "result": task_obj}

            try:
                exec_res = self._task_executor(text, skill_id, params)
                out_text, _ = scrub_sensitive_egress(str(exec_res.get("text") or ""))
                raw_data = exec_res.get("data")
                out_data = scrub_sensitive_structure(raw_data) if raw_data is not None else None
                state_lbl = str(exec_res.get("state") or "completed")
                parts: List[Dict[str, Any]] = []
                if out_text:
                    parts.append({"type": "text", "text": out_text})
                if out_data is not None:
                    parts.append({"type": "data", "data": out_data})
                if not parts:
                    parts.append({"type": "text", "text": "OK"})

                task_obj["status"] = {
                    "state": state_lbl,
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
                task_obj["artifacts"] = [{
                    "name": scrub_sensitive_egress(str(exec_res.get("artifact_name", "response")))[0],
                    "parts": parts,
                }]
                self._store_task(task_id, task_obj)
                return {"jsonrpc": "2.0", "id": req_id, "result": task_obj}
            except Exception as exc:
                safe_err, _ = scrub_sensitive_egress(str(exc))
                _A2A_LOGGER.exception("A2A task execution error (task_id=%s, skill_id=%s)", task_id, skill_id)
                task_obj["status"] = {
                    "state": "failed",
                    "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "error": safe_err,
                }
                self._store_task(task_id, task_obj)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32000, "message": f"Task execution error: {safe_err}"},
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unsupported A2A method: {method}"},
        }


def is_local_or_lan_a2a_host(host: str) -> bool:
    """Validates loopback, RFC-1918 / ULA private LAN, and link-local hosts via `ipaddress.ip_address` (`A-03`),
    avoiding false-positive string-prefix matches like `172.160.x.x` or `10.attacker.example`."""
    clean = (host or "").strip().lower().strip("[]").rstrip(".")
    if not clean:
        return False
    if clean in ("localhost", "ip6-localhost"):
        return True
    if "%" in clean:
        clean = clean.split("%", 1)[0]
    try:
        ip_obj = ipaddress.ip_address(clean)
    except ValueError:
        return False
    mapped = getattr(ip_obj, "ipv4_mapped", None)
    if mapped is not None:
        ip_obj = mapped
    return bool(ip_obj.is_loopback or ip_obj.is_private or ip_obj.is_link_local)


def _open_a2a_url(req: urllib.request.Request, timeout: float) -> Any:
    """Bypasses system HTTP proxies strictly for verified local/LAN A2A IPC (`ipaddress` validated)."""
    host = urllib.parse.urlsplit(req.full_url).hostname or ""
    if is_local_or_lan_a2a_host(host):
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        return opener.open(req, timeout=timeout)
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_agent_card(base_url: str, timeout: float = 2.0) -> Optional[Dict[str, Any]]:
    """Discovers a peer agent's A2A AgentCard at `/.well-known/agent-card.json`."""
    url = f"{base_url.rstrip('/')}/.well-known/agent-card.json"
    req = urllib.request.Request(url, method="GET")
    try:
        with _open_a2a_url(req, timeout=timeout) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                return data if isinstance(data, dict) else None
    except Exception as exc:
        _A2A_LOGGER.debug("fetch_agent_card probe to '%s' did not succeed: %s", url, exc)
        return None
    return None


def send_a2a_task(
    base_url: str,
    message_text: str,
    *,
    skill_id: Optional[str] = None,
    bearer_token: str = "",
    metadata: Optional[Dict[str, Any]] = None,
    timeout: float = 10.0,
) -> Optional[Dict[str, Any]]:
    """Dispatches a JSON-RPC 2.0 `tasks/send` call to a local/LAN A2A agent endpoint."""
    url = f"{base_url.rstrip('/')}/a2a"
    safe_message_text, _ = scrub_sensitive_egress(message_text)
    payload = {
        "jsonrpc": "2.0",
        "id": f"rpc-{uuid.uuid4().hex[:8]}",
        "method": "tasks/send",
        "params": {
            "id": f"task-{uuid.uuid4().hex[:10]}",
            "skillId": skill_id or "default",
            "metadata": dict(metadata or {}),
            "message": {
                "role": "user",
                "parts": [{"type": "text", "text": safe_message_text}],
            },
        },
    }
    headers = {"Content-Type": "application/json"}
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with _open_a2a_url(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data if isinstance(data, dict) else None
    except Exception as exc:
        _A2A_LOGGER.debug("send_a2a_task to '%s' failed: %s", url, exc)
        return None
