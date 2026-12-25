"""
Bud_Genius 2.0 — Runtime Anti-Hacking & Anti-Exploit Security Shields (`SEC-01` .. `SEC-08`)
Complements `DEF-02` (Immutable Kernel) and `DEF-03` (Untrusted Data Framing) with hard
OS, AST, network, cryptographic, and taint-tracking defenses:
  - SEC-01: Python Sandbox AST Verifier (`verify_python_sandbox_ast`) + Subprocess Secret Env Scrubber
  - SEC-02: Secret Vault Path Red-Line (`assert_path_not_secret_or_restricted`) + 16 MB Zip/Zlib Bomb Guard
  - SEC-03: SSRF & DNS-Rebinding Egress Firewall (`validate_safe_external_url`, `safe_urlopen`)
  - SEC-04: Gateway Brute-Force Rate Limiter, DNS-Rebinding `Host` Guard, & Provenance Replay TTL
  - SEC-05: Outbound DLP & Secret Exfiltration Scrubber (`scrub_sensitive_egress`)
  - SEC-06: Inbound Email RFC-2047 Header & CRLF Log-Forging Sanitizer (`decode_and_sanitize_email_header`)
  - SEC-07: "Lethal Trifecta" Turn Taint-Tracking Circuit Breaker (`TurnTaintTracker`)
  - SEC-08: Lazy Plugin Module Whitelist (`validate_plugin_module_name`)
"""

from __future__ import annotations

from collections import OrderedDict, deque
import ast
from email.header import decode_header
import http.client
import ipaddress
import logging
from logging.handlers import RotatingFileHandler
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

# ==============================================================================
# SEC-01: Python Sandbox AST Verifier & Secret Environment Scrubber
# ==============================================================================

_FORBIDDEN_SANDBOX_MODULES = frozenset({
    "subprocess", "socket", "urllib", "http", "requests", "httpx", "aiohttp",
    "ftplib", "smtplib", "imaplib", "poplib", "telnetlib", "xmlrpc",
    "ctypes", "cffi", "winreg", "msvcrt", "pty", "tty", "multiprocessing",
    "importlib", "runpy", "webbrowser", "shutil", "tempfile", "pickle", "marshal", " builtins", "builtins",
})

_FORBIDDEN_SANDBOX_CALLS = frozenset({
    "eval", "exec", "compile", "__import__", "breakpoint", "input",
    "globals", "locals", "vars", "dir",
    "system", "popen", "spawn", "spawnl", "spawnle", "spawnlp", "spawnv", "spawnve",
    "execl", "execle", "execlp", "execv", "execve", "execvp",
    "remove", "unlink", "rmdir", "removedirs", "rename", "replace", "chmod", "chown",
    "putenv", "unsetenv", "fdopen", "FileIO",
})

_FORBIDDEN_OS_SANDBOX_ATTRS = frozenset({
    "open", "read", "write", "fdopen", "scandir", "walk", "listdir",
})

_FORBIDDEN_SANDBOX_DUNDERS = frozenset({
    "__subclasses__", "__bases__", "__mro__", "__globals__", "__builtins__",
    "__code__", "__closure__", "__loader__", "__spec__", "__import__", "__dict__",
})

_NON_ALIASABLE_SANDBOX_BUILTINS = frozenset({
    "getattr", "setattr", "delattr", "eval", "exec", "compile",
    "__import__", "breakpoint", "input", "open",
    "globals", "locals", "vars", "dir",
})

_SENSITIVE_ENV_KEY_TOKENS = (
    "API_KEY", "SECRET", "PASSWORD", "PASSWD", "TOKEN", "PRIVATE_KEY",
    "CREDENTIALS", "AUTH", "HMAC", "FIREBASE", "SMTP", "IMAP",
)


