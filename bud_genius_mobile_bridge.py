"""
Bud_Genius 2.0 - Android Pocket Node & Mobile Bridge Gateway Subsystem (JRV-07)
Provides mobile browser PWA connectivity (with optional HTTPS/TLS Secure Context for Android Chrome),
Web Speech voice reasoning, camera scanner streaming, remote Hard-Rail emergency kill switch,
and LAN pairing for Android devices.
"""

from __future__ import annotations

import asyncio
import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import hmac
import ipaddress
import json
import os
import secrets
import shutil
import socket
from socketserver import ThreadingMixIn
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlsplit

_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

# Fail-closed security, Hard-Rail, and A2A protocol imports (zero fail-open stubs)
from Bud_Genius_Engine.a2a_protocol import A2ATaskRouter, build_agent_card
from Bud_Genius_Engine.hard_rail_kernel import RESILIENT_GOVERNANCE
from Bud_Genius_Engine.runtime_security_shields import (
    GatewayAuthRateLimiter,
    enforce_owner_only_file_permissions,
    get_budgenius_logger,
    read_bounded_http_body,
    resolve_budgenius_appdata_root,
    scrub_sensitive_egress,
    validate_host_header,
)
from Bud_Genius_Engine.untrusted_ingress_guard import normalize_untrusted_text

_MOBILE_LOGGER = get_budgenius_logger("mobile_bridge")

try:
    from Bud_Genius_Engine.adk_orchestrator import SQLITE_SESSION_SERVICE
except ImportError as _sess_err:
    _MOBILE_LOGGER.warning("SQLITE_SESSION_SERVICE unavailable: %s", _sess_err)
    SQLITE_SESSION_SERVICE = None  # type: ignore[assignment]

try:
    from Bud_Genius_Engine.core_context import TASK_HANDOVER
except ImportError as _th_err:
    _MOBILE_LOGGER.warning("TASK_HANDOVER unavailable: %s", _th_err)
    TASK_HANDOVER = None  # type: ignore[assignment]

try:
    from Bud_Genius_Engine.sqlite_state_store import SQLITE_STATE_STORE
except ImportError as _sq_err:
    _MOBILE_LOGGER.warning("SQLITE_STATE_STORE unavailable: %s", _sq_err)
    SQLITE_STATE_STORE = None  # type: ignore[assignment]

from Bud_Genius_Engine.unified_ecosystem_sync import (
    read_standalone_mobile_drive_state,
    reconcile_pending_mobile_drive_updates,
    resolve_mobile_drive_sync_dirs,
    stage_standalone_mobile_drive_update,
)

_AUTH_RATE_LIMITER = GatewayAuthRateLimiter(max_failures=10, window_seconds=60.0)
TOKEN_FILE = os.path.join(resolve_budgenius_appdata_root(), "mobile_bridge.token")


