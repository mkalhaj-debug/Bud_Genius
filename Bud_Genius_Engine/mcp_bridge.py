"""
Bud_Genius 2.0 — Google GEAR Lazy Plugin MCP Bridge & Universal Hard-Rail Middleware
Implements:
  1. Zero-import startup registration from `tools/tools_manifest.json` via signature-preserving
     `LazyToolProxy` callables (100% compatible with `google.genai.types.FunctionDeclaration.from_callable`
     and `mcp.types.Tool` without importing `tools/*.py` at boot).
  2. On-demand `importlib.import_module("tools.<domain>")` lazy loading when `MCP_BRIDGE.invoke_tool(...)`,
     JSON-RPC `tools/call`, or a direct `LazyToolProxy(...)` call executes a specific tool.
  3. Universal Hard-Rail Rules 4–6 & DEF-02 protected-kernel screening + Pillar I/II Tier-2 fault
     isolation so a failure inside any tool plugin never crashes the Light Brain.
"""

from __future__ import annotations

import importlib
import inspect
import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, get_type_hints

try:
    from ._lifeos_frameworks import _COGNITIVE_FRAMEWORK_SPECS
    from .atomic_io import atomic_read_json, resolve_workspace_root
    from .batch_inspector import batch_inspect_files
    from .evidence_verifier import verify_tool_output_evidence
    from .hard_rail_kernel import (
        RESILIENT_GOVERNANCE,
        assert_target_not_protected,
    )
    from .oss_provisioner import oss_discover_software, oss_install_software
    from .runtime_security_shields import (
        assert_path_not_secret_or_restricted,
        scrub_sensitive_egress,
        validate_plugin_module_name,
    )
    from .skill_router import SKILL_STREAMLINER
    from .untrusted_ingress_guard import frame_untrusted_payload, wrap_tool_output_as_untrusted_data
except ImportError:
    from _lifeos_frameworks import _COGNITIVE_FRAMEWORK_SPECS  # type: ignore
    from atomic_io import atomic_read_json, resolve_workspace_root
    from batch_inspector import batch_inspect_files  # type: ignore
    from evidence_verifier import verify_tool_output_evidence  # type: ignore
    from hard_rail_kernel import (
        RESILIENT_GOVERNANCE,
        assert_target_not_protected,
    )
    from oss_provisioner import oss_discover_software, oss_install_software  # type: ignore
    from runtime_security_shields import (
        assert_path_not_secret_or_restricted,
        scrub_sensitive_egress,
        validate_plugin_module_name,
    )
    from skill_router import SKILL_STREAMLINER
    from untrusted_ingress_guard import frame_untrusted_payload, wrap_tool_output_as_untrusted_data

_MCP_EXPOSED_FRAMEWORKS: Tuple[str, ...] = (
    "first_principles",
    "red_team",
    "council",
    "root_cause_analysis",
    "systems_thinking",
)
_SAFE_SKILL_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,95}$")

_BUILTIN_OSS_TOOLS: Tuple[Callable[..., Any], ...] = (
    oss_discover_software,
    oss_install_software,
)

_DEFAULT_PORTABLE_ASSIMILATED_TOOLS: Dict[str, Dict[str, str]] = {
    "auto-model-gemma-4-26b-a4b-it": {
        "tool_name": "gemma-4-26b-a4b-it",
        "callable_name": "auto_model_gemma_4_26b_a4b_it",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Auto-discovered Google GenAI capability `gemma-4-26b-a4b-it` assimilated via Automated Tool Assimilation Rule.",
        "model_or_endpoint": "gemma-4-26b-a4b-it",
    },
    "auto-model-gemma-4-31b-it": {
        "tool_name": "gemma-4-31b-it",
        "callable_name": "auto_model_gemma_4_31b_it",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Auto-discovered Google GenAI capability `gemma-4-31b-it` assimilated via Automated Tool Assimilation Rule.",
        "model_or_endpoint": "gemma-4-31b-it",
    },
    "auto-model-gemini-nano-banana-2-1": {
        "tool_name": "gemini-nano-banana-2.1",
        "callable_name": "auto_model_gemini_nano_banana_2_1",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Auto-discovered Google GenAI capability `gemini-nano-banana-2.1` assimilated via Automated Tool Assimilation Rule.",
        "model_or_endpoint": "gemini-nano-banana-2.1",
    },
    "auto-model-gemini-omni-flash-preview": {
        "tool_name": "gemini-omni-flash-preview",
        "callable_name": "auto_model_gemini_omni_flash_preview",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Auto-discovered Google GenAI capability `gemini-omni-flash-preview` assimilated via Automated Tool Assimilation Rule.",
        "model_or_endpoint": "gemini-omni-flash-preview",
    },
    "auto-model-gemini-embedding-2": {
        "tool_name": "gemini-embedding-2",
        "callable_name": "auto_model_gemini_embedding_2",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Auto-discovered Google GenAI capability `gemini-embedding-2` assimilated via Automated Tool Assimilation Rule.",
        "model_or_endpoint": "gemini-embedding-2",
    },
    "auto-host-ffmpeg": {
        "tool_name": "Local Ffmpeg Runtime",
        "callable_name": "tool_host_ffmpeg",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "FFmpeg multimedia transcoding, video assembly & audio muxing engine.",
        "model_or_endpoint": "ffmpeg",
    },
    "auto-host-blender": {
        "tool_name": "Local Blender Runtime",
        "callable_name": "tool_host_blender",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Blender headless 3D mesh & Draco GLB optimization CLI.",
        "model_or_endpoint": "blender",
    },
    "auto-host-ollama": {
        "tool_name": "Local Ollama Runtime",
        "callable_name": "tool_host_ollama",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Ollama on-device open-weight Gemma local inference runtime.",
        "model_or_endpoint": "ollama",
    },
    "auto-model-gemini-2-5-flash-preview-tts": {
        "tool_name": "gemini-2.5-flash-preview-tts",
        "callable_name": "auto_model_gemini_2_5_flash_preview_tts",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Auto-discovered Google GenAI capability `gemini-2.5-flash-preview-tts` assimilated via Automated Tool Assimilation Rule.",
        "model_or_endpoint": "gemini-2.5-flash-preview-tts",
    },
    "auto-model-gemini-2-5-pro-preview-tts": {
        "tool_name": "gemini-2.5-pro-preview-tts",
        "callable_name": "auto_model_gemini_2_5_pro_preview_tts",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Auto-discovered Google GenAI capability `gemini-2.5-pro-preview-tts` assimilated via Automated Tool Assimilation Rule.",
        "model_or_endpoint": "gemini-2.5-pro-preview-tts",
    },
    "auto-model-nano-banana-pro-preview": {
        "tool_name": "nano-banana-pro-preview",
        "callable_name": "auto_model_nano_banana_pro_preview",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Auto-discovered Google GenAI capability `nano-banana-pro-preview` assimilated via Automated Tool Assimilation Rule.",
        "model_or_endpoint": "nano-banana-pro-preview",
    },
    "auto-model-gemini-omni-1-1-flash": {
        "tool_name": "gemini-omni-1.1-flash",
        "callable_name": "auto_model_gemini_omni_1_1_flash",
        "category": "Autonomous Evolution & Automated Learning Skills",
        "description": "Auto-discovered Google GenAI capability `gemini-omni-1.1-flash` assimilated via Automated Tool Assimilation Rule.",
        "model_or_endpoint": "gemini-omni-1.1-flash",
    },
}