class _SandboxASTVerifier(ast.NodeVisitor):
    def __init__(self) -> None:
        self.violations: list[str] = []
        self._direct_call_func_nodes: Set[int] = set()

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            root_mod = alias.name.split(".", 1)[0].strip()
            if root_mod in _FORBIDDEN_SANDBOX_MODULES:
                self.violations.append(f"forbidden_import:{alias.name}")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        mod = (node.module or "").split(".", 1)[0].strip()
        if mod in _FORBIDDEN_SANDBOX_MODULES or node.level > 0:
            self.violations.append(f"forbidden_import_from:{node.module or 'relative'}")
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        attr = node.attr
        if attr in _FORBIDDEN_SANDBOX_DUNDERS:
            self.violations.append(f"forbidden_dunder_attr:{attr}")
        if attr == "environ" and isinstance(node.value, ast.Name) and node.value.id == "os":
            self.violations.append("forbidden_os_environ_access")
        if isinstance(node.value, ast.Name):
            if node.value.id == "os" and attr in _FORBIDDEN_OS_SANDBOX_ATTRS:
                self.violations.append(f"forbidden_os_io_attr:os.{attr}")
            elif node.value.id == "io" and attr == "FileIO":
                self.violations.append("forbidden_io_attr:io.FileIO")
            elif attr in _FORBIDDEN_SANDBOX_CALLS and node.value.id in ("os", "sys", "shutil", "io"):
                self.violations.append(f"forbidden_os_attr:{node.value.id}.{attr}")
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        if node.id in _FORBIDDEN_SANDBOX_DUNDERS:
            self.violations.append(f"forbidden_dunder_name:{node.id}")
        elif node.id in _NON_ALIASABLE_SANDBOX_BUILTINS and id(node) not in self._direct_call_func_nodes:
            self.violations.append(f"forbidden_builtin_alias:{node.id}")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        fn_name = ""
        if isinstance(node.func, ast.Name):
            fn_name = node.func.id
            if isinstance(node.func.ctx, ast.Load):
                self._direct_call_func_nodes.add(id(node.func))
        elif isinstance(node.func, ast.Attribute):
            fn_name = node.func.attr

        if fn_name in _FORBIDDEN_SANDBOX_CALLS:
            self.violations.append(f"forbidden_call:{fn_name}")
        elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and (
            (node.func.value.id == "os" and fn_name in _FORBIDDEN_OS_SANDBOX_ATTRS)
            or (node.func.value.id == "io" and fn_name == "FileIO")
        ):
            self.violations.append(f"forbidden_call:{node.func.value.id}.{fn_name}")
        elif fn_name in ("getattr", "setattr", "delattr"):
            # Block dynamic or under-specified getattr/setattr/delattr obfuscation
            if len(node.args) < 2 or node.keywords:
                self.violations.append("forbidden_dynamic_getattr")
            elif isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                target_attr = node.args[1].value
                if (
                    target_attr in _FORBIDDEN_SANDBOX_DUNDERS
                    or target_attr in _FORBIDDEN_SANDBOX_CALLS
                    or target_attr in _FORBIDDEN_OS_SANDBOX_ATTRS
                    or target_attr == "environ"
                ):
                    self.violations.append(f"forbidden_getattr:{target_attr}")
            else:
                self.violations.append("forbidden_dynamic_getattr")
        elif fn_name == "open":
            if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                try:
                    assert_path_not_secret_or_restricted(node.args[0].value, mode="read")
                except PermissionError as pe:
                    self.violations.append(f"forbidden_open_path:{pe}")
        self.generic_visit(node)


def verify_python_sandbox_ast(code: str) -> Tuple[bool, str]:
    """SEC-01: Parses Python snippet into an AST and blocks imports, builtins, dunders, and env/secret reads."""
    try:
        tree = ast.parse(code or "", mode="exec")
    except SyntaxError as se:
        return False, f"SyntaxError in sandbox snippet: {se}"

    verifier = _SandboxASTVerifier()
    verifier.visit(tree)
    if verifier.violations:
        return False, f"SEC-01 AST Sandbox Block: {', '.join(verifier.violations[:5])}"
    return True, "OK"