def _load_or_create_mobile_token(token_file: Optional[str] = None) -> str:
    """Loads or atomically creates `<AppData>/BudGenius/mobile_bridge.token` with owner-only ACLs,
    honoring `BUD_MOBILE_TOKEN` environment override."""
    env_tok = os.environ.get("BUD_MOBILE_TOKEN", "").strip()
    if env_tok:
        return env_tok
    target_file = os.path.abspath(token_file or TOKEN_FILE)
    bud_dir = os.path.dirname(target_file)
    try:
        if os.path.isfile(target_file):
            with open(target_file, "r", encoding="utf-8") as tf:
                existing = tf.read().strip()
            if existing:
                try:
                    enforce_owner_only_file_permissions(target_file)
                except OSError:
                    pass
                return existing
        os.makedirs(bud_dir, exist_ok=True)
        tok = secrets.token_hex(24)
        fd, tmp_p = tempfile.mkstemp(dir=bud_dir, prefix=".mob_tok_", suffix=".tmp")
        try:
            if os.name != "nt":
                os.chmod(tmp_p, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as tf:
                tf.write(tok)
                tf.flush()
                os.fsync(tf.fileno())
            os.replace(tmp_p, target_file)
        finally:
            if os.path.exists(tmp_p):
                try:
                    os.remove(tmp_p)
                except OSError:
                    pass
        enforce_owner_only_file_permissions(target_file)
        return tok
    except OSError as exc:
        _MOBILE_LOGGER.error("Failed persisting mobile bridge token at %s: %s", target_file, exc)
        return secrets.token_hex(24)


def _active_mobile_token() -> str:
    env_tok = os.environ.get("BUD_MOBILE_TOKEN", "").strip()
    return env_tok if env_tok else _TOKEN


_TOKEN = _load_or_create_mobile_token()
_PORT = 8765
_BIND_HOST = "127.0.0.1"
_RUNNING = False
_TLS_ACTIVE = False
_SERVER_INSTANCE: Optional[HTTPServer] = None
_SERVER_THREAD: Optional[threading.Thread] = None
_LOCK = threading.Lock()
_MOBILE_ENGINE_LOCK = threading.Lock()
_MOBILE_EXEC_LOCK = threading.RLock()
_MOBILE_HALTED = threading.Event()
_SHARED_MOBILE_NODE: Optional[Any] = None


def _get_lan_ip() -> str:
    """Discovers the local LAN IP address of this machine."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def _resolve_mobile_bind_host(explicit_host: Optional[str] = None, lan_ip_override: Optional[str] = None) -> str:
    """Resolves the scoped Mobile Bridge bind interface (`BUD_MOBILE_BIND_HOST` -> RFC-1918 private LAN IP -> `127.0.0.1`),
    never defaulting to wildcard `0.0.0.0`."""
    raw_override = (explicit_host if explicit_host is not None else os.environ.get("BUD_MOBILE_BIND_HOST", "")).strip()
    if raw_override:
        return raw_override
    cand = (lan_ip_override if lan_ip_override is not None else _get_lan_ip()).strip()
    try:
        ip_obj = ipaddress.ip_address(cand)
        if ip_obj.is_private and not ip_obj.is_loopback and not ip_obj.is_link_local and not ip_obj.is_unspecified:
            return str(ip_obj)
    except ValueError:
        pass
    return "127.0.0.1"


def ensure_self_signed_mobile_tls_cert(lan_ip: Optional[str] = None) -> Optional[Tuple[str, str]]:
    """Generates or reuses a local SAN self-signed TLS certificate (`localhost`, `127.0.0.1`, LAN IP)
    using `cryptography` or `openssl` so Android Chrome unlocks Secure Context (`getUserMedia` / Web Speech)."""
    tls_dir = os.path.join(resolve_budgenius_appdata_root(), "tls")
    cert_path = os.path.join(tls_dir, "mobile_bridge_cert.pem")
    key_path = os.path.join(tls_dir, "mobile_bridge_key.pem")
    if os.path.isfile(cert_path) and os.path.isfile(key_path):
        return cert_path, key_path

    os.makedirs(tls_dir, exist_ok=True)
    host_ip = lan_ip or _get_lan_ip()

    # Path 1: Pure-Python `cryptography` X.509 generator if installed
    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID

        priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Bud_Genius Pocket Node"),
            x509.NameAttribute(NameOID.COMMON_NAME, host_ip),
        ])
        san_entries = [
            x509.DNSName("localhost"),
            x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
        ]
        try:
            ip_obj = ipaddress.ip_address(host_ip)
            if ip_obj != ipaddress.ip_address("127.0.0.1"):
                san_entries.append(x509.IPAddress(ip_obj))
        except ValueError:
            pass

        now_utc = datetime.datetime.now(datetime.timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(priv_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now_utc - datetime.timedelta(minutes=5))
            .not_valid_after(now_utc + datetime.timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
            .sign(priv_key, hashes.SHA256())
        )
        with open(key_path, "wb") as kf:
            kf.write(
                priv_key.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.TraditionalOpenSSL,
                    encryption_algorithm=serialization.NoEncryption(),
                )
            )
        enforce_owner_only_file_permissions(key_path)
        with open(cert_path, "wb") as cf:
            cf.write(cert.public_bytes(serialization.Encoding.PEM))
        return cert_path, key_path
    except ImportError:
        pass
    except Exception as crypto_err:
        _MOBILE_LOGGER.warning("cryptography self-signed cert generation failed: %s", crypto_err)

    # Path 2: `openssl` CLI fallback if installed on PATH
    openssl_bin = shutil.which("openssl")
    if openssl_bin:
        san_str = f"DNS:localhost,IP:127.0.0.1,IP:{host_ip}" if host_ip != "127.0.0.1" else "DNS:localhost,IP:127.0.0.1"
        kw: Dict[str, Any] = {"capture_output": True, "text": True, "timeout": 10}
        if sys.platform.startswith("win"):
            kw["creationflags"] = 0x08000000
        try:
            proc = subprocess.run(
                [
                    openssl_bin, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                    "-keyout", key_path, "-out", cert_path, "-days", "365",
                    "-subj", f"/O=Bud_Genius/CN={host_ip}",
                    "-addext", f"subjectAltName={san_str}",
                ],
                **kw,
            )
            if proc.returncode == 0 and os.path.isfile(cert_path) and os.path.isfile(key_path):
                enforce_owner_only_file_permissions(key_path)
                return cert_path, key_path
        except Exception as ossl_err:
            _MOBILE_LOGGER.warning("openssl self-signed cert generation failed: %s", ossl_err)

    return None


def _resolve_tls_credentials(enable_tls: Optional[bool] = None) -> Optional[Tuple[str, str]]:
    cert_env = os.environ.get("BUD_MOBILE_TLS_CERT", "").strip()
    key_env = os.environ.get("BUD_MOBILE_TLS_KEY", "").strip()
    if cert_env and key_env and os.path.isfile(cert_env) and os.path.isfile(key_env):
        return cert_env, key_env

    raw_tls_env = os.environ.get("BUD_MOBILE_ENABLE_TLS", "").strip().lower()
    want_tls = enable_tls if enable_tls is not None else (raw_tls_env not in ("0", "false", "no", "off"))
    if want_tls:
        return ensure_self_signed_mobile_tls_cert(_get_lan_ip())
    return None


def _get_shared_mobile_node() -> Any:
    """Lazy-loads the ~600-line Light Brain only when an authorized mobile directive arrives."""
    global _SHARED_MOBILE_NODE
    with _MOBILE_ENGINE_LOCK:
        if _SHARED_MOBILE_NODE is None:
            from Bud_Genius_Engine.Bud_Genius_Engine import BudGenius
            _SHARED_MOBILE_NODE = BudGenius(
                account_context={"ingress_shard": "Shard_8", "source": "mobile_bridge", "untrusted_frame": True}
            )
        return _SHARED_MOBILE_NODE


def _build_mobile_agent_card() -> Dict[str, Any]:
    ip = _get_lan_ip()
    scheme = "https" if _TLS_ACTIVE else "http"
    return build_agent_card(
        name="Bud_Genius_Mobile_Pocket_Node",
        description="Android Pocket Node & Mobile Bridge A2A Gateway (Shard_8 DEF-03 sanitized ingress + Hard-Rail kill switch).",
        url=f"{scheme}://{ip}:{_PORT}",
        skills=[
            {
                "id": "execute_directive",
                "name": "Execute Sanitized Mobile Directive",
                "description": "Runs an autonomous Bud_Genius directive through DEF-03 Shard_8 sanitization and Hard-Rail Rules 4-6.",
            },
            {
                "id": "handover_status",
                "name": "Retrieve Task Handover Context",
                "description": "Returns the latest artifact & task handover digest for cross-device continuity.",
            },
            {
                "id": "standalone_drive_sync",
                "name": "Standalone Google Drive + Gemini Mobile Continuity",
                "description": "Stages or reconciles WAL-free JSON project/shard updates via Google Drive even when MK-PC was offline.",
            },
        ],
    )


build_mobile_agent_card = _build_mobile_agent_card


class StandaloneDriveMobileClient:
    """Offline-first mobile client (`E-14`) that operates against a Google Drive sync folder + Gemini API
    even when the local PC is powered off, staging atomic JSON envelopes for `E-15` startup catch-up."""

    def __init__(
        self,
        partition_dir: Optional[str] = None,
        device_id: str = "android_pocket_node",
        api_key: Optional[str] = None,
    ) -> None:
        self.partition_dir = partition_dir
        self.device_id = str(device_id or "android_pocket_node")
        self.api_key = api_key

    def get_state(self) -> Dict[str, Any]:
        return read_standalone_mobile_drive_state(partition_dir=self.partition_dir)

    def push_update(
        self,
        project_slug: str,
        status_summary: str,
        *,
        directive: str = "",
        shard_id: str = "SHARD-02",
        record_key: str = "",
        op_id: Optional[str] = None,
        version: Optional[int] = None,
        updated_epoch: Optional[float] = None,
        run_gemini: bool = False,
    ) -> Dict[str, Any]:
        return stage_standalone_mobile_drive_update(
            project_slug=project_slug,
            status_summary=status_summary,
            directive=directive,
            shard_id=shard_id,
            record_key=record_key,
            device_id=self.device_id,
            op_id=op_id,
            version=version,
            updated_epoch=updated_epoch,
            partition_dir=self.partition_dir,
            run_gemini=run_gemini,
            api_key=self.api_key,
        )

    def reconcile_to_local_pc(self, store: Optional[Any] = None) -> Dict[str, Any]:
        return reconcile_pending_mobile_drive_updates(partition_dir=self.partition_dir, store=store)


def _execute_serialized_mobile_directive(sanitized_directive: str) -> str:
    if _MOBILE_HALTED.is_set() or RESILIENT_GOVERNANCE.operational_tier >= 3:
        return (
            "🛑 **HARD-RAIL EMERGENCY HALT ACTIVE (TIER-3 SAFE GOVERNOR)**: "
            "Mobile directive execution is suspended following an emergency kill switch."
        )
    with _MOBILE_EXEC_LOCK:
        node = _get_shared_mobile_node()
        return str(asyncio.run(node.execute_directive(sanitized_directive)))


def _execute_mobile_a2a_task(text: str, skill_id: Optional[str], params: Dict[str, Any]) -> Dict[str, Any]:
    effective_skill = (skill_id or "").strip().lower()
    if effective_skill == "handover_status" and TASK_HANDOVER is not None:
        return {
            "text": TASK_HANDOVER.get_context_summary() or "No prior task handover recorded.",
            "data": {
                "last_directive": TASK_HANDOVER.last_directive,
                "last_tool": TASK_HANDOVER.last_tool,
                "artifacts": list(TASK_HANDOVER.last_artifacts),
            },
            "artifact_name": "handover_status",
        }

    norm = normalize_untrusted_text(text or "")
    sanitized = "".join(ch for ch in norm.strip() if ch == "\n" or ch == "\t" or ord(ch) >= 32)[:4000]
    if not sanitized:
        return {"text": "No directive provided."}

    reply = _execute_serialized_mobile_directive(sanitized)
    safe_reply, _ = scrub_sensitive_egress(reply)
    if SQLITE_SESSION_SERVICE is not None:
        try:
            SQLITE_SESSION_SERVICE.append_event(
                session_id="mobile_pocket_node_shard8",
                author="mobile_bridge",
                event_type="a2a_directive",
                payload={"directive": sanitized[:240], "reply_excerpt": safe_reply[:300]},
            )
        except Exception as sess_exc:
            _MOBILE_LOGGER.warning("Failed logging mobile A2A session event: %s", sess_exc)
    if SQLITE_STATE_STORE is not None:
        try:
            SQLITE_STATE_STORE.set_runtime_state("mobile_bridge", "last_directive", {
                "directive": sanitized[:240],
                "executed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "pid": os.getpid(),
                "channel": "a2a",
            })
        except Exception as sq_exc:
            _MOBILE_LOGGER.warning("Failed persisting mobile runtime_state: %s", sq_exc)
    return {"text": safe_reply, "artifact_name": "mobile_directive_reply"}


_MOBILE_A2A_ROUTER = A2ATaskRouter(
    card_builder=_build_mobile_agent_card,
    task_executor=_execute_mobile_a2a_task,
)


_PWA_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>Bud_Genius JARVIS Pocket Node</title>
  <link rel="manifest" href="/manifest.json">
  <meta name="theme-color" content="#00F0FF">
  <style>
    :root {
      --bg: #0B0D13;
      --card: #151926;
      --border: #23293D;
      --accent: #00F0FF;
      --accent-hover: #38BDF8;
      --danger: #EF4444;
      --success: #10B981;
      --text: #F8FAFC;
      --muted: #94A3B8;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { background-color: var(--bg); color: var(--text); padding: 16px; min-height: 100vh; display: flex; flex-direction: column; gap: 14px; }
    header { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 16px; display: flex; justify-content: space-between; align-items: center; }
    header h1 { font-size: 1.1rem; color: var(--accent); font-weight: 700; }
    .status-badge { background: rgba(16, 185, 129, 0.15); color: var(--success); font-size: 0.75rem; padding: 4px 10px; border-radius: 999px; font-weight: 600; border: 1px solid var(--success); }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 16px; display: flex; flex-direction: column; gap: 10px; }
    .card h2 { font-size: 0.9rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
    button { background: var(--accent); color: #0A0B10; border: none; padding: 12px 18px; border-radius: 10px; font-weight: 700; font-size: 0.95rem; cursor: pointer; transition: 0.15s; display: flex; align-items: center; justify-content: center; gap: 8px; }
    button:active { transform: scale(0.98); }
    button.danger { background: var(--danger); color: white; }
    button.secondary { background: #1E293B; color: var(--text); border: 1px solid var(--border); }
    textarea, input[type="text"] { width: 100%; background: #07080C; border: 1px solid var(--border); border-radius: 8px; color: var(--text); padding: 10px; font-size: 0.95rem; resize: vertical; }
    #camera-preview { width: 100%; border-radius: 8px; background: #000; max-height: 220px; object-fit: cover; display: none; }
    #log-box { background: #07080C; border: 1px solid var(--border); border-radius: 8px; padding: 10px; font-family: monospace; font-size: 0.8rem; color: #93C5FD; min-height: 120px; max-height: 200px; overflow-y: auto; white-space: pre-wrap; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>⚡ Bud_Genius 2.0</h1>
      <span style="font-size:0.75rem; color:var(--muted);">J.A.R.V.I.S. Pocket Node Gateway</span>
    </div>
    <span class="status-badge" id="net-status">ONLINE</span>
  </header>

  <div class="card">
    <h2>Voice Studio & Push-to-Talk</h2>
    <button id="btn-mic" onclick="toggleVoice()">🎙️ Push-to-Talk (Hold / Tap)</button>
    <label style="display:flex;align-items:center;gap:8px;font-size:0.85rem;color:var(--muted);cursor:pointer;">
      <input type="checkbox" id="chk-tts" checked style="width:auto;"> Auto-Speak Replies
    </label>
    <div id="voice-transcript" style="font-size:0.85rem; color:var(--accent); min-height:20px;"></div>
  </div>

  <div class="card">
    <h2>Autonomous Directive Console</h2>
    <input type="text" id="cmd-input" placeholder="Enter directive (e.g. /skills, Check system info)..." onkeydown="if(event.key==='Enter') sendCommand()">
    <button onclick="sendCommand()">🚀 Send Directive</button>
  </div>

  <div class="card">
    <h2>Visual Camera Scanner</h2>
    <video id="camera-preview" autoplay playsinline></video>
    <button class="secondary" onclick="toggleCamera()" id="btn-camera">📷 Activate Scanner</button>
  </div>

  <div class="card">
    <h2>Hard-Rail Emergency Controls</h2>
    <button class="danger" onclick="triggerEmergencyKill()">🛑 EMERGENCY HARD-RAIL KILL SWITCH</button>
  </div>

  <div class="card">
    <h2>Live Output & Telemetry</h2>
    <div id="log-box">✦ Bud_Genius Pocket Node connected to MK-PC. Ready.</div>
  </div>

  <script>
    const hashParams = new URLSearchParams((window.location.hash || '').replace(/^#/, ''));
    const token = hashParams.get('token') || sessionStorage.getItem('bud_bridge_token') || '';
    if (token) {
      try {
        sessionStorage.setItem('bud_bridge_token', token);
        if (window.location.hash || window.location.search) {
          window.history.replaceState(null, '', window.location.pathname);
        }
      } catch (e) {}
    }
    function log(msg) {
      const box = document.getElementById('log-box');
      box.textContent += '\\n[' + new Date().toLocaleTimeString() + '] ' + msg;
      box.scrollTop = box.scrollHeight;
    }

    function speakReply(text) {
      const chk = document.getElementById('chk-tts');
      if (!chk || !chk.checked || !('speechSynthesis' in window) || !text) return;
      try {
        window.speechSynthesis.cancel();
        const clean = String(text).replace(/[*#`]/g, '').slice(0, 800);
        const utter = new SpeechSynthesisUtterance(clean);
        utter.rate = 1.05;
        window.speechSynthesis.speak(utter);
      } catch (e) {}
    }

    async function sendCommand() {
      const inp = document.getElementById('cmd-input');
      const val = inp.value.trim();
      if (!val) return;
      log('SENDING: ' + val);
      inp.value = '';
      try {
        const res = await fetch('/api/command', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + token
          },
          body: JSON.stringify({ directive: val })
        });
        const data = await res.json();
        const reply = data.result || data.error || JSON.stringify(data);
        log('REPLY: ' + reply);
        if (res.ok && data.result) speakReply(data.result);
      } catch (err) {
        log('ERROR: ' + err.message);
      }
    }

    async function triggerEmergencyKill() {
      if (!confirm('TRIGGER HARD-RAIL KILL SWITCH? This halts autonomous execution on MK-PC immediately.')) return;
      try {
        const res = await fetch('/api/kill', {
          method: 'POST',
          headers: { 'Authorization': 'Bearer ' + token }
        });
        const data = await res.json();
        log('HALT CONFIRMED: ' + JSON.stringify(data));
        alert('EMERGENCY KILL DISPATCHED.');
      } catch (err) {
        log('KILL ERROR: ' + err.message);
      }
    }

    let recognizing = false;
    let recognition = null;
    if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
      const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
      recognition = new Speech();
      recognition.continuous = false;
      recognition.interimResults = true;
      recognition.onstart = () => { recognizing = true; document.getElementById('btn-mic').textContent = '🔴 Listening...'; };
      recognition.onend = () => { recognizing = false; document.getElementById('btn-mic').textContent = '🎙️ Push-to-Talk (Hold / Tap)'; };
      recognition.onresult = (evt) => {
        let transcript = '';
        for (let i = evt.resultIndex; i < evt.results.length; ++i) {
          transcript += evt.results[i][0].transcript;
        }
        document.getElementById('voice-transcript').textContent = transcript;
        if (evt.results[evt.results.length - 1].isFinal) {
          document.getElementById('cmd-input').value = transcript;
          sendCommand();
        }
      };
    }

    function toggleVoice() {
      if ('speechSynthesis' in window) window.speechSynthesis.cancel();
      if (!recognition) { alert('SpeechRecognition API not supported on this browser.'); return; }
      if (recognizing) { recognition.stop(); } else { recognition.start(); }
    }

    let cameraStream = null;
    async function toggleCamera() {
      const video = document.getElementById('camera-preview');
      const btn = document.getElementById('btn-camera');
      if (cameraStream) {
        cameraStream.getTracks().forEach(t => t.stop());
        cameraStream = null;
        video.style.display = 'none';
        btn.textContent = '📷 Activate Scanner';
        log('Camera scanner deactivated.');
      } else {
        try {
          cameraStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
          video.srcObject = cameraStream;
          video.style.display = 'block';
          btn.textContent = '⏹️ Deactivate Scanner';
          log('Camera scanner online.');
        } catch (e) {
          log('Camera access denied or unavailable: ' + e.message);
        }
      }
    }
  </script>
</body>
</html>
"""

_PWA_MANIFEST = {
    "name": "Bud_Genius 2.0 JARVIS Pocket Node",
    "short_name": "BudGenius",
    "start_url": "/",
    "display": "standalone",
    "background_color": "#0B0D13",
    "theme_color": "#00F0FF",
    "description": "Android Pocket Node & Mobile Bridge Gateway for Bud_Genius 2.0",
}


class _ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _MobileBridgeHandler(BaseHTTPRequestHandler):
    _MAX_BODY_BYTES = 1_048_576

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, code: int, payload: Any) -> None:
        raw = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _verify_auth(self, allow_loopback: bool = False) -> bool:
        """Validates exact Authorization: Bearer header via constant-time match (query-string tokens rejected)."""
        auth_hdr = self.headers.get("Authorization", "")
        if auth_hdr.startswith("Bearer "):
            candidate = auth_hdr[7:].strip()
            expected = _active_mobile_token()
            return bool(candidate) and hmac.compare_digest(candidate, expected)

        client_ip = self.client_address[0] if self.client_address else ""
        if allow_loopback and client_ip in ("127.0.0.1", "::1", "localhost"):
            return True
        return False

    def do_GET(self) -> None:
        if not validate_host_header(self.headers.get("Host"), extra_allowed_hosts={_get_lan_ip()}):
            self._send_json(403, {"error": "SEC-04 Forbidden Host header (DNS-rebinding protection)"})
            return
        client_ip = self.client_address[0] if self.client_address else "unknown"
        clean_path = urlsplit(self.path).path
        if clean_path in ("/.well-known/agent-card.json", "/.well-known/agent.json"):
            self._send_json(200, _build_mobile_agent_card())
            return
        if _AUTH_RATE_LIMITER.is_rate_limited(client_ip):
            self._send_json(429, {"error": "SEC-04 Too many failed authentication attempts"})
            return
        if clean_path in ("/", "/index.html"):
            if not self._verify_auth(allow_loopback=True):
                _AUTH_RATE_LIMITER.record_failure(client_ip)
                self._send_json(401, {"error": "Unauthorized"})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(_PWA_HTML.encode("utf-8"))
        elif clean_path == "/manifest.json":
            if not self._verify_auth(allow_loopback=True):
                _AUTH_RATE_LIMITER.record_failure(client_ip)
                self._send_json(401, {"error": "Unauthorized"})
                return
            self._send_json(200, _PWA_MANIFEST)
        elif clean_path == "/api/status":
            if not self._verify_auth(allow_loopback=False):
                _AUTH_RATE_LIMITER.record_failure(client_ip)
                self._send_json(401, {"error": "Unauthorized"})
                return
            self._send_json(200, get_mobile_bridge_status())
        elif clean_path == "/api/handover":
            if not self._verify_auth(allow_loopback=False):
                _AUTH_RATE_LIMITER.record_failure(client_ip)
                self._send_json(401, {"error": "Unauthorized"})
                return
            try:
                th = TASK_HANDOVER
                if th is None:
                    from Bud_Genius_Engine.core_context import TASK_HANDOVER as th
                self._send_json(200, {
                    "status": "ok",
                    "handover": {
                        "last_directive": th.last_directive,
                        "last_tool": th.last_tool,
                        "artifacts": list(th.last_artifacts),
                        "history_count": len(th.handover_history),
                        "summary": th.get_context_summary(),
                    },
                })
            except Exception as exc:
                _MOBILE_LOGGER.exception("Mobile /api/handover error")
                self._send_json(500, {"error": scrub_sensitive_egress(str(exc))[0]})
        elif clean_path == "/api/drive_sync":
            if not self._verify_auth(allow_loopback=False):
                _AUTH_RATE_LIMITER.record_failure(client_ip)
                self._send_json(401, {"error": "Unauthorized"})
                return
            self._send_json(200, read_standalone_mobile_drive_state())
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self) -> None:
        allowed_lan_hosts = {_get_lan_ip()}
        if not validate_host_header(self.headers.get("Host"), extra_allowed_hosts=allowed_lan_hosts):
            self._send_json(403, {"error": "SEC-04 Forbidden Host header (DNS-rebinding protection)"})
            return
        raw_origin = (self.headers.get("Origin") or "").strip()
        if raw_origin:
            parsed_origin = urlsplit(raw_origin)
            origin_netloc = (parsed_origin.netloc or "").strip()
            if (
                parsed_origin.scheme.lower() not in ("http", "https")
                or not origin_netloc
                or not validate_host_header(origin_netloc, extra_allowed_hosts=allowed_lan_hosts)
            ):
                self._send_json(403, {"error": "SEC-04 Forbidden Cross-Origin POST request (CSRF protection)"})
                return
        client_ip = self.client_address[0] if self.client_address else "unknown"
        if _AUTH_RATE_LIMITER.is_rate_limited(client_ip):
            self._send_json(429, {"error": "SEC-04 Too many failed authentication attempts"})
            return
        if not self._verify_auth(allow_loopback=False):
            _AUTH_RATE_LIMITER.record_failure(client_ip)
            self._send_json(401, {"error": "Unauthorized"})
            return

        clean_path = urlsplit(self.path).path
        raw_body, body_err = read_bounded_http_body(
            self.headers,
            self.rfile,
            max_bytes=self._MAX_BODY_BYTES,
        )
        if body_err is not None:
            self._send_json(body_err[0], {"error": body_err[1]})
            return

        try:
            payload = json.loads((raw_body or b"{}").decode("utf-8")) if raw_body else {}
            if not isinstance(payload, dict):
                payload = {}
        except json.JSONDecodeError:
            self._send_json(400, {"error": "Invalid JSON body"})
            return

        if clean_path in ("/a2a", "/v1/a2a"):
            self._send_json(200, _MOBILE_A2A_ROUTER.handle_jsonrpc(payload))
            return

        if clean_path == "/api/command":
            raw_directive = normalize_untrusted_text(str(payload.get("directive", "") or "")).strip()
            sanitized_directive = "".join(ch for ch in raw_directive if ch == "\n" or ch == "\t" or ord(ch) >= 32)[:4000]
            result = "No directive provided."
            if sanitized_directive:
                try:
                    verdict = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails(sanitized_directive)
                    if not verdict.get("allowed", False):
                        self._send_json(403, {
                            "status": verdict.get("status", "HARD_RAIL_BLOCKED"),
                            "result": verdict.get("response", verdict.get("message", "Directive halted by Hard-Rail pre-execution gate.")),
                        })
                        return
                    raw_res = _execute_serialized_mobile_directive(sanitized_directive)
                    result, _ = scrub_sensitive_egress(raw_res)
                    if SQLITE_STATE_STORE is not None:
                        SQLITE_STATE_STORE.set_runtime_state("mobile_bridge", "last_directive", {
                            "directive": sanitized_directive[:240],
                            "executed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                            "pid": os.getpid(),
                        })
                except Exception as exc:
                    _MOBILE_LOGGER.exception("Mobile /api/command execution error")
                    result = f"Error executing directive: {scrub_sensitive_egress(str(exc))[0]}"
            self._send_json(200, {"status": "ok", "result": result})

        elif clean_path == "/api/drive_sync":
            act = str(payload.get("action") or "reconcile").strip().lower()
            if act == "stage":
                res = stage_standalone_mobile_drive_update(
                    project_slug=str(payload.get("project_slug") or "default_project"),
                    status_summary=str(payload.get("status_summary") or ""),
                    directive=str(payload.get("directive") or ""),
                    shard_id=str(payload.get("shard_id") or "SHARD-02"),
                    record_key=str(payload.get("record_key") or ""),
                    device_id=str(payload.get("device_id") or "android_pocket_node"),
                    run_gemini=bool(payload.get("run_gemini", False)),
                )
                code = 403 if res.get("blocked") else (200 if res.get("staged") else 400)
                self._send_json(code, res)
            else:
                self._send_json(200, reconcile_pending_mobile_drive_updates())

        elif clean_path == "/api/kill":
            # 1. Immediately halt mobile execution & step RESILIENT_GOVERNANCE down to Tier-3 Deterministic Safe-State Governor
            _MOBILE_HALTED.set()
            tier_step = RESILIENT_GOVERNANCE.step_down_tier(
                3, "Emergency Hard-Rail Kill Switch triggered via Mobile Pocket Node"
            )

            # 2. Stage out-of-band kill signals across all background daemons and gateways
            bud_dir = resolve_budgenius_appdata_root()
            kill_stamp = f"REMOTE_KILL_SIGNAL_BY_MOBILE_NODE_{int(time.time())}"
            staged = []
            try:
                os.makedirs(bud_dir, exist_ok=True)
                for sig_name in ("daemon_stop.signal", "mesh_gateway_stop.signal", "comms_daemon_stop.signal"):
                    sig_path = os.path.join(bud_dir, sig_name)
                    with open(sig_path, "w", encoding="utf-8") as f:
                        f.write(kill_stamp)
                    staged.append(sig_name)
            except OSError as sig_err:
                _MOBILE_LOGGER.error("Failed writing mobile kill-switch signal files: %s", sig_err)

            self._send_json(200, {
                "status": "HALTED",
                "message": "Emergency kill signals staged across all background daemons and governance stepped down to Tier 3.",
                "hard_rail_tier": tier_step.get("tier_label", "Tier 3: Deterministic Safe-State Governor"),
                "signals": staged,
            })

        else:
            self.send_response(404)
            self.end_headers()


