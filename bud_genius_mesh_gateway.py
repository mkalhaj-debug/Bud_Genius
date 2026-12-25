"""
Bud_Genius Local Mesh LLM & Skippy Cluster Gateway (http://127.0.0.1:9337)
Pure Python stdlib HTTP gateway pooling local Ollama/llama.cpp runtimes, LAN Skippy
layer-split cluster plans, and Google Gemma 4 / Gemini hybrid fallback (with OpenAI SSE
streaming and multimodal list-part content normalization).
Strictly zero third-party OpenAI or Anthropic SDK imports.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import os
import platform
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple
import urllib.request

_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

# Fail-closed protocol, governance, model-router, and security imports
from Bud_Genius_Engine.a2a_protocol import A2ATaskRouter, build_agent_card
from Bud_Genius_Engine.atomic_io import atomic_read_json, atomic_write_json, resolve_tool_output_dir
from Bud_Genius_Engine.core_context import _create_genai_client, resolve_gemini_api_key
from Bud_Genius_Engine.hard_rail_kernel import RESILIENT_GOVERNANCE
from Bud_Genius_Engine.model_router import (
    DEFAULT_FAST_MODEL,
    UI_SELECTABLE_MODELS,
    VERIFIED_CHAT_FALLBACK_SEQUENCE,
    get_ordered_candidate_models,
)
from Bud_Genius_Engine.runtime_security_shields import (
    GatewayAuthRateLimiter,
    enforce_owner_only_file_permissions,
    get_budgenius_logger,
    read_bounded_http_body,
    resolve_budgenius_appdata_root,
    scrub_sensitive_egress,
    validate_host_header,
)

_MESH_LOGGER = get_budgenius_logger("mesh_gateway")

try:
    from Bud_Genius_Engine.sqlite_state_store import SQLITE_STATE_STORE
except ImportError as _sq_err:
    _MESH_LOGGER.warning("SQLITE_STATE_STORE unavailable in mesh_gateway: %s", _sq_err)
    SQLITE_STATE_STORE = None  # type: ignore[assignment]

_AUTH_RATE_LIMITER = GatewayAuthRateLimiter(max_failures=10, window_seconds=60.0)
_MAX_MESH_BODY_BYTES = 2_000_000

BUD_DIR = resolve_budgenius_appdata_root()
PID_FILE = os.path.join(BUD_DIR, "mesh_gateway.pid")
STATE_FILE = os.path.join(BUD_DIR, "mesh_gateway_state.json")
STOP_SIGNAL = os.path.join(BUD_DIR, "mesh_gateway_stop.signal")
CLUSTER_PLAN_FILE = os.path.join(resolve_tool_output_dir("Mesh_Clusters"), "skippy_cluster_plan.json")
DEFAULT_PORT = int(os.environ.get("BUD_MESH_PORT", "9337"))
_ACTIVE_PORT = DEFAULT_PORT
TOKEN_FILE = os.path.join(BUD_DIR, "mesh_gateway.token")


def _get_cloud_hybrid_models() -> List[str]:
    """Dynamically derives verified Google Gemini / Gemma 4 cloud fallback models from `model_router`."""
    ordered: List[str] = []
    for m in list(UI_SELECTABLE_MODELS) + list(VERIFIED_CHAT_FALLBACK_SEQUENCE):
        if m and m not in ordered:
            ordered.append(m)
    return ordered


def _allowed_origins_for_port(port: int) -> frozenset[str]:
    return frozenset({
        f"http://127.0.0.1:{port}",
        f"http://localhost:{port}",
        "http://127.0.0.1",
        "http://localhost",
    })


def _extract_openai_message_text(content: Any) -> str:
    """Extracts plain text from either a string `content` or an OpenAI multimodal content-parts list."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        segments: List[str] = []
        for item in content:
            if isinstance(item, str):
                segments.append(item)
            elif isinstance(item, dict):
                part_type = str(item.get("type") or "text").lower()
                if part_type in ("text", "input_text", "output_text"):
                    txt = item.get("text") if "text" in item else item.get("input_text")
                    if txt is not None:
                        segments.append(str(txt))
        return "\n".join(s for s in segments if s)
    return str(content)