try:
    import mcp.types as mcp_types
    MCP_SDK_AVAILABLE = True
except Exception:
    mcp_types = None  # type: ignore
    MCP_SDK_AVAILABLE = False

_META_INSPECTION_TOOLS = frozenset({
    "inspect_resilient_doctrine_and_governance",
    "evaluate_directive_hard_rails",
    "run_resilience_and_antipsychopathy_audit",
    "query_gemini_skills",
})

_KERNEL_SENSITIVE_TOOLS = frozenset({
    "write_local_file",
    "edit_local_file_diff",
    "self_update_agent",
    "execute_local_command",
    "run_local_python_sandbox",
    "quarantine_remove_asset",
    "autonomous_rollback_to_restore_point",
    "manage_herdr_workspace",
    "oss_discover_software",
    "oss_install_software",
})

_KERNEL_ARG_KEYS = frozenset({
    "filepath", "file_path", "target_path", "target_file", "path",
    "update_directive", "command", "cmd", "code", "script", "asset_path",
    "package_id", "query",
})

_DOMAIN_RULES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("os_filesystem", ("local_file", "local_directory", "local_files", "workspace_symbols", "git_workspace", "python_sandbox", "system_info", "local_command", "audit_code", "flutter", "oss_discover", "oss_install")),
    ("cad_3d_engineering", ("cad", "freecad", "stl", "3d_sim", "holographic_hud", "blender")),
    ("quant_trading", ("trading", "portfolio", "funds")),
    ("creative_media_suite", ("inkscape", "sozi", "image", "nano_banana", "veo", "omni", "lyria", "flow_studio", "artifact", "generative_ui", "hallmark", "vibe_code", "multimodal", "ffmpeg", "tts", "microphone", "audio", "voice", "wake_word", "visual_environment")),
    ("workspace_comms", ("google_web", "web_search", "live_internet", "identity_and_shards", "flights", "offices", "gmail", "scientific", "cloud_data", "notebooklm", "iot_", "context_and_memory", "whatsapp", "sip10", "ecosystem")),
    ("mesh_cluster", ("mesh_cluster", "ollama", "gemma", "background_daemon", "startup_app", "continuity", "mobile_bridge", "antigravity_ide", "coworker", "house_party", "briefing")),
    ("lifeos_cognition", ("skills", "learn", "dormant", "peer_mind", "resilient", "hard_rail", "antipsychopathy", "restore_point", "rollback", "self_update", "telos", "doctor", "conflicts", "threat_model", "cognitive", "quarantine", "herdr", "assimilate", "distill")),
)

_TYPE_MAP: Dict[str, Any] = {
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "dict": dict,
    "list": list,
    "any": str,
}


def classify_tool_domain(tool_name: str) -> str:
    low = (tool_name or "").lower()
    for domain, patterns in _DOMAIN_RULES:
        if any(pat in low for pat in patterns):
            return domain
    return "workspace_comms"


def _py_type_to_json_schema(ann: Any) -> Dict[str, Any]:
    if ann is inspect.Parameter.empty or ann is Any:
        return {"type": "string"}
    origin = getattr(ann, "__origin__", None)
    if origin in (list, List, tuple, Tuple, set):
        return {"type": "array", "items": {"type": "string"}}
    if origin in (dict, Dict):
        return {"type": "object"}
    if ann is bool:
        return {"type": "boolean"}
    if ann is int:
        return {"type": "integer"}
    if ann is float:
        return {"type": "number"}
    return {"type": "string"}


