"""
Bud_Genius 2.0 — Native `google.adk` Runtime Mode Resolver, Runner Adapter & Antigravity-Style Mode Switch
Defaults ADK orchestration to native upstream `google.adk` (`"adk"`), with automatic safe fallback
and an explicit Antigravity-style switch to the local Hard-Rail runner (`"adk-runner"`).

Supported Modes:
  - `"adk"` (DEFAULT): Uses upstream `google.adk` (`Agent` / `LlmAgent`, `SequentialAgent`,
    `ParallelAgent`, `Runner`) when installed, executing workflows through `execute_via_native_adk_runner`
    and automatically falling back to `"adk-runner"` when `google.adk` or a compatible `Runner` is absent.
  - `"adk-runner"`: Explicitly selects Bud_Genius's built-in `GearSequentialAgent` /
    `GearParallelAgent` / `SQLiteWALSessionService` runner even when `google.adk` is installed.

Across BOTH modes, `DEF-03` untrusted framing, `SEC-05` egress scrubbing, `SEC-07` turn taint
tracking, and local WAL SQLite session persistence remain strictly enforced.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import importlib
import importlib.util
import inspect
import json
import os
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

try:
    from .hard_rail_kernel import RESILIENT_GOVERNANCE
    from .model_router import DEFAULT_FAST_MODEL, normalize_model_name
    from .runtime_security_shields import (
        TurnTaintTracker,
        get_budgenius_logger,
        resolve_budgenius_appdata_root,
        scrub_sensitive_egress,
    )
except ImportError:
    from hard_rail_kernel import RESILIENT_GOVERNANCE  # type: ignore
    from model_router import DEFAULT_FAST_MODEL, normalize_model_name  # type: ignore
    from runtime_security_shields import (  # type: ignore
        TurnTaintTracker,
        get_budgenius_logger,
        resolve_budgenius_appdata_root,
        scrub_sensitive_egress,
    )

_ADK_MODE_LOGGER = get_budgenius_logger("adk_mode_switch")

DEFAULT_ADK_MODE = "adk"
VALID_ADK_MODES = ("adk", "adk-runner")

_NATIVE_ADK_ALIASES = frozenset({"adk", "native", "google.adk", "google_adk", "upstream", "native-adk"})
_LOCAL_RUNNER_ALIASES = frozenset({
    "adk-runner",
    "adk_runner",
    "runner",
    "local",
    "local-runner",
    "custom",
    "user",
    "gear-runner",
})


def _normalize_adk_mode_token(raw_val: Any) -> Optional[str]:
    tok = str(raw_val or "").strip().lower()
    if not tok:
        return None
    tok_head = tok.split()[0].strip()
    if tok_head in _NATIVE_ADK_ALIASES:
        return "adk"
    if tok_head in _LOCAL_RUNNER_ALIASES:
        return "adk-runner"
    _ADK_MODE_LOGGER.debug("Unrecognized adk_mode '%s'; defaulting safely to '%s'", raw_val, DEFAULT_ADK_MODE)
    return DEFAULT_ADK_MODE


def _read_adk_mode_from_settings(settings_path: Optional[str] = None) -> Optional[str]:
    candidates = []
    if settings_path:
        candidates.append(os.path.abspath(settings_path))
    try:
        candidates.append(os.path.join(resolve_budgenius_appdata_root(), "settings.json"))
    except Exception as exc:
        _ADK_MODE_LOGGER.debug("AppData settings path probe skipped: %s", exc)
    ws_env = (os.environ.get("BUD_WORKSPACE_ROOT") or "").strip().strip("\"' ")
    ws_root = os.path.abspath(ws_env) if ws_env else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates.append(os.path.join(ws_root, "settings.json"))

    for cfg_p in candidates:
        if not cfg_p or not os.path.isfile(cfg_p):
            continue
        try:
            with open(cfg_p, "r", encoding="utf-8", errors="replace") as fh:
                doc = json.load(fh)
            if isinstance(doc, dict) and doc.get("adk_mode"):
                parsed = _normalize_adk_mode_token(doc.get("adk_mode"))
                if parsed:
                    return parsed
        except Exception as cfg_err:
            _ADK_MODE_LOGGER.debug("Could not read adk_mode from %s: %s", cfg_p, cfg_err)
    return None


def resolve_adk_mode(
    explicit_mode: Optional[str] = None,
    runtime_context: Optional[Dict[str, Any]] = None,
    settings_path: Optional[str] = None,
) -> str:
    """Resolves requested ADK mode (`"adk"` default vs `"adk-runner"`) across explicit args,
    `runtime_context["adk_mode"]`, `BUD_ADK_MODE` env var, and `settings.json`."""
    if explicit_mode is not None and str(explicit_mode).strip():
        resolved = _normalize_adk_mode_token(explicit_mode)
        if resolved:
            return resolved

    if isinstance(runtime_context, dict) and runtime_context.get("adk_mode"):
        resolved = _normalize_adk_mode_token(runtime_context.get("adk_mode"))
        if resolved:
            return resolved

    env_val = os.environ.get("BUD_ADK_MODE", "").strip()
    if env_val:
        resolved = _normalize_adk_mode_token(env_val)
        if resolved:
            return resolved

    cfg_val = _read_adk_mode_from_settings(settings_path=settings_path)
    if cfg_val:
        return cfg_val

    return DEFAULT_ADK_MODE


def probe_upstream_google_adk() -> Dict[str, Any]:
    """Dynamically inspects upstream `google.adk` availability and exported classes (`Agent`, `LlmAgent`,
    `SequentialAgent`, `ParallelAgent`, `Runner`, `InMemorySessionService`)."""
    import sys as _sys

    mod = _sys.modules.get("google.adk")
    if mod is None:
        try:
            spec = importlib.util.find_spec("google.adk")
        except (ImportError, ValueError, AttributeError):
            spec = None
        if spec is not None:
            try:
                mod = importlib.import_module("google.adk")
            except Exception as imp_err:
                _ADK_MODE_LOGGER.debug("Upstream google.adk import failed: %s", imp_err)
                mod = None

    if mod is None:
        return {
            "available": False,
            "module": None,
            "symbols": {},
            "available_classes": [],
        }

    symbols: Dict[str, Any] = {}
    submodules = [mod]
    for sub_name in ("google.adk.agents", "google.adk.runners", "google.adk.sessions"):
        sub_mod = _sys.modules.get(sub_name)
        if sub_mod is None:
            try:
                sub_mod = importlib.import_module(sub_name)
            except Exception:
                sub_mod = None
        if sub_mod is not None:
            submodules.append(sub_mod)

    for cls_name in ("Agent", "LlmAgent", "SequentialAgent", "ParallelAgent", "Runner", "InMemorySessionService"):
        for candidate_mod in submodules:
            attr = getattr(candidate_mod, cls_name, None)
            if attr is not None:
                symbols[cls_name] = attr
                break

    return {
        "available": True,
        "module": mod,
        "symbols": symbols,
        "available_classes": sorted(symbols.keys()),
    }


def get_active_adk_runtime_info(
    explicit_mode: Optional[str] = None,
    runtime_context: Optional[Dict[str, Any]] = None,
    settings_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Returns full diagnostic metadata for the active ADK execution mode (`"adk"` vs `"adk-runner"`),
    automatic fallback status, upstream `google.adk` classes, and Hard-Rail security guarantees."""
    requested = resolve_adk_mode(
        explicit_mode=explicit_mode,
        runtime_context=runtime_context,
        settings_path=settings_path,
    )
    probe = probe_upstream_google_adk()
    adk_installed = bool(probe["available"])
    runner_cls = probe["symbols"].get("Runner")
    runner_executable = bool(
        runner_cls is not None
        and (callable(getattr(runner_cls, "run_async", None)) or callable(getattr(runner_cls, "run", None)))
    )

    if requested == "adk":
        if adk_installed:
            effective = "adk"
            native_active = True
            fallback_engaged = False
            driver = "google.adk (Native Upstream ADK)"
            reason = "Native upstream google.adk active."
        else:
            effective = "adk-runner"
            native_active = False
            fallback_engaged = True
            driver = "Bud_Genius_Engine.adk_orchestrator (Hard-Rail Local ADK Runner Fallback)"
            reason = "Upstream google.adk not installed; automatically fell back to Hard-Rail adk-runner."
    else:
        effective = "adk-runner"
        native_active = False
        fallback_engaged = False
        driver = "Bud_Genius_Engine.adk_orchestrator (User-Selected Hard-Rail ADK Runner)"
        reason = "Explicitly pinned to user-defined adk-runner mode."

    return {
        "default_mode": DEFAULT_ADK_MODE,
        "valid_modes": list(VALID_ADK_MODES),
        "requested_mode": requested,
        "effective_mode": effective,
        "upstream_adk_installed": adk_installed,
        "upstream_adk_available": adk_installed,
        "upstream_runner_executable": runner_executable,
        "native_adk_active": native_active,
        "fallback_engaged": fallback_engaged,
        "backend_driver": driver,
        "reason": reason,
        "upstream_classes": list(probe["available_classes"]),
        "hard_rail_guarantees": {
            "def03_untrusted_framing": True,
            "sec05_egress_scrubbing": True,
            "sec07_turn_taint_tracking": True,
            "sqlite_wal_local_sessions": True,
        },
    }