def _probe_http_json(
    url: str,
    timeout: float = 1.5,
    method: str = "GET",
    payload: Optional[Dict[str, Any]] = None,
) -> Optional[Any]:
    data_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data_bytes is not None else {}
    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", "ignore"))
    except Exception:
        return None


def _probe_local_hardware() -> Dict[str, Any]:
    return {
        "host": os.environ.get("COMPUTERNAME") or (os.uname().nodename if hasattr(os, "uname") else "LOCAL-HOST"),
        "platform": platform.platform(),
        "cpu_cores": os.cpu_count() or 8,
    }


def _ensure_ollama_serving(wait_seconds: float = 2.0) -> bool:
    if _probe_http_json("http://127.0.0.1:11434/api/tags", timeout=0.5) is not None:
        return True
    ollama_exe = shutil.which("ollama") or os.path.join(
        os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"
    )
    if ollama_exe and os.path.isfile(ollama_exe):
        try:
            kw: Dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
            }
            if sys.platform.startswith("win"):
                kw["creationflags"] = 0x08000000 | 0x00000008
            subprocess.Popen([ollama_exe, "serve"], **kw)
            deadline = time.time() + max(0.5, wait_seconds)
            while time.time() < deadline:
                time.sleep(0.25)
                if _probe_http_json("http://127.0.0.1:11434/api/tags", timeout=0.5) is not None:
                    return True
        except OSError as exc:
            _MESH_LOGGER.warning("Could not auto-start Ollama runtime: %s", exc)
    return False


def _run_gemini_text(prompt: str, preferred_models: Optional[List[str]] = None) -> Optional[str]:
    key = resolve_gemini_api_key()
    client = _create_genai_client(key, timeout_ms=25000, max_attempts=1) if key else None
    if client is None:
        return None
    cands = list(preferred_models or []) + [
        m for m in get_ordered_candidate_models(fallback_pool=VERIFIED_CHAT_FALLBACK_SEQUENCE)
        if m not in (preferred_models or [])
    ]
    for m in cands:
        if not m:
            continue
        try:
            resp = client.models.generate_content(model=m, contents=prompt)
            if resp and getattr(resp, "text", None):
                return str(resp.text).strip()
        except Exception as exc:
            _MESH_LOGGER.debug("Gemini hybrid fallback candidate %s error: %s", m, exc)
            continue
    return None


def _load_or_create_mesh_token() -> str:
    env_tok = os.environ.get("BUD_MESH_TOKEN", "").strip()
    if env_tok:
        return env_tok
    try:
        if os.path.isfile(TOKEN_FILE):
            with open(TOKEN_FILE, "r", encoding="utf-8") as tf:
                existing = tf.read().strip()
            if existing:
                try:
                    enforce_owner_only_file_permissions(TOKEN_FILE)
                except OSError:
                    pass
                return existing
        os.makedirs(BUD_DIR, exist_ok=True)
        tok = secrets.token_hex(24)
        fd, tmp_p = tempfile.mkstemp(dir=BUD_DIR, prefix=".mesh_tok_", suffix=".tmp")
        try:
            if os.name != "nt":
                os.chmod(tmp_p, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as tf:
                tf.write(tok)
                tf.flush()
                os.fsync(tf.fileno())
            os.replace(tmp_p, TOKEN_FILE)
        finally:
            if os.path.exists(tmp_p):
                try:
                    os.remove(tmp_p)
                except OSError:
                    pass
        enforce_owner_only_file_permissions(TOKEN_FILE)
        return tok
    except OSError as exc:
        _MESH_LOGGER.error("Failed persisting mesh token at %s: %s", TOKEN_FILE, exc)
        return secrets.token_hex(24)


_MESH_TOKEN = _load_or_create_mesh_token()


_OLLAMA_MODELS_CACHE: Tuple[float, List[str]] = (0.0, [])


def _get_ollama_models() -> List[str]:
    global _OLLAMA_MODELS_CACHE
    now_m = time.monotonic()
    if (now_m - _OLLAMA_MODELS_CACHE[0]) < 8.0:
        return list(_OLLAMA_MODELS_CACHE[1])
    port_open = False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.12)
            port_open = sock.connect_ex(("127.0.0.1", 11434)) == 0
    except OSError:
        port_open = False
    if not port_open:
        _OLLAMA_MODELS_CACHE = (now_m, [])
        return []
    tags = _probe_http_json("http://127.0.0.1:11434/api/tags", timeout=0.6)
    models = (
        [str(m.get("name")) for m in (tags.get("models") or []) if isinstance(m, dict) and m.get("name")]
        if isinstance(tags, dict)
        else []
    )
    _OLLAMA_MODELS_CACHE = (now_m, models)
    return list(models)