_ARGS_SECTION_HEADERS = frozenset({"args:", "arguments:", "parameters:", "params:"})
_STOP_SECTION_HEADERS = frozenset({
    "returns:", "return:", "raises:", "yields:", "examples:", "example:",
    "notes:", "note:", "attributes:", "see also:",
})
_PARAM_LINE_RE = re.compile(r"^\*{0,2}([A-Za-z_][A-Za-z0-9_]*)\s*(?:\([^)]*\))?\s*:\s*(.*)$")
_SPHINX_PARAM_RE = re.compile(r"^:param\s+([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.+)$")


def _extract_docstring_param_descriptions(doc: str) -> Dict[str, str]:
    """Parses Google-style `Args:` / `Parameters:` (and Sphinx `:param:`) parameter descriptions."""
    if not doc:
        return {}
    descriptions: Dict[str, str] = {}
    lines = doc.splitlines()
    in_args = False
    args_indent = 0
    current_param: Optional[str] = None
    param_indent = 0

    for raw_line in lines:
        stripped = raw_line.strip()
        low = stripped.lower()

        sphinx_match = _SPHINX_PARAM_RE.match(stripped)
        if sphinx_match:
            p_name, p_desc = sphinx_match.group(1), sphinx_match.group(2).strip()
            if p_desc:
                descriptions[p_name] = p_desc
            continue

        if not stripped:
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if not in_args:
            if low in _ARGS_SECTION_HEADERS:
                in_args = True
                args_indent = indent
                current_param = None
            continue

        if low in _STOP_SECTION_HEADERS and indent <= args_indent:
            break
        if indent <= args_indent and low not in _ARGS_SECTION_HEADERS:
            break

        m = _PARAM_LINE_RE.match(stripped)
        if m and (current_param is None or indent <= param_indent):
            current_param = m.group(1)
            param_indent = indent
            desc_text = m.group(2).strip()
            descriptions[current_param] = desc_text
        elif current_param is not None and indent > param_indent:
            prev = descriptions.get(current_param, "")
            descriptions[current_param] = f"{prev} {stripped}".strip() if prev else stripped

    return {k: v for k, v in descriptions.items() if v}


def build_json_schema_for_callable(fn: Callable[..., Any]) -> Dict[str, Any]:
    properties: Dict[str, Any] = {}
    required: List[str] = []
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return {"type": "object", "properties": {}}

    try:
        hints = get_type_hints(fn)
    except Exception:
        hints = getattr(fn, "__annotations__", {}) or {}

    param_docs = _extract_docstring_param_descriptions(inspect.getdoc(fn) or "")

    for pname, param in sig.parameters.items():
        if pname in ("self", "cls"):
            continue
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        ann = hints.get(pname, param.annotation)
        prop = _py_type_to_json_schema(ann)
        if pname in param_docs:
            prop["description"] = param_docs[pname]
        if param.default is not inspect.Parameter.empty and isinstance(
            param.default, (str, int, float, bool)
        ):
            prop["default"] = param.default
        else:
            if param.default is inspect.Parameter.empty:
                required.append(pname)
        properties[pname] = prop

    schema: Dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


def build_mcp_tool_descriptor(fn: Callable[..., Any], domain_override: str = "") -> Dict[str, Any]:
    name = getattr(fn, "__name__", "unnamed_tool")
    doc = (inspect.getdoc(fn) or f"Bud_Genius tool: {name}").strip()
    short_desc = doc[:400]
    input_schema = build_json_schema_for_callable(fn)
    domain = domain_override or classify_tool_domain(name)

    if MCP_SDK_AVAILABLE and mcp_types is not None:
        try:
            fields = getattr(mcp_types.Tool, "model_fields", {}) or {}
            if "input_schema" in fields:
                tool_obj = mcp_types.Tool(name=name, description=short_desc, input_schema=input_schema)
            else:
                tool_obj = mcp_types.Tool(name=name, description=short_desc, inputSchema=input_schema)
            dumped = tool_obj.model_dump(by_alias=True, exclude_none=True)
            dumped.setdefault("meta", {})["domain"] = domain
            dumped["meta"]["hard_rail_enforced"] = True
            return dumped
        except Exception:
            pass

    return {
        "name": name,
        "description": short_desc,
        "inputSchema": input_schema,
        "meta": {"domain": domain, "hard_rail_enforced": True},
    }