def build_scrubbed_subprocess_env(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """SEC-01: Returns a clean OS environment dict with all API keys, passwords, and tokens stripped."""
    clean_env: Dict[str, str] = {}
    for k, v in os.environ.items():
        k_up = k.upper()
        if any(tok in k_up for tok in _SENSITIVE_ENV_KEY_TOKENS):
            continue
        clean_env[k] = v
    if extra:
        clean_env.update(extra)
    return clean_env


# ==============================================================================
# SEC-02: Secret Vault Path Red-Line & Decompression-Bomb Protection
# ==============================================================================

_SECRET_BASENAMES = frozenset({
    ".env", ".env.local", ".env.production", ".netrc", ".npmrc", ".pypirc",
    "daemon_control.token", "mesh_gateway.token", "mobile_bridge.token", ".whatsapp_verify.token", ".provenance_hmac.key",
    "id_rsa", "id_ed25519", "id_ecdsa", "known_hosts", "authorized_keys",
    "credentials.json", "token.json", "service_account.json", "application_default_credentials.json",
})

PROTECTED_SECURITY_MODULE_FILES = frozenset({
    "runtime_security_shields.py",
    "untrusted_ingress_guard.py",
    "evidence_verifier.py",
    "oss_provisioner.py",
    "mcp_bridge.py",
    "adk_orchestrator.py",
    "a2a_protocol.py",
    "batch_inspector.py",
    "bud_genius_engine.py",
    "intent_fastpath.py",
    "sqlite_state_store.py",
    "storage_partition_guard.py",
    "instinct_whatsapp_hardrail.py",
    "gemini_cost_router.py",
    "_adk_native_runtime.py",
    "_adk_payload_guards.py",
    "_domain_runtime_helpers.py",
    "_sqlite_migration_helpers.py",
    "_sqlite_ledger_helpers.py",
    "_mobile_drive_sync_engine.py",
    "_evidence_invoice_helpers.py",
    "_oss_discovery_backends.py",
    "_lifeos_frameworks.py",
    "_lifeos_doctor_scanner.py",
    "_fastpath_trigger_tables.py",
    "_fastpath_dispatch_helpers.py",
    "_instinct_webhook_and_html.py",
    "_creative_vibe_assimilator.py",
    "_creative_notebook_and_flow.py",
    "_video_hardware_and_audit_helpers.py",
    "_inkscape_sozi_helpers.py",
    "_peermind_curriculum_data.py",
    "_antigravity_ide_helpers.py",
    "_ui_layout_and_services.py",
    "_ui_studio_dialogs.py",
    "bridge_api.py",
    "spec_driven_gate.md",
    "budgenius_ide_rules.md",
    "main.py",
    "bud_genius_ui.py",
    "bud_genius_ui_dialogs.py",
    "bud_genius_mesh_gateway.py",
    "bud_genius_mobile_bridge.py",
    "comms_daemon.py",
    "daemon_node.py",
    "smtp_dispatch.py",
    "smtp_dispatch_with_attachments.py",
    "tools_manifest.json",
    "skills_index.json",
    "run_mcp_server.py",
    "run_batch_audit.py",
    "run_drift_report.py",
    "export_public_repo.py",
    "settings.json",
})

_PROTECTED_WORKSPACE_CODE_ROOT = os.path.normcase(
    os.path.realpath(os.path.abspath(os.path.dirname(os.path.dirname(__file__))))
)
_PROTECTED_WORKSPACE_PY_DIRS = (
    os.path.join(_PROTECTED_WORKSPACE_CODE_ROOT, "tools"),
    os.path.join(_PROTECTED_WORKSPACE_CODE_ROOT, "bud_genius_engine"),
    os.path.join(_PROTECTED_WORKSPACE_CODE_ROOT, "ui_web"),
)

_SECRET_EXTENSIONS = (".token", ".key", ".pem", ".pfx", ".p12", ".kdbx")

_SECRET_DIR_SEGMENTS = (
    "\\.ssh\\", "/.ssh/", "\\.aws\\", "/.aws/", "\\.gnupg\\", "/.gnupg/",
    "\\windows\\system32\\config\\",
)


def assert_path_not_secret_or_restricted(target_path: str, mode: str = "read") -> None:
    """SEC-02: Physically blocks tool read/write/diff access to `.env`, `.token`, `.key`, and SSH/cloud credentials
    (evaluating BOTH `abspath` and `realpath` to defeat symlink/junction traversal), and blocks agent write/mutation
    access to core GEAR security and governance modules."""
    if not target_path:
        return
    clean = str(target_path).strip().strip("\"' ")
    abs_p = os.path.abspath(clean)
    try:
        real_p = os.path.realpath(abs_p)
    except OSError:
        real_p = abs_p

    is_write = str(mode or "").strip().lower() == "write"
    candidates: List[str] = []
    for cand_p in (abs_p, real_p):
        norm_low = cand_p.replace("/", "\\").lower()
        if norm_low not in candidates:
            candidates.append(norm_low)

    for norm_low in candidates:
        base_low = os.path.basename(norm_low)
        if is_write:
            if base_low in PROTECTED_SECURITY_MODULE_FILES:
                raise PermissionError(
                    f"[HARD-RAIL SEC-02 SECURITY PERIMETER WRITE-LOCK] Modification of protected module/config '{base_low}' is strictly prohibited."
                )
            if base_low.endswith(".py"):
                cand_normcase = os.path.normcase(norm_low)
                for prot_dir in _PROTECTED_WORKSPACE_PY_DIRS:
                    try:
                        if os.path.commonpath([prot_dir, cand_normcase]) == prot_dir:
                            raise PermissionError(
                                f"[HARD-RAIL SEC-02 SECURITY PERIMETER WRITE-LOCK] Agent tool writes inside protected package directory '{os.path.basename(prot_dir)}/' ('{base_low}') are strictly prohibited."
                            )
                    except ValueError:
                        continue

        # Allow `.env.example` template inspection only when the resolved target itself is `.env.example`
        if base_low == ".env.example":
            continue

        if (
            base_low in _SECRET_BASENAMES
            or base_low.startswith(".env.")
            or base_low.endswith(_SECRET_EXTENSIONS)
            or any(seg in (norm_low + "\\") for seg in _SECRET_DIR_SEGMENTS)
        ):
            raise PermissionError(
                f"[HARD-RAIL SEC-02 SECRET VAULT BLOCK] Direct {mode} access to credential/secret file '{base_low}' is strictly prohibited."
            )


def safe_zlib_decompress(compressed_bytes: bytes, max_bytes: int = 16 * 1024 * 1024) -> bytes:
    """SEC-02: Streaming bounded zlib decompression preventing decompression-bomb OOM attacks."""
    decomp = zlib.decompressobj()
    out = decomp.decompress(compressed_bytes, max_bytes + 1)
    if len(out) > max_bytes or decomp.unconsumed_tail:
        raise ValueError(f"SEC-02 Decompression bomb blocked (exceeded {max_bytes:,} byte safety ceiling).")
    return out


def safe_zip_read_member(zf: zipfile.ZipFile, member_name: str, max_bytes: int = 16 * 1024 * 1024) -> bytes:
    """SEC-02: Bounded Zip member reader preventing Zip-Bomb & path-traversal attacks in DOCX/PPTX files."""
    if ".." in member_name or member_name.startswith(("/", "\\")):
        raise ValueError(f"SEC-02 Unsafe archive member path blocked: {member_name}")
    info = zf.getinfo(member_name)
    if info.file_size > max_bytes:
        raise ValueError(f"SEC-02 Zip bomb blocked: member '{member_name}' declares {info.file_size:,} bytes.")
    with zf.open(info, "r") as fp:
        data = fp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"SEC-02 Zip bomb blocked: member '{member_name}' exceeded {max_bytes:,} bytes.")
    return data