def _call_ollama_chat(model: str, messages: List[Dict[str, str]]) -> Optional[str]:
    payload = {"model": model, "messages": messages, "stream": False}
    res = _probe_http_json("http://127.0.0.1:11434/api/chat", timeout=45.0, method="POST", payload=payload)
    if isinstance(res, dict):
        msg = res.get("message")
        if isinstance(msg, dict) and msg.get("content"):
            return str(msg["content"]).strip()
    return None


def _build_mesh_agent_card(port: Optional[int] = None) -> Dict[str, Any]:
    effective_port = int(port if port is not None else _ACTIVE_PORT)
    return build_agent_card(
        name="Bud_Genius_Mesh_LLM_Gateway",
        description="Local Mesh LLM, Ollama/Gemma 4 hybrid router, and Skippy LAN layer-split cluster coordinator.",
        url=f"http://127.0.0.1:{effective_port}",
        skills=[
            {
                "id": "cluster_status",
                "name": "Cluster Hardware & Skippy Plan Inspection",
                "description": "Returns host RAM/VRAM telemetry, active Ollama models, and Skippy layer-split cluster plan.",
            },
            {
                "id": "models_list",
                "name": "Available Mesh & Gemini Models",
                "description": "Lists local Ollama models and Google Gemini 4 / Gemma 4 hybrid fallback targets.",
            },
            {
                "id": "mesh_inference",
                "name": "Hybrid Local/Gemini Chat Completion",
                "description": "Routes prompts to local Ollama with automatic Google Gemini 4 hybrid failover.",
            },
        ],
    )


def _execute_mesh_a2a_task(text: str, skill_id: Optional[str], params: Dict[str, Any]) -> Dict[str, Any]:
    local_models = _get_ollama_models()
    low = (text or "").strip().lower()
    effective_skill = (skill_id or "").strip().lower()

    if effective_skill in ("cluster_status", "cluster") or low in ("cluster", "cluster_status", "status"):
        plan = atomic_read_json(CLUSTER_PLAN_FILE, default={})
        data = {"hardware": _probe_local_hardware(), "ollama_models": local_models, "skippy_plan": plan}
        return {
            "text": f"Mesh Cluster online with {len(local_models)} local model(s).",
            "data": data,
            "artifact_name": "cluster_status",
        }

    if effective_skill in ("models_list", "models") or low in ("models", "list models"):
        cloud_models = _get_cloud_hybrid_models()
        return {
            "text": f"Local models: {local_models} | Cloud models: {cloud_models}",
            "data": {"local_models": local_models, "cloud_models": cloud_models},
            "artifact_name": "models_list",
        }

    req_model = str((params.get("metadata") or {}).get("model") or "").strip()
    messages = [{"role": "user", "content": text or "ping"}]
    reply_text: Optional[str] = None
    used_model = req_model or (local_models[0] if local_models else DEFAULT_FAST_MODEL)
    route_kind = "local-ollama"

    if local_models and (not req_model or req_model in local_models or not req_model.startswith(("gemini-", "gemma-4-"))):
        target_local = req_model if req_model in local_models else local_models[0]
        reply_text = _call_ollama_chat(target_local, messages)
        if reply_text:
            used_model = target_local

    if not reply_text:
        route_kind = "google-gemini-hybrid"
        reply_text = _run_gemini_text(text or "ping", preferred_models=[req_model] if req_model else None)

    if not reply_text:
        return {"state": "failed", "text": "No local Ollama or Google Gemini backend returned a completion."}

    safe_reply, _ = scrub_sensitive_egress(reply_text)
    return {
        "text": safe_reply,
        "data": {"model": used_model, "route": route_kind},
        "artifact_name": "mesh_completion",
    }


