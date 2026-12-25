"""
Bud_Genius 2.0 — Instinct Companion Control Plane HTML & Fail-Closed WhatsApp Webhook Server
Companion module for `Bud_Genius_Engine/instinct_whatsapp_hardrail.py` (Consecutive Split 4).
"""

from __future__ import annotations

import hashlib
import hmac
import html
import http.server
import json
import os
import secrets
import socketserver
import time
import urllib.parse
from typing import Any, Callable, Dict, Sequence

try:
    from .atomic_io import atomic_read_json
    from .runtime_security_shields import (
        GatewayAuthRateLimiter,
        enforce_owner_only_file_permissions,
        read_bounded_http_body,
        scrub_sensitive_egress,
        validate_host_header,
    )
    from .video_capabilities import _publish_canvas_artifact
except ImportError:
    from atomic_io import atomic_read_json  # type: ignore
    from runtime_security_shields import (  # type: ignore
        GatewayAuthRateLimiter,
        enforce_owner_only_file_permissions,
        read_bounded_http_body,
        scrub_sensitive_egress,
        validate_host_header,
    )
    from video_capabilities import _publish_canvas_artifact  # type: ignore

_WHATSAPP_RATE_LIMITER = GatewayAuthRateLimiter(max_failures=10, window_seconds=60.0)


def render_companion_control_plane_html_impl(
    *,
    def02_file_path: str,
    sip10_schema: Dict[str, Dict[str, Any]],
    read_only_scopes: Sequence[str],
    sip10_shards: Any,
) -> str:
    """Renders the Thin Companion Control Plane (`Shard_4`) surfacing ALG-01/ALG-02 telemetry and SIP-10 shards."""
    approvals = atomic_read_json(def02_file_path, default=[])
    pending = [
        a
        for a in (approvals if isinstance(approvals, list) else [])
        if isinstance(a, dict) and a.get("status") == "PENDING_OPERATOR_APPROVAL"
    ]
    shard_rows = "".join(
        f"<tr><td><code>{html.escape(sid)}</code></td><td>{html.escape(m['name'])}</td>"
        f"<td><code>{html.escape(m['trust'])}</code></td><td><span class='ok'>{html.escape(m['status'])}</span></td></tr>"
        for sid, m in sip10_schema.items()
    )
    oauth_items = "".join(f"<li><code>{html.escape(sc)}</code> (Read-Only Default)</li>" for sc in read_only_scopes)
    page_html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Bud_Genius 2.0 Hard-Rail • Instinct Companion Control Plane</title>