def get_mobile_bridge_status() -> Dict[str, Any]:
    """Returns the current real-time operational state of the Mobile Bridge server + standalone Drive mode."""
    ip = _get_lan_ip()
    bind_host = _BIND_HOST if _RUNNING else _resolve_mobile_bind_host()
    tok = _active_mobile_token()
    scheme = "https" if _TLS_ACTIVE else "http"
    pairing_url = f"{scheme}://{ip}:{_PORT}/#token={tok}"
    drive_dirs = resolve_mobile_drive_sync_dirs(create_if_missing=False)
    return {
        "running": _RUNNING,
        "tls_enabled": _TLS_ACTIVE,
        "scheme": scheme,
        "ip": ip,
        "bind_host": bind_host,
        "port": _PORT,
        "pairing_url": pairing_url,
        "token": tok,
        "token_file": TOKEN_FILE,
        "status": "RUNNING" if _RUNNING else "STANDBY",
        "standalone_drive_mode_ready": bool(drive_dirs and os.path.isdir(drive_dirs["partition_dir"])),
        "standalone_drive_partition": drive_dirs["partition_dir"] if drive_dirs else "",
    }


def start_mobile_bridge(
    port: int = 8765,
    background: bool = True,
    enable_tls: Optional[bool] = None,
    bind_host: Optional[str] = None,
) -> Dict[str, Any]:
    """Starts the Android Pocket Node Gateway server on the scoped LAN/loopback interface (with optional HTTPS/TLS)."""
    global _SERVER_INSTANCE, _SERVER_THREAD, _RUNNING, _PORT, _TLS_ACTIVE, _BIND_HOST, _TOKEN
    with _LOCK:
        _TOKEN = _load_or_create_mobile_token()
        _PORT = port
        if _RUNNING and _SERVER_INSTANCE is not None:
            return get_mobile_bridge_status()

        _MOBILE_HALTED.clear()
        resolved_bind = _resolve_mobile_bind_host(explicit_host=bind_host)
        try:
            try:
                server = _ThreadedHTTPServer((resolved_bind, port), _MobileBridgeHandler)
            except OSError:
                if bind_host is None and not os.environ.get("BUD_MOBILE_BIND_HOST", "").strip() and resolved_bind != "127.0.0.1":
                    server = _ThreadedHTTPServer(("127.0.0.1", port), _MobileBridgeHandler)
                else:
                    raise
            _BIND_HOST = str(server.server_address[0])
            _PORT = int(server.server_address[1])
            tls_creds = _resolve_tls_credentials(enable_tls=enable_tls)
            if tls_creds is not None:
                cert_file, key_file = tls_creds
                ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                ssl_ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                ssl_ctx.load_cert_chain(certfile=cert_file, keyfile=key_file)
                server.socket = ssl_ctx.wrap_socket(server.socket, server_side=True)
                _TLS_ACTIVE = True
            else:
                _TLS_ACTIVE = False

            _SERVER_INSTANCE = server
            _RUNNING = True

            if background:
                t = threading.Thread(target=server.serve_forever, daemon=True, name="BudGeniusMobileBridge")
                _SERVER_THREAD = t
                t.start()
            else:
                server.serve_forever()

            st = get_mobile_bridge_status()
            st["status"] = "STARTED"
            if SQLITE_STATE_STORE is not None:
                try:
                    SQLITE_STATE_STORE.set_runtime_state("mobile_bridge", "state", {
                        "status": "STARTED",
                        "tls_enabled": _TLS_ACTIVE,
                        "ip": st["ip"],
                        "port": _PORT,
                        "pid": os.getpid(),
                        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    })
                except Exception as sq_exc:
                    _MOBILE_LOGGER.warning("Failed persisting mobile_bridge start state: %s", sq_exc)
            return st
        except Exception as exc:
            _MOBILE_LOGGER.exception("Failed starting mobile bridge on port %s", port)
            _RUNNING = False
            _TLS_ACTIVE = False
            ip = _get_lan_ip()
            return {
                "running": False,
                "tls_enabled": False,
                "scheme": "http",
                "status": f"ERROR: {exc}",
                "ip": ip,
                "bind_host": resolved_bind,
                "port": port,
                "pairing_url": f"http://{ip}:{port}/",
                "token": _active_mobile_token(),
            }