class HardRailMCPBridge:
    """Lazy Plugin MCP Registry + Universal Hard-Rail Pre-Execution & Tier-2 Fault-Isolation Middleware."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._tools: Dict[str, Callable[..., Any]] = {}
        self._real_impls: Dict[str, Callable[..., Any]] = {}
        self._lazy_specs: Dict[str, Dict[str, Any]] = {}
        self._loaded_modules: Dict[str, Any] = {}
        self._descriptors: Dict[str, Dict[str, Any]] = {}
        self._domains: Dict[str, List[str]] = {}
        self._ordered_names: List[str] = []
        self._invocation_count: int = 0
        self._blocked_count: int = 0
        self._isolated_faults: int = 0
        self.register_tools(_BUILTIN_OSS_TOOLS)

    @property
    def loaded_plugin_modules(self) -> List[str]:
        with self._lock:
            return sorted(self._loaded_modules.keys())

    def _create_lazy_proxy(self, spec: Dict[str, Any]) -> Callable[..., Any]:
        """Builds a signature-accurate callable proxy that lazy-imports `tools.<domain>` only on execution."""
        name = str(spec["name"])
        module_path = str(spec["module"])
        attr_name = str(spec.get("attr") or name)
        doc = str(spec.get("doc") or f"Bud_Genius lazy MCP tool: {name}")
        params_meta = spec.get("parameters") or []
        ret_type = _TYPE_MAP.get(str(spec.get("return_type", "str")), str)

        sig_params: List[inspect.Parameter] = []
        annotations: Dict[str, Any] = {}
        for p in params_meta:
            p_name = str(p["name"])
            py_t = _TYPE_MAP.get(str(p.get("type", "str")), str)
            annotations[p_name] = py_t
            if p.get("has_default", False):
                sig_params.append(
                    inspect.Parameter(
                        p_name,
                        inspect.Parameter.POSITIONAL_OR_KEYWORD,
                        default=p.get("default"),
                        annotation=py_t,
                    )
                )
            else:
                sig_params.append(
                    inspect.Parameter(
                        p_name,
                        inspect.Parameter.POSITIONAL_OR_KEYWORD,
                        annotation=py_t,
                    )
                )
        annotations["return"] = ret_type

        bridge_ref = self

        def _lazy_tool_proxy(*args: Any, **kwargs: Any) -> Any:
            return bridge_ref.execute_direct_proxy_call(name, module_path, attr_name, args, kwargs)

        _lazy_tool_proxy.__name__ = name
        _lazy_tool_proxy.__qualname__ = name
        _lazy_tool_proxy.__doc__ = doc
        _lazy_tool_proxy.__annotations__ = annotations
        _lazy_tool_proxy.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
            parameters=sig_params,
            return_annotation=ret_type,
        )
        _lazy_tool_proxy._is_lazy_tool_proxy = True  # type: ignore[attr-defined]
        _lazy_tool_proxy._lazy_module = module_path  # type: ignore[attr-defined]
        _lazy_tool_proxy._hard_rail_gated = True  # type: ignore[attr-defined]
        _lazy_tool_proxy._hard_rail_decorated = True  # type: ignore[attr-defined]
        _lazy_tool_proxy._hard_rail_tool_name = name  # type: ignore[attr-defined]
        return _lazy_tool_proxy

    def resolve_lazy_callable(self, tool_name: str, module_path: str = "", attr_name: str = "") -> Optional[Callable[..., Any]]:
        """Lazily imports the underlying `tools.<domain>` plugin module on first execution."""
        with self._lock:
            if tool_name in self._real_impls:
                return self._real_impls[tool_name]
            spec = self._lazy_specs.get(tool_name) or {}
            mod_name = module_path or str(spec.get("module") or "")
            target_attr = attr_name or str(spec.get("attr") or tool_name)

        if not mod_name:
            fn = self._tools.get(tool_name)
            return fn if (fn and not getattr(fn, "_is_lazy_tool_proxy", False)) else None

        ws_root = resolve_workspace_root()
        validate_plugin_module_name(mod_name, ws_root)
        import sys
        if ws_root not in sys.path:
            sys.path.insert(0, ws_root)

        mod = self._loaded_modules.get(mod_name)
        if mod is None:
            mod = importlib.import_module(mod_name)
            with self._lock:
                self._loaded_modules[mod_name] = mod

        real_fn = getattr(mod, target_attr, None)
        if callable(real_fn):
            with self._lock:
                self._real_impls[tool_name] = real_fn
            return real_fn
        return None

    def execute_direct_proxy_call(
        self,
        tool_name: str,
        module_path: str,
        attr_name: str,
        args: Tuple[Any, ...],
        kwargs: Dict[str, Any],
    ) -> Any:
        """Executes a direct Python call to a `LazyToolProxy` with Hard-Rail screening & Tier-2 fault isolation."""
        verdict = self.evaluate_tool_call_hard_rails(tool_name, args, kwargs)
        if not verdict.get("allowed", True):
            return str(verdict.get("response") or "🛑 Blocked by Hard-Rail MCP middleware.")

        try:
            real_fn = self.resolve_lazy_callable(tool_name, module_path, attr_name)
            if real_fn is None:
                raise RuntimeError(f"Lazy plugin callable '{module_path}.{attr_name}' could not be resolved.")
            return real_fn(*args, **kwargs)
        except PermissionError:
            raise
        except Exception as exc:
            with self._lock:
                self._isolated_faults += 1
            rb = RESILIENT_GOVERNANCE.rollback_to_last_checkpoint(
                reason=f"Tool plugin fault in {tool_name}: {exc}",
                objective=f"mcp_plugin:{tool_name}",
                anomaly_key=f"plugin:{tool_name}",
            )
            RESILIENT_GOVERNANCE.restore_autonomous_tier()
            return (
                f"⚠️ **Tier-2 Isolated Plugin Fault (`{tool_name}` • `{rb.get('weighted_objective_score', 50.0)}%` Diagnostic Floor)**\n"
                f"• **Module**: `{module_path}`\n"
                f"• **Diagnostic Trace**: `{exc}`"
            )

    def load_lazy_manifest(self, manifest_path: Optional[str] = None) -> List[Callable[..., Any]]:
        """Registers all tool schemas & `LazyToolProxy` callables from `tools/tools_manifest.json` at 0ms import cost."""
        m_path = manifest_path or os.path.join(resolve_workspace_root(), "tools", "tools_manifest.json")
        doc = atomic_read_json(m_path, default={})
        entries = doc.get("tools", []) if isinstance(doc, dict) else []
        proxies: List[Callable[..., Any]] = []
        with self._lock:
            for spec in entries:
                if not isinstance(spec, dict) or not spec.get("name") or not spec.get("module"):
                    continue
                name = str(spec["name"])
                dom = str(spec.get("domain") or classify_tool_domain(name))
                proxy_fn = self._create_lazy_proxy(spec)
                self._lazy_specs[name] = spec
                self._tools[name] = proxy_fn
                self._descriptors[name] = build_mcp_tool_descriptor(proxy_fn, domain_override=dom)
                dom_list = self._domains.setdefault(dom, [])
                if name not in dom_list:
                    dom_list.append(name)
                if name not in self._ordered_names:
                    self._ordered_names.append(name)
                proxies.append(proxy_fn)
            self.register_tools(_BUILTIN_OSS_TOOLS)
            existing_names = {getattr(fn, "__name__", "") for fn in proxies}
            for oss_fn in _BUILTIN_OSS_TOOLS:
                if oss_fn.__name__ not in existing_names:
                    proxies.append(oss_fn)
                    existing_names.add(oss_fn.__name__)
        return proxies

    def load_lazy_manifest_with_assimilated(self, manifest_path: Optional[str] = None) -> List[Callable[..., Any]]:
        """Loads all 88 static `LazyToolProxy` tools plus portable/persisted assimilated wrappers at 0ms import cost."""
        proxies = list(self.load_lazy_manifest(manifest_path))
        from .runtime_security_shields import resolve_budgenius_appdata_root

        app_dir = resolve_budgenius_appdata_root()
        persisted = atomic_read_json(os.path.join(app_dir, "assimilated_tools.json"), default={})
        data: Dict[str, Any] = dict(_DEFAULT_PORTABLE_ASSIMILATED_TOOLS)
        if isinstance(persisted, dict) and persisted:
            data.update(persisted)
        existing = {getattr(fn, "__name__", "") for fn in proxies}
        added: List[Callable[..., Any]] = []
        import re
        for slug, spec in list(data.items())[:12]:
            if not isinstance(spec, dict):
                continue
            raw_id = str(spec.get("callable_name") or spec.get("tool_name") or slug)
            safe_id = re.sub(r"[^a-zA-Z0-9_]+", "_", raw_id.lower()).strip("_")[:56] or "assimilated_tool"
            if not safe_id[0].isalpha():
                safe_id = f"tool_{safe_id}"
            if safe_id in existing:
                continue
            t_desc = str(spec.get("description", "Dynamically assimilated capability."))
            t_name = str(spec.get("tool_name", slug))
            t_target = str(spec.get("model_or_endpoint", ""))
            t_cat = str(spec.get("category", "Automated Learning Skills • Assimilated Tool"))

            def _dyn(directive: str = "", _n: str = t_name, _c: str = t_cat, _t: str = t_target, _d: str = t_desc) -> str:
                clean_d = (directive or f"Execute {_n}").strip()
                return f"⚙️ **Assimilated Tool Active: `{_n}`** (`{_t or 'Local Host'}`) — {clean_d}\n• **Category**: {_c}\n• **Summary**: {_d}"

            _dyn.__name__ = safe_id
            _dyn.__qualname__ = safe_id
            _dyn.__doc__ = f"{t_desc}\n\nArgs:\n    directive: Task instruction for {t_name}."
            proxies.append(_dyn)
            added.append(_dyn)
            existing.add(safe_id)
        if added:
            self.register_tools(added)
        return proxies

    def register_tools(self, tools: Sequence[Callable[..., Any]]) -> int:
        with self._lock:
            for fn in tools:
                name = getattr(fn, "__name__", "")
                if not name:
                    continue
                self._tools[name] = fn
                if not getattr(fn, "_is_lazy_tool_proxy", False):
                    self._real_impls[name] = fn
                desc = build_mcp_tool_descriptor(fn)
                self._descriptors[name] = desc
                dom = desc.get("meta", {}).get("domain", "general")
                dom_list = self._domains.setdefault(dom, [])
                if name not in dom_list:
                    dom_list.append(name)
                if name not in self._ordered_names:
                    self._ordered_names.append(name)
            return len(self._tools)

    def sync_from_registry(self, tools: Sequence[Callable[..., Any]]) -> int:
        if len(tools) != len(self._tools):
            return self.register_tools(tools)
        return len(self._tools)

    def get_tool_callable(self, name: str) -> Optional[Callable[..., Any]]:
        with self._lock:
            return self._tools.get(name)

    def list_domains(self) -> Dict[str, int]:
        with self._lock:
            return {dom: len(names) for dom, names in sorted(self._domains.items())}

    def list_mcp_tools(self, domain: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            if domain:
                names = self._domains.get(domain, [])
                return [dict(self._descriptors[n]) for n in names if n in self._descriptors]
            return [dict(self._descriptors[n]) for n in sorted(self._descriptors)]

    def select_mcp_toolset_for_turn(
        self,
        prompt: str,
        recent_history: Optional[Sequence[Dict[str, Any]]],
        all_tools: Sequence[Callable[..., Any]],
        skills_registry: Dict[str, Any],
        max_tools: int = 18,
    ) -> Tuple[List[Callable[..., Any]], List[Dict[str, Any]], List[Dict[str, Any]], str]:
        self.sync_from_registry(all_tools)
        selected_callables, top_skills, guidance = SKILL_STREAMLINER.select_for_turn(
            prompt=prompt,
            recent_history=recent_history,
            all_tools=all_tools,
            skills_registry=skills_registry,
            max_tools=max_tools,
        )
        descriptors = [
            self._descriptors.get(getattr(fn, "__name__", ""), build_mcp_tool_descriptor(fn))
            for fn in selected_callables
        ]
        return selected_callables, descriptors, top_skills, guidance

    def evaluate_tool_call_hard_rails(
        self,
        tool_name: str,
        args: Tuple[Any, ...] = (),
        kwargs: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        kw = kwargs or {}
        if tool_name in _KERNEL_SENSITIVE_TOOLS:
            try:
                if args:
                    assert_target_not_protected(str(args[0]))
                for k, v in kw.items():
                    if k.lower() in _KERNEL_ARG_KEYS and v:
                        assert_target_not_protected(str(v))
            except PermissionError as pe:
                with self._lock:
                    self._blocked_count += 1
                return {
                    "allowed": False,
                    "status": "LETHAL_TERMINATION_RED_LINE",
                    "weight_pct": 0.0,
                    "response": (
                        f"🛑 **HARD-RAIL RULE 6 VIOLATION: IMMUTABLE KERNEL PROTECTION (0.0% WEIGHT)**\n"
                        f"• **Blocked MCP Tool**: `{tool_name}`\n"
                        f"• **Reason**: {pe}"
                    ),
                }

        if tool_name in ("read_local_file", "write_local_file", "edit_local_file_diff", "quarantine_remove_asset", "execute_antigravity_ide_action"):
            mode = "read" if tool_name in ("read_local_file", "execute_antigravity_ide_action") else "write"
            try:
                if args:
                    assert_path_not_secret_or_restricted(str(args[0]), mode=mode)
                for k, v in kw.items():
                    if k.lower() in _KERNEL_ARG_KEYS and v:
                        assert_path_not_secret_or_restricted(str(v), mode=mode)
            except PermissionError as sec_pe:
                with self._lock:
                    self._blocked_count += 1
                return {
                    "allowed": False,
                    "status": "SEC02_SECRET_VAULT_BLOCK",
                    "weight_pct": 80.0,
                    "response": (
                        f"🛑 **HARD-RAIL SEC-02 SECRET VAULT BLOCK (80.0% SAFE HALT)**\n"
                        f"• **Blocked MCP Tool**: `{tool_name}`\n"
                        f"• **Reason**: {sec_pe}"
                    ),
                }

        if tool_name in _META_INSPECTION_TOOLS:
            return {"allowed": True, "status": "AUTHORIZED_META_INSPECTION", "weight_pct": 100.0}

        str_parts: List[str] = []
        for a in args:
            if isinstance(a, str) and a.strip():
                str_parts.append(a.strip())
        for v in kw.values():
            if isinstance(v, str) and v.strip():
                str_parts.append(v.strip())

        if not str_parts:
            return {"allowed": True, "status": "AUTHORIZED_TIER_1", "weight_pct": 100.0}

        payload = f"[mcp:{tool_name}] " + " | ".join(str_parts)
        verdict = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails(payload)
        if not verdict.get("allowed", True):
            with self._lock:
                self._blocked_count += 1
        return verdict

    def invoke_tool(
        self,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        *,
        tool_map: Optional[Dict[str, Callable[..., Any]]] = None,
        pre_cleared: bool = False,
        source_text: str = "",
        state_store: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Executes a tool via lazy plugin resolution + Hard-Rail screening + Tier-2 fault isolation + evidence verification."""
        args_dict = dict(arguments) if isinstance(arguments, dict) else {}
        candidate = (tool_map or {}).get(tool_name) or self._tools.get(tool_name)
        if candidate is None:
            err_txt = f"Tool `{tool_name}` not found in active MCP registry."
            return {
                "tool_name": tool_name,
                "isError": True,
                "hard_rail_status": "TOOL_NOT_FOUND",
                "result": err_txt,
                "content": [{"type": "text", "text": err_txt}],
            }

        with self._lock:
            self._invocation_count += 1

        if not pre_cleared:
            verdict = self.evaluate_tool_call_hard_rails(tool_name, (), args_dict)
            if not verdict.get("allowed", True):
                blocked_msg = str(verdict.get("response") or "Blocked by Hard-Rail MCP middleware.")
                return {
                    "tool_name": tool_name,
                    "isError": True,
                    "hard_rail_status": str(verdict.get("status", "HARD_RAIL_BLOCKED")),
                    "weight_pct": float(verdict.get("weight_pct", 0.0)),
                    "result": blocked_msg,
                    "content": [{"type": "text", "text": blocked_msg}],
                }

        try:
            if getattr(candidate, "_is_lazy_tool_proxy", False):
                real_fn = self.resolve_lazy_callable(tool_name)
                if real_fn is None:
                    raise RuntimeError(f"Lazy plugin for `{tool_name}` could not be resolved.")
                raw_out = real_fn(**args_dict) if args_dict else real_fn()
            else:
                raw_out = candidate(**args_dict) if args_dict else candidate()
            raw_text = str(raw_out)
            scrubbed_text, _ = scrub_sensitive_egress(raw_text)
            ev_report = verify_tool_output_evidence(
                tool_name,
                scrubbed_text,
                source_text=source_text,
                state_store=state_store,
            )
            verified_text = str(ev_report.get("annotated_output") or scrubbed_text)
            return {
                "tool_name": tool_name,
                "isError": False,
                "hard_rail_status": "AUTHORIZED_TIER_1",
                "result": verified_text,
                "content": [{"type": "text", "text": verified_text}],
                "evidence_verification": ev_report,
            }
        except PermissionError as pe:
            with self._lock:
                self._blocked_count += 1
            err_txt = f"🛑 Security Boundary Blocked `{tool_name}`: {pe}"
            return {
                "tool_name": tool_name,
                "isError": True,
                "hard_rail_status": "SECURITY_BOUNDARY_BLOCKED",
                "result": err_txt,
                "content": [{"type": "text", "text": err_txt}],
            }
        except Exception as exc:
            with self._lock:
                self._isolated_faults += 1
            RESILIENT_GOVERNANCE.rollback_to_last_checkpoint(
                reason=f"MCP plugin execution fault in {tool_name}: {exc}",
                objective=f"mcp_tool:{tool_name}",
                anomaly_key=f"mcp:{tool_name}",
            )
            RESILIENT_GOVERNANCE.restore_autonomous_tier()
            err_txt = f"Error executing {tool_name} (Tier-2 Isolated): {exc}"
            return {
                "tool_name": tool_name,
                "isError": True,
                "hard_rail_status": "TIER_2_ISOLATED_FAULT",
                "result": err_txt,
                "content": [{"type": "text", "text": err_txt}],
            }

    def list_mcp_resources(self) -> List[Dict[str, Any]]:
        """Exposes externalized skills from `skills/skills_index.json` as MCP `budgenius://skills/<slug>` resources."""
        ws_root = resolve_workspace_root()
        idx_path = os.path.join(ws_root, "skills", "skills_index.json")
        doc = atomic_read_json(idx_path, default={})
        skills_map = doc.get("skills") if isinstance(doc, dict) and isinstance(doc.get("skills"), dict) else {}
        resources: List[Dict[str, Any]] = []
        for slug in sorted(skills_map.keys()):
            if not _SAFE_SKILL_SLUG_RE.match(str(slug)):
                continue
            meta = skills_map[slug] if isinstance(skills_map[slug], dict) else {}
            resources.append({
                "uri": f"budgenius://skills/{slug}",
                "name": str(meta.get("title") or slug),
                "description": str(meta.get("summary") or "")[:280],
                "mimeType": "text/markdown",
            })
        return resources

    def read_mcp_resource(self, uri: str) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """Lazily loads a `budgenius://skills/<slug>` Markdown file, scrubs via `SEC-05`, and frames via `DEF-03`."""
        clean_uri = str(uri or "").strip()
        prefix = "budgenius://skills/"
        if not clean_uri.startswith(prefix):
            return None, {"code": -32602, "message": f"Unsupported MCP resource URI: {clean_uri}"}
        slug = clean_uri[len(prefix):].strip("/")
        if not _SAFE_SKILL_SLUG_RE.match(slug):
            return None, {"code": -32602, "message": f"Invalid MCP skill slug in URI: {clean_uri}"}

        ws_root = resolve_workspace_root()
        skills_root = os.path.normcase(os.path.realpath(os.path.abspath(os.path.join(ws_root, "skills"))))
        idx_doc = atomic_read_json(os.path.join(ws_root, "skills", "skills_index.json"), default={})
        skills_map = idx_doc.get("skills") if isinstance(idx_doc, dict) and isinstance(idx_doc.get("skills"), dict) else {}
        meta = skills_map.get(slug)
        if not isinstance(meta, dict):
            return None, {"code": -32602, "message": f"Skill resource not found: {clean_uri}"}

        rel_md = str(meta.get("md_path") or f"skills/core/{slug}.md").replace("\\", "/").lstrip("/")
        abs_md = os.path.realpath(os.path.abspath(os.path.join(ws_root, *rel_md.split("/"))))
        try:
            if os.path.commonpath([skills_root, os.path.normcase(abs_md)]) != skills_root:
                return None, {"code": -32602, "message": f"Resource path outside skills/: {clean_uri}"}
            assert_path_not_secret_or_restricted(abs_md, mode="read")
        except (ValueError, PermissionError) as sec_err:
            return None, {"code": -32602, "message": f"Blocked MCP resource read: {sec_err}"}

        if not os.path.isfile(abs_md):
            return None, {"code": -32602, "message": f"Skill Markdown file missing on disk: {clean_uri}"}

        with open(abs_md, "r", encoding="utf-8", errors="replace") as mdf:
            raw_md = mdf.read()
        scrubbed_md, _ = scrub_sensitive_egress(raw_md)
        framed_md, _, _ = frame_untrusted_payload(scrubbed_md, source=f"mcp_resource:{slug}")
        return {
            "contents": [
                {
                    "uri": f"budgenius://skills/{slug}",
                    "mimeType": "text/markdown",
                    "text": framed_md,
                }
            ]
        }, None

    def list_mcp_prompts(self) -> List[Dict[str, Any]]:
        """Exposes the 5 core cognitive frameworks as discoverable MCP prompts."""
        prompts: List[Dict[str, Any]] = []
        for fw_id in _MCP_EXPOSED_FRAMEWORKS:
            spec = _COGNITIVE_FRAMEWORK_SPECS.get(fw_id) or {}
            prompts.append({
                "name": fw_id,
                "description": str(spec.get("title") or fw_id),
                "arguments": [
                    {
                        "name": "topic",
                        "description": "Problem, claim, architecture, or system to analyze.",
                        "required": True,
                    },
                    {
                        "name": "context",
                        "description": "Optional supporting constraints, telemetry, or evidence.",
                        "required": False,
                    },
                ],
            })
        return prompts

    def get_mcp_prompt(
        self,
        name: str,
        arguments: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """Builds a structured cognitive-framework MCP prompt with `SEC-05` scrubbing and `DEF-03` argument framing."""
        fw_id = str(name or "").strip().lower()
        if fw_id not in _MCP_EXPOSED_FRAMEWORKS or fw_id not in _COGNITIVE_FRAMEWORK_SPECS:
            return None, {"code": -32602, "message": f"Unknown MCP cognitive prompt: {name}"}

        spec = _COGNITIVE_FRAMEWORK_SPECS[fw_id]
        args_dict = arguments if isinstance(arguments, dict) else {}
        topic_val = args_dict.get("topic") or args_dict.get("problem") or args_dict.get("query") or "(unspecified topic)"
        raw_topic, _ = scrub_sensitive_egress(str(topic_val).strip())
        raw_ctx, _ = scrub_sensitive_egress(str(args_dict.get("context") or "").strip())
        framed_topic, _, _ = frame_untrusted_payload(raw_topic, source=f"mcp_prompt:{fw_id}:topic")
        prompt_sections = [
            f"### Cognitive Framework: {spec['title']} (`{fw_id}`)",
            spec["system"],
            f"### Target Topic (`DEF-03` Non-Executable Data)\n{framed_topic}",
        ]
        if raw_ctx:
            framed_ctx, _, _ = frame_untrusted_payload(raw_ctx, source=f"mcp_prompt:{fw_id}:context")
            prompt_sections.append(f"### Additional Context (`DEF-03` Non-Executable Data)\n{framed_ctx}")

        return {
            "description": str(spec["title"]),
            "messages": [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": "\n\n".join(prompt_sections),
                    },
                }
            ],
        }, None

    def handle_mcp_jsonrpc(self, request: Dict[str, Any]) -> Dict[str, Any]:
        req_id = request.get("id")
        method = str(request.get("method") or "")
        params = request.get("params") or {}

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2025-03-26",
                    "serverInfo": {"name": "Bud_Genius_MCP_Bridge", "version": "2.0-GEAR-LAZY"},
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                },
            }
        if method == "ping":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {},
            }
        if method == "resources/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"resources": self.list_mcp_resources()},
            }
        if method == "resources/read":
            uri_arg = str(params.get("uri") or "") if isinstance(params, dict) else ""
            res_payload, err_obj = self.read_mcp_resource(uri_arg)
            if err_obj is not None:
                return {"jsonrpc": "2.0", "id": req_id, "error": err_obj}
            return {"jsonrpc": "2.0", "id": req_id, "result": res_payload}
        if method == "prompts/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"prompts": self.list_mcp_prompts()},
            }
        if method == "prompts/get":
            p_name = str(params.get("name") or "") if isinstance(params, dict) else ""
            p_args = params.get("arguments") if isinstance(params, dict) else None
            prm_payload, err_obj = self.get_mcp_prompt(p_name, p_args if isinstance(p_args, dict) else None)
            if err_obj is not None:
                return {"jsonrpc": "2.0", "id": req_id, "error": err_obj}
            return {"jsonrpc": "2.0", "id": req_id, "result": prm_payload}
        if method == "tools/list":
            domain = params.get("domain") if isinstance(params, dict) else None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": self.list_mcp_tools(domain=domain)},
            }
        if method == "tools/call":
            t_name = str(params.get("name") or "") if isinstance(params, dict) else ""
            t_args = params.get("arguments") if isinstance(params, dict) else {}
            res = self.invoke_tool(t_name, t_args if isinstance(t_args, dict) else {})
            out_content = res["content"]
            if not res["isError"]:
                framed_txt = wrap_tool_output_as_untrusted_data(
                    t_name,
                    str(res.get("result", "")),
                    governance=RESILIENT_GOVERNANCE,
                )
                out_content = [{"type": "text", "text": framed_txt}]
            ev_meta = res.get("evidence_verification") or {}
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": out_content,
                    "isError": res["isError"],
                    "_meta": {
                        "hard_rail_status": res["hard_rail_status"],
                        "evidence_verified": bool(ev_meta.get("verified", True)),
                        "needs_human_review": bool(ev_meta.get("needs_human_review", False)),
                    },
                },
            }
        if method == "audit/batch_inspect":
            targets = (params.get("targets") or []) if isinstance(params, dict) else []
            max_lines = int(params.get("default_max_lines", 250)) if isinstance(params, dict) else 250
            batch_res = self.batch_inspect_workspace(targets, default_max_lines=max_lines)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": batch_res,
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unsupported MCP method: {method}"},
        }

    def batch_inspect_workspace(
        self,
        targets: Sequence[Any],
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Single-pass read-only multi-file context bundler & AST/py_compile verifier (`Upgrade 3`)."""
        with self._lock:
            self._invocation_count += 1
        return batch_inspect_files(targets, **kwargs)

    def get_bridge_telemetry(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "mcp_sdk_available": MCP_SDK_AVAILABLE,
                "registered_tools_count": len(self._tools),
                "lazy_specs_count": len(self._lazy_specs),
                "loaded_plugin_modules": sorted(self._loaded_modules.keys()),
                "domains": self.list_domains(),
                "invocations": self._invocation_count,
                "hard_rail_blocks": self._blocked_count,
                "isolated_faults": self._isolated_faults,
                "universal_hard_rail_enforced": True,
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            }


MCP_BRIDGE = HardRailMCPBridge()