_MESH_A2A_ROUTER = A2ATaskRouter(
    card_builder=lambda: _build_mesh_agent_card(_ACTIVE_PORT),
    task_executor=_execute_mesh_a2a_task,
)


class _MeshHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _MeshGatewayHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _bound_port(self) -> int:
        if getattr(self, "server", None) is not None and getattr(self.server, "server_address", None):
            return int(self.server.server_address[1])
        return _ACTIVE_PORT

    def _cors_origin(self) -> Optional[str]:
        origin = (self.headers.get("Origin") or "").strip().rstrip("/")
        if origin in _allowed_origins_for_port(self._bound_port()):
            return origin
        return None

    def _is_authorized(self) -> bool:
        auth_hdr = (self.headers.get("Authorization") or "").strip()
        if auth_hdr.startswith("Bearer "):
            candidate = auth_hdr[7:].strip()
            return bool(candidate) and hmac.compare_digest(candidate, _MESH_TOKEN)
        return False

    def _send_json(self, code: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        allowed_origin = self._cors_origin()
        if allowed_origin:
            self.send_header("Access-Control-Allow-Origin", allowed_origin)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    def _send_sse_completion(self, cmpl_id: str, created_ts: int, model_id: str, route_kind: str, content: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        allowed_origin = self._cors_origin()
        if allowed_origin:
            self.send_header("Access-Control-Allow-Origin", allowed_origin)
            self.send_header("Vary", "Origin")
        self.end_headers()

        chunk_size = 120
        slices = [content[i : i + chunk_size] for i in range(0, len(content), chunk_size)] or [""]
        for idx, piece in enumerate(slices):
            delta: Dict[str, Any] = {"content": piece}
            if idx == 0:
                delta["role"] = "assistant"
            evt = {
                "id": cmpl_id,
                "object": "chat.completion.chunk",
                "created": created_ts,
                "model": model_id,
                "route": route_kind,
                "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
            }
            self.wfile.write(f"data: {json.dumps(evt, ensure_ascii=False)}\n\n".encode("utf-8"))

        final_evt = {
            "id": cmpl_id,
            "object": "chat.completion.chunk",
            "created": created_ts,
            "model": model_id,
            "route": route_kind,
            "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
        }
        self.wfile.write(f"data: {json.dumps(final_evt, ensure_ascii=False)}\n\n".encode("utf-8"))
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        allowed_origin = self._cors_origin()
        if allowed_origin:
            self.send_header("Access-Control-Allow-Origin", allowed_origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self) -> None:
        if not validate_host_header(self.headers.get("Host")):
            self._send_json(403, {"error": "SEC-04 Forbidden Host header (DNS-rebinding protection)"})
            return
        client_ip = self.client_address[0] if self.client_address else "unknown"
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        bound_port = self._bound_port()
        local_models = _get_ollama_models()

        if path in ("/.well-known/agent-card.json", "/.well-known/agent.json"):
            self._send_json(200, _build_mesh_agent_card(bound_port))
            return

        if path in ("/", "/health"):
            self._send_json(200, {
                "status": "ONLINE",
                "service": "Bud_Genius Local Mesh LLM & Skippy Gateway",
                "pid": os.getpid(),
                "port": bound_port,
                "ollama_online": bool(local_models),
                "local_models": local_models,
                "cloud_backbone": "Google Gemini / Gemma 4",
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            })
            return

        if path in ("/v1/models", "/models"):
            now_i = int(time.time())
            items = [{"id": m, "object": "model", "created": now_i, "owned_by": "local-ollama"} for m in local_models]
            for gm in _get_cloud_hybrid_models():
                items.append({"id": gm, "object": "model", "created": now_i, "owned_by": "google-gemini"})
            self._send_json(200, {"object": "list", "data": items})
            return

        if path == "/api/cluster":
            if _AUTH_RATE_LIMITER.is_rate_limited(client_ip):
                self._send_json(429, {"error": "SEC-04 Too many failed authentication attempts"})
                return
            if not self._is_authorized():
                _AUTH_RATE_LIMITER.record_failure(client_ip)
                self._send_json(401, {"error": "Unauthorized: Bearer token required"})
                return
            plan = atomic_read_json(CLUSTER_PLAN_FILE, default={})
            self._send_json(200, {
                "hardware": _probe_local_hardware(),
                "ollama_models": local_models,
                "skippy_plan": plan,
            })
            return

        self._send_json(404, {"error": f"Unknown endpoint: {path}"})

    def do_POST(self) -> None:
        global _ACTIVE_PORT
        if not validate_host_header(self.headers.get("Host")):
            self._send_json(403, {"error": "SEC-04 Forbidden Host header (DNS-rebinding protection)"})
            return
        client_ip = self.client_address[0] if self.client_address else "unknown"
        if _AUTH_RATE_LIMITER.is_rate_limited(client_ip):
            self._send_json(429, {"error": "SEC-04 Too many failed authentication attempts"})
            return
        if not self._is_authorized():
            _AUTH_RATE_LIMITER.record_failure(client_ip)
            self._send_json(401, {"error": "Unauthorized: Bearer token required"})
            return

        _ACTIVE_PORT = self._bound_port()
        path = self.path.split("?", 1)[0].rstrip("/")
        if path not in ("/a2a", "/v1/a2a", "/v1/chat/completions", "/chat/completions"):
            self._send_json(404, {"error": f"Unknown POST endpoint: {path}"})
            return

        raw_body, body_err = read_bounded_http_body(
            self.headers,
            self.rfile,
            max_bytes=_MAX_MESH_BODY_BYTES,
        )
        if body_err is not None:
            self._send_json(body_err[0], {"error": body_err[1]})
            return

        try:
            req = json.loads((raw_body or b"{}").decode("utf-8", "ignore"))
            if not isinstance(req, dict):
                self._send_json(400, {"error": "JSON object body required"})
                return
        except json.JSONDecodeError:
            self._send_json(400, {"error": "Invalid JSON body"})
            return

        if path in ("/a2a", "/v1/a2a"):
            self._send_json(200, _MESH_A2A_ROUTER.handle_jsonrpc(req))
            return

        req_model = str(req.get("model") or "").strip()
        raw_messages = req.get("messages") or []
        if not isinstance(raw_messages, list) or not raw_messages:
            self._send_json(400, {"error": "messages list is required"})
            return

        normalized_messages: List[Dict[str, str]] = []
        for msg_item in raw_messages:
            if isinstance(msg_item, dict):
                role_s = str(msg_item.get("role") or "user")
                text_s = _extract_openai_message_text(msg_item.get("content"))
                normalized_messages.append({"role": role_s, "content": text_s})

        if not normalized_messages:
            self._send_json(400, {"error": "At least one valid message object is required"})
            return

        joined_ingress = "\n".join(m["content"] for m in normalized_messages if m["content"])
        if joined_ingress:
            verdict = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails(joined_ingress)
            if not verdict.get("allowed", True):
                self._send_json(403, {
                    "error": verdict.get("response", "Blocked by Hard-Rail / DEF-03 pre-execution gate."),
                    "hard_rail_status": verdict.get("status", "HARD_RAIL_BLOCKED"),
                })
                return

        stream_requested = bool(req.get("stream", False))
        local_models = _get_ollama_models()
        reply_text: Optional[str] = None
        used_model = req_model or (local_models[0] if local_models else DEFAULT_FAST_MODEL)
        route_kind = "local-ollama"

        # 1. Prefer local Ollama when requested model matches or no cloud model explicitly forced
        if local_models and (not req_model or req_model in local_models or not req_model.startswith(("gemini-", "gemma-4-"))):
            target_local = req_model if req_model in local_models else local_models[0]
            reply_text = _call_ollama_chat(target_local, normalized_messages)
            if reply_text:
                used_model = target_local

        # 2. Hybrid failover to Google Gemini 4 / Gemma 4 sourced from model_router
        if not reply_text:
            route_kind = "google-gemini-hybrid"
            prompt_joined = "\n".join(f"{m['role']}: {m['content']}" for m in normalized_messages)
            pref = [req_model] if req_model.startswith(("gemini-", "gemma-")) else []
            for fallback_m in _get_cloud_hybrid_models():
                if fallback_m not in pref:
                    pref.append(fallback_m)
            for candidate_m in pref:
                reply_text = _run_gemini_text(prompt_joined, preferred_models=[candidate_m])
                if reply_text:
                    used_model = candidate_m
                    break

        if not reply_text:
            self._send_json(503, {"error": "No local Ollama or Google Gemini backend returned a completion."})
            return

        safe_reply, _ = scrub_sensitive_egress(reply_text)
        cmpl_id = f"meshcmpl-{int(time.time() * 1000)}"
        created_ts = int(time.time())

        if stream_requested:
            self._send_sse_completion(cmpl_id, created_ts, used_model, route_kind, safe_reply)
            return

        self._send_json(200, {
            "id": cmpl_id,
            "object": "chat.completion",
            "created": created_ts,
            "model": used_model,
            "route": route_kind,
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": safe_reply},
                "finish_reason": "stop",
            }],
        })