def stop_mobile_bridge() -> Dict[str, Any]:
    """Gracefully shuts down the Mobile Bridge Gateway server."""
    global _SERVER_INSTANCE, _SERVER_THREAD, _RUNNING, _TLS_ACTIVE
    with _LOCK:
        if not _RUNNING or _SERVER_INSTANCE is None:
            return {"status": "STANDBY", "running": False}

        try:
            _SERVER_INSTANCE.shutdown()
            _SERVER_INSTANCE.server_close()
        except Exception as exc:
            _MOBILE_LOGGER.warning("Error shutting down Mobile Bridge server: %s", exc)
        finally:
            _SERVER_INSTANCE = None
            _SERVER_THREAD = None
            _RUNNING = False
            _TLS_ACTIVE = False

        if SQLITE_STATE_STORE is not None:
            try:
                SQLITE_STATE_STORE.set_runtime_state("mobile_bridge", "state", {
                    "status": "STOPPED",
                    "pid": os.getpid(),
                    "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                })
            except Exception as sq_exc:
                _MOBILE_LOGGER.warning("Failed persisting mobile_bridge stop state: %s", sq_exc)
        return {"status": "STOPPED", "running": False}


__all__ = [
    "StandaloneDriveMobileClient",
    "_get_lan_ip",
    "build_mobile_agent_card",
    "ensure_self_signed_mobile_tls_cert",
    "get_mobile_bridge_status",
    "read_standalone_mobile_drive_state",
    "reconcile_pending_mobile_drive_updates",
    "resolve_mobile_drive_sync_dirs",
    "stage_standalone_mobile_drive_update",
    "start_mobile_bridge",
    "stop_mobile_bridge",
]


if __name__ == "__main__":
    print(f"Starting Bud_Genius Mobile Bridge Gateway on port {_PORT}...")
    start_mobile_bridge(port=_PORT, background=False)