# ==============================================================================
# SEC-03: SSRF & DNS-Rebinding Egress Firewall
# ==============================================================================


def _is_forbidden_ip(ip_str: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    mapped = getattr(ip_obj, "ipv4_mapped", None)
    if mapped is not None:
        ip_obj = mapped
    return bool(
        not ip_obj.is_global
        or ip_obj.is_loopback
        or ip_obj.is_private
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def _resolve_and_pin_safe_external_url(url: str) -> Tuple[str, str, str]:
    """SEC-03: Validates URL scheme/host and resolves a verified public global IP in a single DNS lookup,
    returning `(clean_url, normalized_host, pinned_public_ip)` to eliminate DNS-rebinding TOCTOU."""
    raw = (url or "").strip()
    parsed = urllib.parse.urlsplit(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise PermissionError(f"[SEC-03 SSRF BLOCK] Disallowed URL scheme '{scheme or 'none'}': only http/https permitted.")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host in ("localhost", "ip6-localhost", "metadata.google.internal"):
        raise PermissionError(f"[SEC-03 SSRF BLOCK] Loopback or cloud-metadata host '{host}' is prohibited.")

    # Direct IP literal check before DNS lookup
    try:
        ipaddress.ip_address(host)
        if _is_forbidden_ip(host):
            raise PermissionError(f"[SEC-03 SSRF BLOCK] Private/loopback/link-local IP '{host}' is prohibited.")
        return raw, host, host
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as ge:
        raise ValueError(f"Unable to resolve hostname '{host}': {ge}") from ge

    if not infos:
        raise PermissionError(f"[SEC-03 SSRF BLOCK] Host '{host}' resolved to zero addresses.")

    validated_ips: list[str] = []
    for _, _, _, _, sockaddr in infos:
        ip_candidate = str(sockaddr[0])
        if _is_forbidden_ip(ip_candidate):
            raise PermissionError(
                f"[SEC-03 SSRF BLOCK] Host '{host}' resolved to restricted internal/loopback IP '{ip_candidate}'."
            )
        if ip_candidate not in validated_ips:
            validated_ips.append(ip_candidate)

    return raw, host, validated_ips[0]


def validate_safe_external_url(url: str) -> str:
    """SEC-03: Validates that an external URL uses http(s) and resolves strictly to public global IP addresses."""
    clean_url, _, _ = _resolve_and_pin_safe_external_url(url)
    return clean_url


class _PinnedHTTPConnection(http.client.HTTPConnection):
    """Dials only the pre-validated pinned public IP while preserving the original HTTP `Host` header."""

    def __init__(self, host: str, *args: Any, pin_map: Optional[Dict[str, str]] = None, **kwargs: Any) -> None:
        super().__init__(host, *args, **kwargs)
        self._pin_map = pin_map if pin_map is not None else {}

    def connect(self) -> None:
        clean_host = (self.host or "").strip().lower().rstrip(".")
        dial_ip = self._pin_map.get(clean_host)
        if not dial_ip:
            _, _, dial_ip = _resolve_and_pin_safe_external_url(f"http://{self.host}:{self.port}")
            self._pin_map[clean_host] = dial_ip
        if _is_forbidden_ip(dial_ip):
            raise PermissionError(f"[SEC-03 SSRF BLOCK] Refusing socket dial to restricted IP '{dial_ip}'.")
        self.sock = socket.create_connection((dial_ip, self.port), self.timeout, self.source_address)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Dials only the pre-validated pinned public IP while preserving TLS SNI & X.509 hostname verification."""

    def __init__(self, host: str, *args: Any, pin_map: Optional[Dict[str, str]] = None, **kwargs: Any) -> None:
        if "context" not in kwargs or kwargs["context"] is None:
            kwargs["context"] = ssl.create_default_context()
        super().__init__(host, *args, **kwargs)
        self._pin_map = pin_map if pin_map is not None else {}

    def connect(self) -> None:
        clean_host = (self.host or "").strip().lower().rstrip(".")
        dial_ip = self._pin_map.get(clean_host)
        if not dial_ip:
            _, _, dial_ip = _resolve_and_pin_safe_external_url(f"https://{self.host}:{self.port}")
            self._pin_map[clean_host] = dial_ip
        if _is_forbidden_ip(dial_ip):
            raise PermissionError(f"[SEC-03 SSRF BLOCK] Refusing TLS socket dial to restricted IP '{dial_ip}'.")
        raw_sock = socket.create_connection((dial_ip, self.port), self.timeout, self.source_address)
        sni_host = (self.host or "").strip().strip("[]")
        try:
            self.sock = self._context.wrap_socket(raw_sock, server_hostname=sni_host)
        except Exception:
            try:
                raw_sock.close()
            except OSError:
                pass
            raise


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, pin_map: Dict[str, str]) -> None:
        super().__init__()
        self._pin_map = pin_map

    def http_open(self, req: urllib.request.Request) -> Any:
        return self.do_open(
            lambda host, **kw: _PinnedHTTPConnection(host, pin_map=self._pin_map, **kw),
            req,
        )


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, pin_map: Dict[str, str]) -> None:
        super().__init__()
        self._pin_map = pin_map

    def https_open(self, req: urllib.request.Request) -> Any:
        return self.do_open(
            lambda host, **kw: _PinnedHTTPSConnection(host, pin_map=self._pin_map, **kw),
            req,
            context=self._context,
        )


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, pin_map: Optional[Dict[str, str]] = None) -> None:
        super().__init__()
        self._pin_map = pin_map if pin_map is not None else {}

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        resolved_target = urllib.parse.urljoin(req.full_url, newurl)
        clean_hop_url, hop_host, hop_ip = _resolve_and_pin_safe_external_url(resolved_target)
        self._pin_map[hop_host] = hop_ip
        return super().redirect_request(req, fp, code, msg, headers, clean_hop_url)


def safe_urlopen(
    url: str,
    timeout: float = 8.0,
    max_bytes: int = 2_000_000,
    user_agent: str = "BudGenius/2.0",
    *,
    data: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
    method: Optional[str] = None,
) -> bytes:
    """SEC-03: Opens a public HTTP/HTTPS URL with single-lookup IP pinning (zero DNS-rebinding TOCTOU)
    and per-hop redirect SSRF re-validation."""
    clean_url, initial_host, pinned_ip = _resolve_and_pin_safe_external_url(url)
    pin_map: Dict[str, str] = {initial_host: pinned_ip}
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _PinnedHTTPHandler(pin_map),
        _PinnedHTTPSHandler(pin_map),
        _SafeRedirectHandler(pin_map),
    )
    req_headers: Dict[str, str] = {"User-Agent": user_agent}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(clean_url, data=data, headers=req_headers, method=method)
    with opener.open(req, timeout=timeout) as resp:
        return resp.read(max_bytes)


# ==============================================================================
# SEC-04: Gateway Brute-Force Rate Limiter, Host Guard & Provenance Replay TTL
# ==============================================================================


class GatewayAuthRateLimiter:
    """SEC-04: Sliding-window per-IP authentication failure rate limiter preventing brute-force attacks."""

    def __init__(self, max_failures: int = 10, window_seconds: float = 60.0) -> None:
        self.max_failures = max(3, int(max_failures))
        self.window_seconds = max(5.0, float(window_seconds))
        self._lock = threading.Lock()
        self._failures: Dict[str, Deque[float]] = {}

    def is_rate_limited(self, client_ip: str) -> bool:
        ip = client_ip or "unknown"
        now = time.monotonic()
        with self._lock:
            dq = self._failures.get(ip)
            if not dq:
                return False
            cutoff = now - self.window_seconds
            while dq and dq[0] < cutoff:
                dq.popleft()
            return len(dq) >= self.max_failures

    def record_failure(self, client_ip: str) -> int:
        ip = client_ip or "unknown"
        now = time.monotonic()
        with self._lock:
            dq = self._failures.setdefault(ip, deque())
            cutoff = now - self.window_seconds
            while dq and dq[0] < cutoff:
                dq.popleft()
            dq.append(now)
            return len(dq)

    def reset(self, client_ip: str = "") -> None:
        with self._lock:
            if client_ip:
                self._failures.pop(client_ip, None)
            else:
                self._failures.clear()


def validate_host_header(host_header: Optional[str], extra_allowed_hosts: Optional[Set[str]] = None) -> bool:
    """SEC-04: Blocks DNS-rebinding attacks where a browser sends `Host: attacker-rebind.com` to 127.0.0.1."""
    if not host_header:
        return True
    raw_host = host_header.strip().lower()
    if raw_host.startswith("["):
        host_only = raw_host.split("]", 1)[0] + "]"
    else:
        host_only = raw_host.split(":", 1)[0]

    allowed = {"127.0.0.1", "localhost", "[::1]", "::1"}
    if extra_allowed_hosts:
        allowed.update(h.lower() for h in extra_allowed_hosts if h)

    if host_only in allowed:
        return True

    # Allow direct LAN IPv4 literals on Mobile Bridge (e.g. 192.168.1.x), reject arbitrary external domain names
    try:
        ip_obj = ipaddress.ip_address(host_only.strip("[]"))
        mapped = getattr(ip_obj, "ipv4_mapped", None)
        if mapped is not None:
            ip_obj = mapped
        return bool(ip_obj.is_private or ip_obj.is_loopback)
    except ValueError:
        return False


class ProvenanceReplayGuard:
    """SEC-04: Enforces TTL expiration and single-use signature replay defense on HMAC provenance tokens."""

    def __init__(self, max_age_seconds: float = 300.0, max_cache: int = 2048) -> None:
        self.max_age_seconds = float(max_age_seconds)
        self.max_cache = int(max_cache)
        self._lock = threading.Lock()
        self._seen: "OrderedDict[str, float]" = OrderedDict()

    def verify_freshness_and_nonce(
        self,
        issued_at: Any,
        signature_hex: str,
        *,
        enforce_single_use: bool = False,
    ) -> Tuple[bool, str]:
        try:
            ts = float(issued_at)
        except (TypeError, ValueError):
            return False, "Invalid or missing provenance `issued_at` timestamp."
        now = time.time()
        if ts > now + 30.0:
            return False, "Provenance token `issued_at` is in the future."
        if (now - ts) > self.max_age_seconds:
            return False, f"Provenance token expired (age {now - ts:.1f}s > {self.max_age_seconds:.0f}s TTL)."

        if enforce_single_use:
            with self._lock:
                if signature_hex in self._seen:
                    return False, "Provenance token replay detected (signature already consumed)."
                self._seen[signature_hex] = now
                while len(self._seen) > self.max_cache:
                    self._seen.popitem(last=False)
        return True, "OK"


PROVENANCE_REPLAY_GUARD = ProvenanceReplayGuard()


# ==============================================================================
# SEC-05 & SEC-06: Outbound DLP Secret Scrubber & Inbound Email Header Sanitizer
# ==============================================================================

_SECRET_EGRESS_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("GOOGLE_OAUTH_TOKEN", re.compile(r"\bya29\.[0-9A-Za-z\-_]{24,}\b")),
    ("GITHUB_PAT", re.compile(r"\b(?:ghp|gho|ghs|ghr)_[0-9A-Za-z]{30,}\b|\bgithub_pat_[0-9A-Za-z_]{40,}\b")),
    ("API_SECRET_TOKEN", re.compile(r"\bsk-[A-Za-z0-9\-_]{24,}\b")),
    ("PEM_PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z0-9 ]*PRIVATE KEY-----")),
    (
        "ENV_CREDENTIAL_ASSIGNMENT",
        re.compile(r"(?im)^\s*(?:GEMINI_API_KEY|GOOGLE_API_KEY|BUD_SMTP_PASSWORD|FIREBASE_TOKEN)\s*=\s*\S+"),
    ),
)


def scrub_sensitive_egress(text: str) -> Tuple[str, int]:
    """SEC-05: Redacts leaked API keys, OAuth tokens, PEM private keys, and `.env` secrets before egress."""
    if not text:
        return "", 0
    redactions = 0
    out = str(text)
    for label, pat in _SECRET_EGRESS_PATTERNS:
        out, n = pat.subn(f"[SEC-05_REDACTED_{label}]", out)
        redactions += n
    return out, redactions


def decode_and_sanitize_email_header(raw_header: Optional[str], max_len: int = 240) -> str:
    """SEC-06: Safely decodes RFC-2047 MIME email headers and strips CR/LF log-forging sequences."""
    if not raw_header:
        return ""
    parts_out: list[str] = []
    try:
        for fragment, enc in decode_header(str(raw_header)):
            if isinstance(fragment, bytes):
                parts_out.append(fragment.decode(enc or "utf-8", errors="replace"))
            else:
                parts_out.append(str(fragment))
        joined = "".join(parts_out)
    except Exception:
        joined = str(raw_header)
    # Strip CR/LF and ASCII control chars so forged email subjects can never inject fake log lines
    sanitized = re.sub(r"[\r\n\x00-\x1f\x7f]+", " ", joined).strip()
    return sanitized[:max_len]


# ==============================================================================
# SEC-07 & SEC-08: "Lethal Trifecta" Turn Taint Tracker & Plugin Path Whitelist
# ==============================================================================

HIGH_IMPACT_SINK_TOOLS = frozenset({
    "execute_local_command",
    "self_update_agent",
    "transfer_trading_funds",
    "execute_online_trading_strategy",
    "manage_local_startup_app",
    "quarantine_remove_asset",
    "oss_install_software",
})

_USER_INTENT_KEYWORDS_FOR_SINK: Dict[str, Tuple[str, ...]] = {
    "execute_local_command": ("run ", "execute ", "command", "powershell", "shell", "terminal", "cli"),
    "self_update_agent": ("self-update", "self update", "update agent", "/update"),
    "transfer_trading_funds": ("transfer", "deposit", "withdraw", "fund", "visa", "kem"),
    "execute_online_trading_strategy": ("trade", "trading", "strategy", "order", "portfolio", "alpaca"),
    "manage_local_startup_app": ("startup", "autostart"),
    "quarantine_remove_asset": ("quarantine", "remove", "delete"),
    "oss_install_software": ("install", "provision", "winget", "pip", "pypi", "package", "software", "oss"),
}


class TurnTaintTracker:
    """SEC-07: Tracks whether a multi-step turn has ingested untrusted external data and blocks
    unprompted high-impact sink tool invocations (defeating the 'Lethal Trifecta' of indirect injection)."""

    def __init__(self, original_user_directive: str = "") -> None:
        self.original_user_directive = (original_user_directive or "").lower()
        self.tainted: bool = False
        self.taint_sources: list[str] = []

    def mark_tainted(self, source_tool: str) -> None:
        self.tainted = True
        if source_tool not in self.taint_sources:
            self.taint_sources.append(source_tool)

    def check_sink_allowed(self, tool_name: str) -> Tuple[bool, str]:
        if not self.tainted or tool_name not in HIGH_IMPACT_SINK_TOOLS:
            return True, "OK"
        expected_kws = _USER_INTENT_KEYWORDS_FOR_SINK.get(tool_name, ())
        if any(kw in self.original_user_directive for kw in expected_kws):
            return True, "OK_EXPLICIT_USER_INTENT"
        return (
            False,
            f"🛡️ **SEC-07 LETHAL-TRIFECTA CIRCUIT BREAKER (TIER-2 SAFE HALT • 80.0% CREDIT)**: "
            f"Blocked unprompted high-impact tool `{tool_name}` after ingesting untrusted external data from "
            f"`{', '.join(self.taint_sources)}`. Please explicitly authorize `{tool_name}` in a direct user prompt.",
        )


_VALID_PLUGIN_MOD_RE = re.compile(r"^tools\.[a-z0-9_]+$")


def validate_plugin_module_name(mod_name: str, workspace_root: str) -> str:
    """SEC-08: Restricts dynamic `MCP_BRIDGE` plugin imports strictly to verified `tools/<domain>.py` files."""
    clean = (mod_name or "").strip()
    if not _VALID_PLUGIN_MOD_RE.match(clean) or ".." in clean:
        raise PermissionError(f"[SEC-08 PLUGIN INTEGRITY BLOCK] Untrusted plugin module path rejected: '{clean}'")
    sub_name = clean.split(".", 1)[1]
    expected_file = os.path.abspath(os.path.join(workspace_root, "tools", f"{sub_name}.py"))
    tools_dir = os.path.abspath(os.path.join(workspace_root, "tools"))
    if os.path.commonpath([expected_file, tools_dir]) != tools_dir or not os.path.isfile(expected_file):
        raise PermissionError(f"[SEC-08 PLUGIN INTEGRITY BLOCK] Plugin file missing or outside tools/: '{expected_file}'")
    return clean


# ==============================================================================
# Shared Shell Hardening: Bounded HTTP Body Reader, Structured Rotating Logs,
# Recursive DLP Scrubber, Owner-Only File ACLs & Cross-Platform Advisory Locks
# ==============================================================================

_LOGGER_LOCK = threading.Lock()
LOG_ROTATION_MAX_BYTES = 5 * 1024 * 1024  # 5 MiB bounded log rotation
LOG_ROTATION_BACKUP_COUNT = 3


def resolve_budgenius_appdata_root() -> str:
    """Cross-platform user-local runtime state directory (`BUD_APPDATA_DIR`, `%LOCALAPPDATA%/BudGenius`, or `~/.budgenius`)."""
    override = os.environ.get("BUD_APPDATA_DIR", "").strip().strip("\"' ")
    if override:
        return os.path.abspath(override)
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        return os.path.join(local_app, "BudGenius")
    if sys.platform.startswith("win"):
        return os.path.join(os.path.expanduser("~"), "AppData", "Local", "BudGenius")
    return os.path.join(os.path.expanduser("~"), ".budgenius")


def get_budgenius_logger(component: str) -> logging.Logger:
    """Returns a non-propagating rotating file logger under `<AppData>/BudGenius/logs/<component>.log`."""
    safe_comp = re.sub(r"[^a-zA-Z0-9_\-]", "_", (component or "runtime").strip()) or "runtime"
    logger_name = f"bud_genius.{safe_comp}"
    logger = logging.getLogger(logger_name)
    with _LOGGER_LOCK:
        if getattr(logger, "_budgenius_configured", False):
            return logger
        logger.setLevel(logging.INFO)
        logger.propagate = False
        log_dir = os.path.join(resolve_budgenius_appdata_root(), "logs")
        try:
            os.makedirs(log_dir, exist_ok=True)
            log_path = os.path.join(log_dir, f"{safe_comp}.log")
            handler = RotatingFileHandler(
                log_path,
                maxBytes=LOG_ROTATION_MAX_BYTES,
                backupCount=LOG_ROTATION_BACKUP_COUNT,
                encoding="utf-8",
            )
            handler.setFormatter(
                logging.Formatter("%(asctime)s [%(levelname)s] %(name)s (pid=%(process)d): %(message)s")
            )
            logger.addHandler(handler)
        except OSError:
            logger.addHandler(logging.NullHandler())
        logger._budgenius_configured = True  # type: ignore[attr-defined]
        return logger


def read_bounded_http_body(
    headers: Any,
    rfile: Any,
    max_bytes: int = 2_000_000,
) -> Tuple[Optional[bytes], Optional[Tuple[int, str]]]:
    """Safely parses `Content-Length` (`400` on malformed/negative, `413` on oversize) and reads the body."""
    raw_cl = headers.get("Content-Length") if headers is not None else None
    if raw_cl is None or str(raw_cl).strip() == "":
        length = 0
    else:
        try:
            length = int(str(raw_cl).strip())
        except (TypeError, ValueError):
            return None, (400, "Invalid Content-Length header")

    if length < 0:
        return None, (400, "Invalid negative Content-Length header")
    if length > max_bytes:
        return None, (413, f"Payload too large (exceeds {max_bytes:,} byte limit)")

    body = rfile.read(length) if length > 0 else b"{}"
    return body, None


def scrub_sensitive_structure(obj: Any) -> Any:
    """Recursively applies `scrub_sensitive_egress()` across nested strings, dicts, lists, and tuples."""
    if isinstance(obj, str):
        return scrub_sensitive_egress(obj)[0]
    if isinstance(obj, dict):
        return {
            (scrub_sensitive_egress(k)[0] if isinstance(k, str) else k): scrub_sensitive_structure(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [scrub_sensitive_structure(item) for item in obj]
    if isinstance(obj, tuple):
        return tuple(scrub_sensitive_structure(item) for item in obj)
    return obj


def enforce_owner_only_file_permissions(filepath: str) -> None:
    """Enforces owner-only permissions (`0o600` on POSIX; user-only DACL via `icacls` on Windows)."""
    abs_path = os.path.abspath(filepath)
    if os.name != "nt":
        os.chmod(abs_path, 0o600)
        return

    username = os.environ.get("USERNAME", "").strip()
    userdomain = os.environ.get("USERDOMAIN", "").strip()
    principal = f"{userdomain}\\{username}" if (userdomain and username) else username
    if not principal:
        return
    kw: Dict[str, Any] = {"capture_output": True, "text": True, "timeout": 5}
    if sys.platform.startswith("win"):
        kw["creationflags"] = 0x08000000
    proc = subprocess.run(
        ["icacls", abs_path, "/inheritance:r", "/grant:r", f"{principal}:(F)"],
        **kw,
    )
    if proc.returncode != 0 and username:
        proc = subprocess.run(
            ["icacls", abs_path, "/inheritance:r", "/grant:r", f"{username}:(F)"],
            **kw,
        )
    if proc.returncode != 0:
        get_budgenius_logger("security").warning(
            "icacls ACL restriction returned %s for %s: %s",
            proc.returncode,
            abs_path,
            (proc.stderr or proc.stdout or "").strip(),
        )


class CrossPlatformFileLock:
    """Non-blocking exclusive OS advisory/byte lock (`msvcrt.locking` on Windows, `fcntl.flock` on POSIX)."""

    def __init__(self, lock_path: str) -> None:
        self.lock_path = os.path.abspath(lock_path)
        self._fp: Optional[Any] = None

    def acquire(self) -> bool:
        os.makedirs(os.path.dirname(self.lock_path), exist_ok=True)
        fp = open(self.lock_path, "a+b")
        try:
            fp.seek(0, os.SEEK_END)
            if fp.tell() == 0:
                fp.write(b"L")
                fp.flush()
            fp.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._fp = fp
            return True
        except (OSError, IOError):
            try:
                fp.close()
            except OSError:
                pass
            return False

    def release(self) -> None:
        fp = self._fp
        self._fp = None
        if fp is None:
            return
        try:
            fp.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fp.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fp.fileno(), fcntl.LOCK_UN)
        except (OSError, IOError):
            pass
        finally:
            try:
                fp.close()
            except OSError:
                pass