<style>body{{margin:0;background:#FFFFFF;color:#0F172A;font-family:'Segoe UI',system-ui,sans-serif;padding:32px}}
.wrap{{max-width:1040px;margin:auto}} h1{{margin:0 0 8px;font-size:28px}} .sub{{color:#475569;margin-bottom:24px}}
.band{{background:#0F172A;color:#F8FAFC;border-radius:10px;padding:20px 24px;display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:28px}}
.metric .num{{font-size:24px;font-weight:700;color:#5EEAD4}} .metric .lbl{{font-size:12px;color:#CBD5E1}}
table{{width:100%;border-collapse:collapse;font-size:13px;margin-top:12px}} th{{text-align:left;border-bottom:2px solid #0F172A;padding:8px 6px}}
td{{border-bottom:1px solid #CBD5E1;padding:9px 6px}} .ok{{color:#0F766E;font-weight:600}}
code{{background:#F1F5F9;padding:2px 6px;border-radius:4px;font-size:12px}} ul{{line-height:1.8}}</style></head>
<body><div class="wrap"><h1>Bud_Genius 2.0 Hard-Rail — Instinct WhatsApp Companion Control Plane</h1>
<div class="sub">SIP-10 Sharded Spine (Shard_0..Shard_9) • Server-Side HMAC-SHA256 Provenance • Zero Default Model Training</div>
<div class="band">
  <div class="metric"><div class="num">50.0%</div><div class="lbl">ALG-01 Diagnostic Floor</div></div>
  <div class="metric"><div class="num">80.0%</div><div class="lbl">ALG-02 Safe-Halt Handoff</div></div>
  <div class="metric"><div class="num">{len(pending)}</div><div class="lbl">Pending DEF-02 Approvals</div></div>
  <div class="metric"><div class="num">0% Train</div><div class="lbl">Sovereign Data Posture</div></div>
</div>
<h2>SIP-10 Physical &amp; Logical Shard Registry</h2>
<table><thead><tr><th>Shard</th><th>Domain</th><th>Trust Boundary</th><th>State</th></tr></thead><tbody>{shard_rows}</tbody></table>
<h2>Default Least-Privilege OAuth Scopes (Read-Only)</h2><ul>{oauth_items}</ul>
</div></body></html>"""
    sip10_shards.record_entry(
        "Shard_4",
        "companion_control_plane_latest",
        {"rendered_at": time.strftime("%Y-%m-%d %H:%M:%S"), "pending_approvals": len(pending)},
    )
    return _publish_canvas_artifact("Bud_Genius Instinct Companion Control Plane", "html", page_html)


def resolve_whatsapp_verify_token_impl(local_shards_dir: str) -> str:
    """Resolves `BUD_WHATSAPP_VERIFY_TOKEN` if explicitly configured, or loads/creates a persistent
    random owner-only verify token at `%LOCALAPPDATA%\\BudGenius\\SIP10_Shards\\.whatsapp_verify.token`."""
    env_tok = os.environ.get("BUD_WHATSAPP_VERIFY_TOKEN", "").strip()
    if env_tok:
        return env_tok

    os.makedirs(local_shards_dir, exist_ok=True)
    token_path = os.path.join(local_shards_dir, ".whatsapp_verify.token")
    if os.path.isfile(token_path):
        try:
            with open(token_path, "r", encoding="utf-8") as tf:
                existing = tf.read().strip()
            if len(existing) >= 24:
                enforce_owner_only_file_permissions(token_path)
                return existing
        except OSError:
            pass

    generated = secrets.token_urlsafe(32)
    with open(token_path, "w", encoding="utf-8") as wf:
        wf.write(generated)
    enforce_owner_only_file_permissions(token_path)
    return generated


def build_whatsapp_webhook_server_impl(
    *,
    port: int,
    resolve_verify_token_fn: Callable[[], str],
    evaluate_tier_fn: Callable[..., Dict[str, Any]],
    sign_provenance_fn: Callable[[str, str, str], Dict[str, Any]],
) -> socketserver.TCPServer:
    """Builds a fail-closed, Host-guarded, rate-limited WhatsApp Hard-Rail HTTP server bound to 127.0.0.1."""
    resolve_verify_token_fn()

    class _WhatsAppHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _client_ip(self) -> str:
            return str((self.client_address or ("127.0.0.1", 0))[0])

        def _send_json(self, status_code: int, obj: Dict[str, Any]) -> None:
            raw_txt = json.dumps(obj, ensure_ascii=False)
            safe_txt, _ = scrub_sensitive_egress(raw_txt)
            body = safe_txt.encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _enforce_host_and_rate_limit(self) -> bool:
            if not validate_host_header(self.headers.get("Host")):
                self._send_json(403, {"error": "SEC-04 Forbidden Host header (DNS rebinding guard)"})
                return False
            if _WHATSAPP_RATE_LIMITER.is_rate_limited(self._client_ip()):
                self._send_json(429, {"error": "SEC-04 Rate limit exceeded due to repeated auth failures"})
                return False
            return True

        def do_GET(self) -> None:
            if not self._enforce_host_and_rate_limit():
                return
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/health":
                self._send_json(
                    200,
                    {
                        "status": "ONLINE",
                        "service": "Bud_Genius_Instinct_WhatsApp_HardRail",
                        "sip10_shards": 10,
                    },
                )
                return
            if parsed.path == "/webhook/whatsapp":
                active_verify_tok = resolve_verify_token_fn()
                qs = urllib.parse.parse_qs(parsed.query)
                mode = (qs.get("hub.mode") or [""])[0]
                tok = (qs.get("hub.verify_token") or [""])[0]
                challenge = (qs.get("hub.challenge") or [""])[0]
                if (
                    mode == "subscribe"
                    and bool(tok)
                    and hmac.compare_digest(tok.encode("utf-8"), active_verify_tok.encode("utf-8"))
                ):
                    chal_b = challenge.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(chal_b)))
                    self.end_headers()
                    self.wfile.write(chal_b)
                    return
                _WHATSAPP_RATE_LIMITER.record_failure(self._client_ip())
                self._send_json(403, {"error": "Webhook verification failed"})
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            if not self._enforce_host_and_rate_limit():
                return
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != "/webhook/whatsapp":
                self._send_json(404, {"error": "Not found"})
                return

            raw, body_err = read_bounded_http_body(self.headers, self.rfile, max_bytes=262144)
            if body_err is not None or raw is None:
                code, msg = body_err or (400, "Malformed HTTP body")
                self._send_json(code, {"error": msg})
                return

            client_ip = self._client_ip()
            app_secret = os.environ.get("BUD_WHATSAPP_APP_SECRET", "").strip()
            active_verify_tok = resolve_verify_token_fn()
            sig_hdr = (self.headers.get("X-Hub-Signature-256") or "").strip()
            auth_hdr = (self.headers.get("Authorization") or "").strip()

            hmac_authenticated = False
            if app_secret and sig_hdr:
                exp_sig = "sha256=" + hmac.new(app_secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
                hmac_authenticated = hmac.compare_digest(sig_hdr.encode("utf-8"), exp_sig.encode("utf-8"))

            bearer_authenticated = False
            is_loopback = client_ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")
            if is_loopback and auth_hdr.lower().startswith("bearer "):
                supplied_tok = auth_hdr[7:].strip()
                if supplied_tok:
                    bearer_authenticated = hmac.compare_digest(
                        supplied_tok.encode("utf-8"),
                        active_verify_tok.encode("utf-8"),
                    )

            if not (hmac_authenticated or bearer_authenticated):
                _WHATSAPP_RATE_LIMITER.record_failure(client_ip)
                self._send_json(
                    401,
                    {"error": "Unauthorized: valid X-Hub-Signature-256 HMAC or loopback Bearer token required"},
                )
                return

            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    payload = {}
            except Exception:
                payload = {}
            msg_text = str(payload.get("text") or payload.get("body") or "")
            verdict = evaluate_tier_fn(msg_text, client_payload=payload, source_channel="whatsapp")
            resp_obj = {
                "verdict": verdict,
                "server_provenance": sign_provenance_fn(
                    "whatsapp_webhook",
                    "meta_cloud_api" if hmac_authenticated else "loopback_bearer",
                    hashlib.sha256(raw).hexdigest()[:16],
                ),
            }
            self._send_json(200 if verdict.get("allowed") or verdict.get("tier") == 2 else 403, resp_obj)

    class _ReusableTCP(socketserver.TCPServer):
        allow_reuse_address = True

    return _ReusableTCP(("127.0.0.1", int(port)), _WhatsAppHandler)
