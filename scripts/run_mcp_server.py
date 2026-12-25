#!/usr/bin/env python3
"""
Bud_Genius 2.0 — Native Stdlib JSON-RPC 2.0 Stdio MCP Server (`scripts/run_mcp_server.py`)
Wraps `MCP_BRIDGE.handle_mcp_jsonrpc` over stdio (supporting both newline-delimited JSON
and `Content-Length` framed JSON-RPC 2.0 transports) with mandatory:
  - Hard-Rail Rules 4–6 & SEC-02 pre-execution tool screening
  - SEC-05 DLP egress scrubbing (`scrub_sensitive_egress` / `scrub_sensitive_structure`)
  - DEF-03 `<UNTRUSTED_DATA_PAYLOAD ... executable="false">` output framing on `tools/call`
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
from typing import Any, BinaryIO, Dict, Optional, Tuple

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_WS_ROOT = os.path.dirname(_SCRIPT_DIR)
if _WS_ROOT not in sys.path:
    sys.path.insert(0, _WS_ROOT)

from Bud_Genius_Engine.mcp_bridge import MCP_BRIDGE
from Bud_Genius_Engine.runtime_security_shields import (
    get_budgenius_logger,
    scrub_sensitive_egress,
    scrub_sensitive_structure,
)
from Bud_Genius_Engine.untrusted_ingress_guard import frame_untrusted_payload

_MCP_STDIO_LOGGER = get_budgenius_logger("mcp_stdio_server")
_MAX_STDIO_MESSAGE_BYTES = 8 * 1024 * 1024


def ensure_mcp_bridge_hydrated() -> int:
    """Hydrates all 102 lazy tool descriptors at 0ms plugin import cost if not yet loaded."""
    tools = MCP_BRIDGE.list_mcp_tools()
    if len(tools) < 80:
        MCP_BRIDGE.load_lazy_manifest_with_assimilated()
        tools = MCP_BRIDGE.list_mcp_tools()
    return len(tools)


def _harden_tools_call_result(tool_name: str, result_obj: Dict[str, Any]) -> Dict[str, Any]:
    """Enforces SEC-05 egress DLP scrubbing and DEF-03 untrusted data framing on every `tools/call` output."""
    content_list = result_obj.get("content")
    if not isinstance(content_list, list):
        return scrub_sensitive_structure(result_obj)

    hardened_items = []
    for item in content_list:
        if isinstance(item, dict) and item.get("type") == "text":
            raw_txt = str(item.get("text") or "")
            scrubbed_txt, _ = scrub_sensitive_egress(raw_txt)
            if "<UNTRUSTED_DATA_PAYLOAD " not in scrubbed_txt:
                framed_txt = frame_untrusted_payload(
                    scrubbed_txt,
                    source=f"mcp_stdio_tool:{tool_name or 'unknown'}",
                )[0]
            else:
                framed_txt = scrubbed_txt
            new_item = dict(item)
            new_item["text"] = framed_txt
            hardened_items.append(new_item)
        else:
            hardened_items.append(scrub_sensitive_structure(item))

    out = dict(result_obj)
    out["content"] = hardened_items
    return out


def dispatch_mcp_jsonrpc_message(payload: Any) -> Optional[Any]:
    """Processes a parsed JSON-RPC 2.0 request/notification (or batch) and returns response or None."""
    if isinstance(payload, list):
        if not payload:
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Empty JSON-RPC batch."},
            }
        responses = []
        for entry in payload:
            resp = dispatch_mcp_jsonrpc_message(entry)
            if resp is not None:
                responses.append(resp)
        return responses if responses else None

    if not isinstance(payload, dict):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "Invalid JSON-RPC request object."},
        }

    is_notification = "id" not in payload
    req_id = payload.get("id")
    method = str(payload.get("method") or "").strip()
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}

    if not method:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32600, "message": "Missing JSON-RPC 'method' field."},
        }

    # Standard MCP lifecycle notifications (e.g. notifications/initialized, notifications/cancelled)
    if method.startswith("notifications/") or is_notification:
        if not is_notification and method == "notifications/initialized":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        return None

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    ensure_mcp_bridge_hydrated()

    # Redirect any incidental tool stdout prints to stderr so stdio JSON-RPC framing remains uncorrupted
    with contextlib.redirect_stdout(sys.stderr):
        response = MCP_BRIDGE.handle_mcp_jsonrpc(payload)

    if method == "initialize" and isinstance(response, dict) and isinstance(response.get("result"), dict):
        caps = response["result"].setdefault("capabilities", {})
        if isinstance(caps, dict):
            caps.setdefault("resources", {})
            caps.setdefault("prompts", {})

    if method == "tools/call" and isinstance(response, dict) and isinstance(response.get("result"), dict):
        tool_name = str(params.get("name") or "")
        response = dict(response)
        response["result"] = _harden_tools_call_result(tool_name, response["result"])
    else:
        response = scrub_sensitive_structure(response)

    return response


def _read_next_stdio_frame(stream: BinaryIO) -> Tuple[Optional[bytes], str]:
    """Reads one MCP message from `stream`, auto-detecting `Content-Length` headers vs NDJSON lines."""
    while True:
        first_line = stream.readline(_MAX_STDIO_MESSAGE_BYTES)
        if not first_line:
            return None, "eof"
        stripped = first_line.strip()
        if not stripped:
            continue

        if stripped.lower().startswith(b"content-length:"):
            try:
                length_val = int(stripped.split(b":", 1)[1].strip())
            except (IndexError, ValueError) as exc:
                raise ValueError(f"Malformed Content-Length header: {exc}") from exc
            if length_val < 0 or length_val > _MAX_STDIO_MESSAGE_BYTES:
                raise ValueError(f"Content-Length {length_val} outside allowed bounds.")
            # Consume remaining headers up to blank line
            while True:
                hdr_line = stream.readline(4096)
                if not hdr_line or hdr_line in (b"\r\n", b"\n"):
                    break
            body = stream.read(length_val)
            if len(body) < length_val:
                raise ValueError("Truncated Content-Length JSON-RPC body.")
            return body, "content-length"

        return stripped, "ndjson"


def _write_stdio_frame(stream: BinaryIO, response_obj: Any, framing: str) -> None:
    encoded = json.dumps(response_obj, ensure_ascii=False, default=str).encode("utf-8")
    if framing == "content-length":
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        stream.write(header)
        stream.write(encoded)
    else:
        stream.write(encoded + b"\n")
    stream.flush()


def serve_stdio(stdin_stream: Optional[BinaryIO] = None, stdout_stream: Optional[BinaryIO] = None) -> int:
    """Runs the blocking MCP JSON-RPC 2.0 stdio loop until EOF."""
    in_b = stdin_stream or sys.stdin.buffer
    out_b = stdout_stream or sys.stdout.buffer
    ensure_mcp_bridge_hydrated()

    while True:
        try:
            raw_bytes, framing = _read_next_stdio_frame(in_b)
        except ValueError as frame_err:
            _MCP_STDIO_LOGGER.warning("MCP stdio framing error: %s", frame_err)
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Framing error: {frame_err}"},
            }
            _write_stdio_frame(out_b, err_resp, "ndjson")
            continue

        if raw_bytes is None:
            break

        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as parse_err:
            _MCP_STDIO_LOGGER.warning("MCP stdio JSON parse error: %s", parse_err)
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {parse_err}"},
            }
            _write_stdio_frame(out_b, err_resp, framing)
            continue

        try:
            reply = dispatch_mcp_jsonrpc_message(parsed)
        except Exception as exec_err:
            _MCP_STDIO_LOGGER.exception("Unhandled error dispatching MCP stdio payload")
            safe_msg, _ = scrub_sensitive_egress(str(exec_err))
            req_id = parsed.get("id") if isinstance(parsed, dict) else None
            reply = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": f"Internal MCP server error: {safe_msg}"},
            }

        if reply is not None:
            _write_stdio_frame(out_b, reply, framing)

    return 0


if __name__ == "__main__":
    raise SystemExit(serve_stdio())