def run_gateway(port: int = DEFAULT_PORT) -> None:
    global _ACTIVE_PORT
    os.makedirs(BUD_DIR, exist_ok=True)
    _ensure_ollama_serving(wait_seconds=3.5)
    if os.path.exists(STOP_SIGNAL):
        try:
            os.remove(STOP_SIGNAL)
        except OSError as exc:
            _MESH_LOGGER.warning("Could not remove stale stop signal %s: %s", STOP_SIGNAL, exc)

    pid = os.getpid()
    try:
        with open(PID_FILE, "w", encoding="utf-8") as pf:
            pf.write(str(pid))
    except OSError as exc:
        _MESH_LOGGER.warning("Could not write PID file %s: %s", PID_FILE, exc)

    server = _MeshHTTPServer(("127.0.0.1", int(port)), _MeshGatewayHandler)
    actual_port = int(server.server_address[1])
    _ACTIVE_PORT = actual_port
    server.timeout = 0.5
    stop_flag = {"stop": False}

    def _sig_handler(signum: Any, frame: Any) -> None:
        stop_flag["stop"] = True

    signal.signal(signal.SIGTERM, _sig_handler)
    signal.signal(signal.SIGINT, _sig_handler)

    run_state = {
        "status": "RUNNING",
        "pid": pid,
        "port": actual_port,
        "endpoint": f"http://127.0.0.1:{actual_port}/v1",
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    atomic_write_json(STATE_FILE, run_state)
    if SQLITE_STATE_STORE is not None:
        try:
            SQLITE_STATE_STORE.set_runtime_state("mesh_gateway", "state", run_state)
        except Exception as sq_exc:
            _MESH_LOGGER.warning("Failed persisting mesh_gateway RUNNING state: %s", sq_exc)

    try:
        while not stop_flag["stop"] and not os.path.exists(STOP_SIGNAL):
            server.handle_request()
    finally:
        server.server_close()
        stop_state = {
            "status": "STOPPED",
            "pid": pid,
            "port": actual_port,
            "stopped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        atomic_write_json(STATE_FILE, stop_state)
        if SQLITE_STATE_STORE is not None:
            try:
                SQLITE_STATE_STORE.set_runtime_state("mesh_gateway", "state", stop_state)
            except Exception as sq_exc:
                _MESH_LOGGER.warning("Failed persisting mesh_gateway STOPPED state: %s", sq_exc)
        try:
            if os.path.exists(PID_FILE):
                with open(PID_FILE, "r", encoding="utf-8") as pf:
                    stored_pid = pf.read().strip()
                if stored_pid == str(pid):
                    os.remove(PID_FILE)
        except OSError:
            pass


if __name__ == "__main__":
    p_arg = DEFAULT_PORT
    for arg in sys.argv[1:]:
        if arg.isdigit():
            p_arg = int(arg)
    run_gateway(p_arg)