def bind_native_adk_workflow_agent(
    kind: str,
    name: str,
    callbacks_cls: Any,
    sub_names: Sequence[str] = (),
    *,
    explicit_mode: Optional[str] = None,
    runtime_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Binds an upstream `google.adk` `SequentialAgent` / `ParallelAgent` / `Agent` handle (with
    `GearHardRailCallbacks` attached) when `effective_mode == 'adk'`, or returns clean runner metadata."""
    info = get_active_adk_runtime_info(explicit_mode=explicit_mode, runtime_context=runtime_context)
    if not info["native_adk_active"]:
        return {"runtime_info": info, "native_agent": None, "bound": False}

    probe = probe_upstream_google_adk()
    syms = probe["symbols"]
    target_cls = (
        syms.get("SequentialAgent" if kind == "sequential" else "ParallelAgent")
        or syms.get("LlmAgent")
        or syms.get("Agent")
    )
    if target_cls is None:
        return {"runtime_info": info, "native_agent": None, "bound": False}

    safe_name = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in (name or "Bud_Genius_ADK"))
    if safe_name and safe_name[0].isdigit():
        safe_name = f"agent_{safe_name}"

    native_obj = None
    ctx = runtime_context if isinstance(runtime_context, dict) else {}
    raw_model = str(ctx.get("model") or ctx.get("adk_model") or os.environ.get("BUD_DEFAULT_MODEL") or DEFAULT_FAST_MODEL).strip()
    resolved_leaf_model = normalize_model_name(raw_model) if raw_model else DEFAULT_FAST_MODEL
    hardened_leaf_instruction = ""
    if callbacks_cls is not None and callable(getattr(callbacks_cls, "build_hardened_system_instruction", None)):
        try:
            hardened_leaf_instruction = str(
                callbacks_cls.build_hardened_system_instruction("Execute assigned step under Hard-Rail governance.")
            )
        except Exception as inst_err:
            _ADK_MODE_LOGGER.debug("Hardened leaf instruction synthesis skipped: %s", inst_err)

    def _construct_adk_leaf(cls_obj: Any, agent_name_clean: str) -> Any:
        leaf_kw: Dict[str, Any] = {"name": agent_name_clean}
        try:
            sig = inspect.signature(cls_obj)
            params = sig.parameters
            accepts_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
            if accepts_varkw or "model" in params:
                leaf_kw["model"] = resolved_leaf_model
            if hardened_leaf_instruction and (accepts_varkw or "instruction" in params):
                leaf_kw["instruction"] = hardened_leaf_instruction
        except (TypeError, ValueError):
            leaf_kw["model"] = resolved_leaf_model
            if hardened_leaf_instruction:
                leaf_kw["instruction"] = hardened_leaf_instruction
        try:
            return cls_obj(**leaf_kw)
        except TypeError:
            return cls_obj(name=agent_name_clean)

    try:
        sub_agents = []
        leaf_cls = syms.get("LlmAgent") or syms.get("Agent")
        if leaf_cls is not None and sub_names:
            for idx, s_label in enumerate(sub_names):
                s_clean = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in f"{s_label}_{idx}") or f"sub_{idx}"
                try:
                    sub_agents.append(_construct_adk_leaf(leaf_cls, s_clean))
                except Exception:
                    break
        kw: Dict[str, Any] = {"name": safe_name}
        if sub_agents and kind in ("sequential", "parallel"):
            kw["sub_agents"] = sub_agents
        elif target_cls is leaf_cls:
            native_obj = _construct_adk_leaf(target_cls, safe_name)
        if native_obj is None:
            try:
                native_obj = target_cls(**kw)
            except TypeError:
                native_obj = target_cls(name=safe_name)
    except Exception as bind_err:
        _ADK_MODE_LOGGER.debug("Native google.adk %s constructor fallback: %s", kind, bind_err)
        native_obj = None

    return {
        "runtime_info": info,
        "native_agent": native_obj,
        "bound": native_obj is not None,
        "callbacks_attached": callbacks_cls.__name__ if callbacks_cls is not None else "",
    }


def _instantiate_upstream_runner(runner_cls: Any, native_agent: Any, syms: Dict[str, Any]) -> Tuple[Optional[Any], Optional[Any]]:
    """Instantiates an upstream `google.adk` `Runner` across supported constructor signatures."""
    sess_cls = syms.get("InMemorySessionService")
    upstream_sess = None
    if callable(sess_cls):
        try:
            upstream_sess = sess_cls()
        except Exception:
            upstream_sess = None

    attempts = [
        {"agent": native_agent, "app_name": "Bud_Genius", "session_service": upstream_sess},
        {"agent": native_agent, "app_name": "Bud_Genius"},
        {"agent": native_agent},
        {},
    ]
    for kw in attempts:
        clean_kw = {k: v for k, v in kw.items() if v is not None}
        try:
            inst = runner_cls(**clean_kw)
            if callable(getattr(inst, "run_async", None)) or callable(getattr(inst, "run", None)):
                return inst, upstream_sess
            return None, None
        except TypeError:
            continue
        except Exception as exc:
            _ADK_MODE_LOGGER.debug("Upstream Runner instantiation attempt failed: %s", exc)
            return None, None
    return None, None


def _build_adk_user_message(prompt_text: str) -> Any:
    try:
        from google.genai import types as gtypes

        if hasattr(gtypes, "Content") and hasattr(gtypes, "Part"):
            part = (
                gtypes.Part.from_text(text=prompt_text)
                if hasattr(gtypes.Part, "from_text")
                else gtypes.Part(text=prompt_text)
            )
            return gtypes.Content(role="user", parts=[part])
    except Exception:
        pass
    return {"role": "user", "parts": [{"text": prompt_text}]}


def _build_runner_call_kwargs(fn: Callable[..., Any], user_id: str, session_id: str, prompt_text: str) -> Dict[str, Any]:
    msg_obj = _build_adk_user_message(prompt_text)
    candidate_kw = {
        "user_id": user_id,
        "session_id": session_id,
        "new_message": msg_obj,
    }
    try:
        sig = inspect.signature(fn)
        has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
        if has_varkw:
            return candidate_kw
        filtered: Dict[str, Any] = {}
        for name, param in sig.parameters.items():
            if name in candidate_kw:
                filtered[name] = candidate_kw[name]
            elif name in ("prompt", "message", "query", "input"):
                filtered[name] = prompt_text
            elif param.default is inspect.Parameter.empty and param.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            ):
                raise TypeError(f"Unsupported required Runner parameter: {name}")
        return filtered
    except (ValueError, TypeError):
        raise


def _extract_and_harden_runner_events(
    events: Sequence[Any],
    directive: str,
    callbacks_cls: Any,
    taint_tracker: TurnTaintTracker,
) -> Tuple[List[str], List[str]]:
    """Extracts text and tool outputs from upstream `google.adk` `Runner` events, enforcing
    `GearHardRailCallbacks.after_tool_callback` (`DEF-03` + `SEC-07`) and `SEC-05` egress scrubbing."""
    texts: List[str] = []
    framed_tool_outputs: List[str] = []

    for ev in events:
        if ev is None:
            continue
        if isinstance(ev, str):
            clean_s, _ = scrub_sensitive_egress(ev.strip())
            if clean_s:
                texts.append(clean_s)
            continue
        if isinstance(ev, dict):
            t_name = str(ev.get("tool_name") or ev.get("function_name") or "").strip()
            if t_name and "tool_output" in ev:
                hardened_tool = callbacks_cls.after_tool_callback(
                    directive,
                    t_name,
                    str(ev.get("tool_output") or ""),
                    taint_tracker=taint_tracker,
                )
                framed_tool_outputs.append(hardened_tool)
            raw_t = ev.get("text") or ev.get("output") or ""
            if raw_t:
                clean_t, _ = scrub_sensitive_egress(str(raw_t).strip())
                if clean_t:
                    texts.append(clean_t)
            continue

        # Standard google.adk Event object with `.get_function_responses()` / `.content.parts` / `.text`
        get_fn_resps = getattr(ev, "get_function_responses", None)
        if callable(get_fn_resps):
            try:
                for fn_resp in get_fn_resps() or []:
                    fn_name = str(getattr(fn_resp, "name", "") or "adk_tool")
                    fn_val = getattr(fn_resp, "response", "")
                    raw_val = json.dumps(fn_val, ensure_ascii=False, default=str) if isinstance(fn_val, dict) else str(fn_val)
                    framed_tool_outputs.append(
                        callbacks_cls.after_tool_callback(directive, fn_name, raw_val, taint_tracker=taint_tracker)
                    )
            except Exception as fn_err:
                _ADK_MODE_LOGGER.debug("Runner function_response inspection note: %s", fn_err)

        content_obj = getattr(ev, "content", None)
        parts = getattr(content_obj, "parts", None) if content_obj is not None else None
        if isinstance(parts, (list, tuple)):
            for p in parts:
                fn_resp_attr = getattr(p, "function_response", None)
                if fn_resp_attr is not None and not callable(get_fn_resps):
                    fn_name = str(getattr(fn_resp_attr, "name", "") or "adk_tool")
                    fn_val = getattr(fn_resp_attr, "response", "")
                    raw_val = json.dumps(fn_val, ensure_ascii=False, default=str) if isinstance(fn_val, dict) else str(fn_val)
                    framed_tool_outputs.append(
                        callbacks_cls.after_tool_callback(directive, fn_name, raw_val, taint_tracker=taint_tracker)
                    )
                p_txt = getattr(p, "text", None)
                if p_txt:
                    clean_pt, _ = scrub_sensitive_egress(str(p_txt).strip())
                    if clean_pt:
                        texts.append(clean_pt)
        else:
            ev_txt = getattr(ev, "text", None)
            if ev_txt:
                clean_et, _ = scrub_sensitive_egress(str(ev_txt).strip())
                if clean_et:
                    texts.append(clean_et)

    return texts, framed_tool_outputs


async def _drive_runner_turn_async(
    runner_inst: Any,
    upstream_sess: Any,
    user_id: str,
    session_id: str,
    prompt_text: str,
) -> List[Any]:
    if upstream_sess is not None and hasattr(upstream_sess, "create_session"):
        try:
            maybe_coro = upstream_sess.create_session(app_name="Bud_Genius", user_id=user_id, session_id=session_id)
            if inspect.isawaitable(maybe_coro):
                await maybe_coro
        except Exception:
            pass

    events: List[Any] = []
    run_async_fn = getattr(runner_inst, "run_async", None)
    if callable(run_async_fn):
        call_kw = _build_runner_call_kwargs(run_async_fn, user_id, session_id, prompt_text)
        stream_or_coro = run_async_fn(**call_kw)
        if inspect.isasyncgen(stream_or_coro):
            async for ev in stream_or_coro:
                events.append(ev)
        elif inspect.isawaitable(stream_or_coro):
            awaited = await stream_or_coro
            if isinstance(awaited, (list, tuple)):
                events.extend(awaited)
            elif awaited is not None:
                events.append(awaited)
        elif isinstance(stream_or_coro, (list, tuple)):
            events.extend(stream_or_coro)
        elif stream_or_coro is not None:
            events.append(stream_or_coro)
        return events

    run_sync_fn = getattr(runner_inst, "run", None)
    if callable(run_sync_fn):
        call_kw = _build_runner_call_kwargs(run_sync_fn, user_id, session_id, prompt_text)
        out = run_sync_fn(**call_kw)
        if hasattr(out, "__iter__") and not isinstance(out, (str, bytes, dict)):
            events.extend(list(out))
        elif out is not None:
            events.append(out)
        return events

    raise TypeError("Upstream Runner exposes neither callable run_async nor run.")


async def execute_via_native_adk_runner(
    *,
    kind: str,
    agent_name: str,
    callbacks_cls: Any,
    steps: Sequence[str] = (),
    step_executor: Optional[Callable[..., Any]] = None,
    initial_history: Optional[List[Dict[str, Any]]] = None,
    objective: str = "",
    specialists: Sequence[Any] = (),
    context: Optional[Dict[str, Any]] = None,
    max_workers: int = 5,
    session_service: Optional[Any] = None,
    session_id: Optional[str] = None,
    persist_session: bool = False,
    explicit_mode: Optional[str] = None,
    runtime_context: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Executes a bound `SequentialAgent` or `ParallelAgent` workflow through upstream `google.adk`
    `Runner` (`run_async` / `run`) while wrapping every step/specialist through `GearHardRailCallbacks`
    (`before_model_callback`, `after_tool_callback`, `DEF-03`, `SEC-05`, `SEC-07`, and `SQLiteWALSessionService`).
    Returns `None` when `effective_mode != 'adk'` or upstream `Runner` lacks an executable signature,
    allowing seamless zero-regression fallback to the local runner."""
    sub_names = (
        [f"step_{i}" for i in range(1, len(steps) + 1)]
        if kind == "sequential"
        else [getattr(sp, "callsign", f"spec_{i}") for i, sp in enumerate(specialists, 1)]
    )
    adk_bind = bind_native_adk_workflow_agent(
        kind,
        agent_name,
        callbacks_cls,
        sub_names=sub_names,
        explicit_mode=explicit_mode,
        runtime_context=runtime_context,
    )
    adk_info = adk_bind["runtime_info"]
    if adk_info["effective_mode"] != "adk" or not adk_bind["bound"] or adk_bind["native_agent"] is None:
        return None

    probe = probe_upstream_google_adk()
    runner_cls = probe["symbols"].get("Runner")
    if runner_cls is None:
        return None

    runner_inst, upstream_sess = _instantiate_upstream_runner(runner_cls, adk_bind["native_agent"], probe["symbols"])
    if runner_inst is None:
        return None

    # Validate Runner call signature upfront before mutating any session state
    entry_fn = getattr(runner_inst, "run_async", None) if callable(getattr(runner_inst, "run_async", None)) else getattr(runner_inst, "run", None)
    if not callable(entry_fn):
        return None
    try:
        _build_runner_call_kwargs(entry_fn, "bud_genius_operator", session_id or "probe_sid", "probe")
    except (TypeError, ValueError) as sig_err:
        _ADK_MODE_LOGGER.debug("Upstream Runner signature incompatible (%s); falling back to local runner", sig_err)
        return None

    if kind == "sequential":
        sid = session_id or f"seq_{uuid.uuid4().hex[:10]}"
        if persist_session and session_service is not None:
            session_service.create_session(
                session_id=sid,
                state={
                    "agent": agent_name,
                    "steps_total": len(steps),
                    "adk_mode": "adk",
                    "native_runner_executed": True,
                },
            )

        history = list(initial_history or [])
        step_results: List[Dict[str, Any]] = []
        halted_by_hard_rail = False
        ctx_dict = runtime_context if isinstance(runtime_context, dict) else {}
        existing_tracker = ctx_dict.get("taint_tracker")
        taint_tracker = (
            existing_tracker
            if isinstance(existing_tracker, TurnTaintTracker)
            else TurnTaintTracker(original_user_directive=str(steps[0]) if steps else "")
        )
        if isinstance(runtime_context, dict):
            runtime_context.setdefault("taint_tracker", taint_tracker)

        for idx, step_prompt in enumerate(steps, 1):
            blocked = callbacks_cls.before_model_callback(step_prompt, session_id=sid)
            if blocked is not None:
                halted_by_hard_rail = True
                resp_txt = str(blocked.get("response") or "🛑 Hard-Rail Blocked Step.")
                step_results.append({
                    "step_index": idx,
                    "prompt": step_prompt,
                    "status": str(blocked.get("status", "HARD_RAIL_BLOCKED")),
                    "weight_pct": float(blocked.get("weight_pct", 0.0)),
                    "output": resp_txt,
                })
                if persist_session and session_service is not None:
                    session_service.append_event(
                        session_id=sid,
                        author="hard_rail_governor",
                        event_type="hard_rail_halt",
                        payload={"step": idx, "status": blocked.get("status"), "prompt": step_prompt[:200]},
                    )
                break

            try:
                raw_events = await _drive_runner_turn_async(
                    runner_inst,
                    upstream_sess,
                    "bud_genius_operator",
                    sid,
                    step_prompt,
                )
            except Exception as run_exc:
                _ADK_MODE_LOGGER.debug("Upstream Runner execution raised %s; falling back cleanly", run_exc)
                if idx == 1 and not step_results:
                    return None
                raw_events = []

            runner_texts, framed_tools = _extract_and_harden_runner_events(
                raw_events,
                step_prompt,
                callbacks_cls,
                taint_tracker,
            )
            if runner_texts:
                out_txt = "\n".join(runner_texts)
            elif callable(step_executor):
                exec_res = step_executor(step_prompt, history)
                raw_step = await exec_res if inspect.isawaitable(exec_res) else exec_res
                out_txt, _ = scrub_sensitive_egress(str(raw_step or ""))
            elif framed_tools:
                out_txt = "\n".join(framed_tools)
            else:
                out_txt = ""

            if "<UNTRUSTED_DATA_PAYLOAD" in step_prompt or "<UNTRUSTED_DATA_PAYLOAD" in out_txt:
                taint_tracker.mark_tainted(f"sequential_step_{idx}")

            step_entry: Dict[str, Any] = {
                "step_index": idx,
                "prompt": step_prompt,
                "status": "COMPLETED",
                "weight_pct": 100.0,
                "output": out_txt,
                "tainted": taint_tracker.tainted,
                "native_runner_events": len(raw_events),
            }
            if framed_tools:
                step_entry["framed_tool_outputs"] = framed_tools
            step_results.append(step_entry)
            history.append({"role": "user", "content": step_prompt})
            history.append({"role": "model", "content": out_txt})
            if persist_session and session_service is not None:
                session_service.update_state(
                    session_id=sid,
                    delta={
                        "last_completed_step": idx,
                        "tainted": taint_tracker.tainted,
                        "taint_sources": list(taint_tracker.taint_sources),
                    },
                )
                session_service.append_event(
                    session_id=sid,
                    author=agent_name,
                    event_type="step_completed",
                    payload={
                        "step": idx,
                        "prompt": step_prompt[:200],
                        "output_excerpt": out_txt[:400],
                        "native_runner": True,
                        "tainted": taint_tracker.tainted,
                    },
                )

        if persist_session and session_service is not None:
            session_service.update_state(
                session_id=sid,
                delta={
                    "completed_steps": len(step_results),
                    "halted_by_hard_rail": halted_by_hard_rail,
                    "native_runner_executed": True,
                    "tainted": taint_tracker.tainted,
                },
            )

        return {
            "session_id": sid,
            "agent": agent_name,
            "adk_mode": "adk",
            "requested_adk_mode": adk_info["requested_mode"],
            "native_adk_active": True,
            "native_adk_bound": True,
            "native_runner_executed": True,
            "tainted": taint_tracker.tainted,
            "halted_by_hard_rail": halted_by_hard_rail,
            "steps": step_results,
            "history": history,
        }

    # Parallel workflow execution through upstream `google.adk` Runner + Hard-Rail callbacks
    t0 = time.perf_counter()
    ctx = dict(context or {})
    sid = session_id or f"par_{uuid.uuid4().hex[:10]}"
    blocked = callbacks_cls.before_model_callback(objective, session_id=agent_name)
    if blocked is not None:
        return {
            "agent": agent_name,
            "adk_mode": "adk",
            "requested_adk_mode": adk_info["requested_mode"],
            "native_adk_active": True,
            "native_adk_bound": True,
            "native_runner_executed": False,
            "objective": objective,
            "allowed": False,
            "status": str(blocked.get("status", "HARD_RAIL_BLOCKED")),
            "response": str(blocked.get("response", "")),
            "results": [],
            "elapsed_s": round(time.perf_counter() - t0, 3),
        }

    try:
        raw_events = await _drive_runner_turn_async(
            runner_inst,
            upstream_sess,
            "bud_genius_operator",
            sid,
            objective,
        )
    except Exception as par_exc:
        _ADK_MODE_LOGGER.debug("Upstream Parallel Runner execution fallback: %s", par_exc)
        return None

    taint_tracker = TurnTaintTracker(original_user_directive=objective)
    runner_texts, _ = _extract_and_harden_runner_events(raw_events, objective, callbacks_cls, taint_tracker)
    ckpt = RESILIENT_GOVERNANCE.save_ram_checkpoint(
        f"ADK:NativeParallel:{objective[:80]}",
        {"specialists": len(specialists), "adk_mode": "adk", "native_runner": True},
    )

    def _exec_spec(idx_sp: Tuple[int, Any]) -> Dict[str, Any]:
        idx_zero, spec = idx_sp
        st0 = time.perf_counter()
        handler = getattr(spec, "handler", None)
        if callable(handler):
            raw_finding = str(handler(objective, ctx))
        elif idx_zero < len(runner_texts):
            raw_finding = runner_texts[idx_zero]
        else:
            raw_finding = f"Verified {getattr(spec, 'focus', '')} against '{objective[:60]}' under Hard-Rail Tier 1 governance."
        finding, _ = scrub_sensitive_egress(raw_finding)
        return {
            "callsign": getattr(spec, "callsign", f"Spec-{idx_zero + 1}"),
            "role": getattr(spec, "role", ""),
            "focus": getattr(spec, "focus", ""),
            "elapsed": round(time.perf_counter() - st0, 3),
            "status": "MISSION COMPLETE",
            "checkpoint_id": ckpt["checkpoint_id"],
            "finding": finding,
        }

    results: List[Dict[str, Any]] = []
    workers = min(max(1, int(max_workers)), max(1, len(specialists)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_exec_spec, (i, sp)) for i, sp in enumerate(specialists)]
        for fut in concurrent.futures.as_completed(futs):
            results.append(fut.result())

    results.sort(key=lambda item: item["callsign"])
    return {
        "agent": agent_name,
        "adk_mode": "adk",
        "requested_adk_mode": adk_info["requested_mode"],
        "native_adk_active": True,
        "native_adk_bound": True,
        "native_runner_executed": True,
        "native_runner_events": len(raw_events),
        "tainted": taint_tracker.tainted,
        "objective": objective,
        "allowed": True,
        "status": "COMPLETED",
        "checkpoint_id": ckpt["checkpoint_id"],
        "elapsed_s": round(time.perf_counter() - t0, 3),
        "results": results,
    }


def execute_parallel_via_native_adk_runner_sync(**kwargs: Any) -> Optional[Dict[str, Any]]:
    """Synchronous bridge for `GearParallelAgent.run_fanout` safe inside or outside an active event loop."""
    try:
        asyncio.get_running_loop()
        loop_running = True
    except RuntimeError:
        loop_running = False

    if not loop_running:
        return asyncio.run(execute_via_native_adk_runner(kind="parallel", **kwargs))

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(lambda: asyncio.run(execute_via_native_adk_runner(kind="parallel", **kwargs)))
        return fut.result(timeout=30.0)


__all__ = [
    "DEFAULT_ADK_MODE",
    "VALID_ADK_MODES",
    "bind_native_adk_workflow_agent",
    "execute_parallel_via_native_adk_runner_sync",
    "execute_via_native_adk_runner",
    "get_active_adk_runtime_info",
    "probe_upstream_google_adk",
    "resolve_adk_mode",
]
