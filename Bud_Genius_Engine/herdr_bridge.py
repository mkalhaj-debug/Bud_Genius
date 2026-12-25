"""
Bud_Genius 2.0 — Opt-In Herdr Terminal Runtime Reporter & Pane-Control Bridge
Implements the official Herdr v0.9.5 (Apache-2.0, herdr.dev) self-reporting agent protocol
(`HERDR_ENV=1`, `HERDR_PANE_ID`, `HERDR_BIN_PATH`, `HERDR_SOCKET_PATH`) and Hard-Rail-gated
pane/agent inspection & control for Bud_Genius 2.0 on Windows (ConPTY / Windows Terminal) and Unix.

Strict Bud_Genius Invariants Enforced:
  1. Zero effect outside Herdr: when `HERDR_ENV != "1"`, self-reporting is an O(1) no-op
     with zero threads and zero subprocesses spawned.
  2. Pure Google Gemini Backbone: pure Python stdlib; zero OpenAI or Anthropic dependencies.
  3. Hard-Rail Doctrine (Mohammed Al-Haj Khalil / mkalhaj):
     - All exposed tools gated by `@require_hard_rail_clearance`.
     - Protected kernel files (`hard_rail_kernel.py`, `bud_genius_daemon.py`) strictly blocked
       from any `run_command` payload via `assert_target_not_protected`.
     - Destructive Herdr lifecycle commands (`server stop`, `session stop`, `herdr update`)
       refused from autonomous pane execution so live panes are never dropped unexpectedly.
     - Mutating pane actions require `HERDR_ENV=1` (never hijack an unrelated focused pane)
       and `run_command` dry-runs by default (`apply=False`).
"""

import atexit
import os
import platform
import re
import shutil
import subprocess
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .hard_rail_kernel import (
        PROTECTED_KERNEL_FILES,
        assert_target_not_protected,
        require_hard_rail_clearance,
    )
    from .video_capabilities import _record_handover
except ImportError:
    from hard_rail_kernel import (
        PROTECTED_KERNEL_FILES,
        assert_target_not_protected,
        require_hard_rail_clearance,
    )
    from video_capabilities import _record_handover


_VALID_AGENT_STATES = frozenset({"working", "idle", "blocked"})
_VALID_SPLIT_DIRECTIONS = frozenset({"right", "down", "left", "up"})
_BLOCKED_HERDR_COMMANDS = (
    r"\bherdr\s+server\s+stop\b",
    r"\bherdr\s+session\s+stop\b",
    r"\bherdr\s+update\b",
    r"\brm\s+-rf\b",
    r"\bremove-item\b.*-recurse.*-force",
)


def _subprocess_creationflags() -> int:
    return 0x08000000 if platform.system() == "Windows" else 0


def _sanitize_resume_argv(resume_argv: Optional[List[str]]) -> Optional[List[str]]:
    """Validates resume command against Herdr v0.9.5 rules (add-herdr-support.mdx):
      - First word is a plain command name on PATH (no path separators or drive colons)
      - No argument contains an apostrophe (') or ASCII control characters (<0x20 or 0x7f)
      - At most 64 arguments and 8192 UTF-8 bytes total
    Returns sanitized list or None if invalid.
    """
    if not resume_argv or not isinstance(resume_argv, (list, tuple)):
        return None
    cleaned = [str(a) for a in resume_argv if a is not None]
    if not cleaned or len(cleaned) > 64:
        return None
    cmd0 = cleaned[0].strip()
    if not cmd0 or any(ch in cmd0 for ch in ("/", "\\", ":", " ", "\t")):
        return None
    total_bytes = 0
    for arg in cleaned:
        if "'" in arg:
            return None
        if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in arg):
            return None
        total_bytes += len(arg.encode("utf-8"))
    if total_bytes > 8192:
        return None
    return cleaned


def resolve_herdr_binary(env: Optional[Dict[str, str]] = None) -> Optional[str]:
    """Resolves the Herdr binary from HERDR_BIN_PATH, PATH, or standard Windows install path."""
    e = env if env is not None else os.environ
    env_bin = (e.get("HERDR_BIN_PATH") or "").strip().strip("\"'")
    if env_bin and os.path.isfile(env_bin):
        return env_bin
    on_path = shutil.which("herdr")
    if on_path:
        return on_path
    if platform.system() == "Windows":
        local_app = e.get("LOCALAPPDATA") or os.environ.get("LOCALAPPDATA", "")
        if local_app:
            cand = os.path.join(local_app, "Programs", "Herdr", "bin", "herdr.exe")
            if os.path.isfile(cand):
                return cand
    return None


class HerdrAgentReporter:
    """Lightweight, non-blocking Herdr v0.9.5 self-reporting client for Bud_Genius.
    Strictly O(1) no-op when `HERDR_ENV != "1"`. Coalesces rapid state changes so only
    the latest state is sent, never blocking Bud_Genius turns.
    """

    def __init__(
        self,
        source: str = "bud-genius",
        agent_name: str = "Bud_Genius",
        runner: Optional[Callable[..., Any]] = None,
    ) -> None:
        self.source = source
        self.agent_name = agent_name
        self._runner = runner
        self._lock = threading.RLock()
        self._seq: int = 0
        self._reported_any: bool = False
        self._atexit_registered: bool = False
        self._last_state: Optional[str] = None
        self._last_message: str = ""
        self._last_report_at: Optional[str] = None
        self._pending_argv: Optional[List[str]] = None
        self._in_flight: bool = False

    def is_inside_herdr(self, env: Optional[Dict[str, str]] = None) -> bool:
        e = env if env is not None else os.environ
        if (e.get("HERDR_ENV") or "").strip() != "1":
            return False
        if not (e.get("HERDR_PANE_ID") or "").strip():
            return False
        # Accept explicit HERDR_BIN_PATH even in mocked/unit-test environments when runner is injected
        if self._runner is not None and (e.get("HERDR_BIN_PATH") or "").strip():
            return True
        return resolve_herdr_binary(e) is not None

    def _next_seq(self) -> int:
        with self._lock:
            now_ms = int(time.time() * 1000)
            self._seq = max(self._seq + 1, now_ms)
            return self._seq

    def _effective_bin(self, env: Optional[Dict[str, str]] = None) -> Optional[str]:
        e = env if env is not None else os.environ
        if self._runner is not None:
            raw = (e.get("HERDR_BIN_PATH") or "").strip()
            if raw:
                return raw
        return resolve_herdr_binary(e)

    def build_report_argv(
        self,
        state: str,
        message: str = "",
        session_id: str = "",
        resume_argv: Optional[List[str]] = None,
        env: Optional[Dict[str, str]] = None,
    ) -> Tuple[List[str], int]:
        e = env if env is not None else os.environ
        st = (state or "idle").strip().lower()
        if st not in _VALID_AGENT_STATES:
            raise ValueError(f"Invalid Herdr agent state '{state}'. Valid: {sorted(_VALID_AGENT_STATES)}")
        herdr_bin = self._effective_bin(e) or "herdr"
        pane_id = (e.get("HERDR_PANE_ID") or "").strip()
        seq = self._next_seq()
        argv = [
            herdr_bin,
            "pane",
            "report-agent",
            pane_id,
            "--source",
            self.source,
            "--agent",
            self.agent_name,
            "--state",
            st,
            "--seq",
            str(seq),
        ]
        clean_msg = re.sub(r"[\r\n\t]+", " ", (message or "").strip())[:200]
        if clean_msg:
            argv.extend(["--message", clean_msg])
        clean_sid = re.sub(r"[^A-Za-z0-9._:-]+", "", (session_id or "").strip())[:80]
        if clean_sid:
            argv.extend(["--agent-session-id", clean_sid])
        safe_resume = _sanitize_resume_argv(resume_argv)
        if safe_resume:
            argv.append("--")
            argv.extend(safe_resume)
        return argv, seq

    def build_release_argv(self, env: Optional[Dict[str, str]] = None) -> Tuple[List[str], int]:
        e = env if env is not None else os.environ
        herdr_bin = self._effective_bin(e) or "herdr"
        pane_id = (e.get("HERDR_PANE_ID") or "").strip()
        seq = self._next_seq()
        argv = [
            herdr_bin,
            "pane",
            "release-agent",
            pane_id,
            "--source",
            self.source,
            "--agent",
            self.agent_name,
            "--seq",
            str(seq),
        ]
        return argv, seq

    def _exec_argv(self, argv: List[str], timeout: float = 2.0) -> Tuple[bool, str]:
        try:
            if self._runner is not None:
                res = self._runner(argv, timeout=timeout)
                if isinstance(res, tuple) and len(res) >= 2:
                    return bool(res[0]), str(res[1])
                rc = getattr(res, "returncode", 0)
                out = (getattr(res, "stdout", "") or "") + (getattr(res, "stderr", "") or "")
                return rc == 0, out.strip()
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=_subprocess_creationflags(),
            )
            combined = ((proc.stdout or "") + (proc.stderr or "")).strip()
            return proc.returncode == 0, combined
        except Exception as exc:
            return False, str(exc)[:160]

    def _drain_worker(self) -> None:
        while True:
            with self._lock:
                argv = self._pending_argv
                self._pending_argv = None
                if argv is None:
                    self._in_flight = False
                    return
            self._exec_argv(argv, timeout=2.0)

    def report_state(
        self,
        state: str,
        message: str = "",
        session_id: str = "",
        resume_argv: Optional[List[str]] = None,
        blocking: bool = False,
        env: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Reports Bud_Genius agent state (`working`, `idle`, `blocked`) to Herdr.
        Immediately returns a no-op dict when not running inside a Herdr pane.
        """
        e = env if env is not None else os.environ
        if not self.is_inside_herdr(e):
            return {"sent": False, "reason": "not_inside_herdr"}

        argv, seq = self.build_report_argv(
            state=state,
            message=message,
            session_id=session_id,
            resume_argv=resume_argv,
            env=e,
        )
        with self._lock:
            self._reported_any = True
            self._last_state = state.strip().lower()
            self._last_message = (message or "").strip()[:200]
            self._last_report_at = time.strftime("%Y-%m-%d %H:%M:%S")
            if not self._atexit_registered and self._runner is None:
                atexit.register(self.release_on_exit)
                self._atexit_registered = True

        if blocking:
            ok, detail = self._exec_argv(argv, timeout=2.5)
            return {"sent": ok, "seq": seq, "state": self._last_state, "argv": argv, "detail": detail}

        with self._lock:
            # Drop any older unsent queued update; keep latest state only
            self._pending_argv = argv
            if not self._in_flight:
                self._in_flight = True
                t = threading.Thread(target=self._drain_worker, name="bud-herdr-reporter", daemon=True)
                t.start()
        return {"sent": True, "async": True, "seq": seq, "state": self._last_state, "argv": argv}

    def release_on_exit(self, env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """Releases Bud_Genius from the Herdr pane on clean exit."""
        e = env if env is not None else os.environ
        with self._lock:
            if not self._reported_any or not self.is_inside_herdr(e):
                return {"released": False, "reason": "not_active"}
            self._reported_any = False
        argv, seq = self.build_release_argv(env=e)
        ok, detail = self._exec_argv(argv, timeout=1.5)
        return {"released": ok, "seq": seq, "argv": argv, "detail": detail}

    def snapshot_status(self, env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        e = env if env is not None else os.environ
        with self._lock:
            return {
                "inside_herdr": self.is_inside_herdr(e),
                "herdr_env": e.get("HERDR_ENV", ""),
                "pane_id": e.get("HERDR_PANE_ID", ""),
                "socket_path": e.get("HERDR_SOCKET_PATH", ""),
                "herdr_bin": self._effective_bin(e) or "",
                "windows_terminal_installed": bool(shutil.which("wt")),
                "last_state": self._last_state,
                "last_message": self._last_message,
                "last_seq": self._seq,
                "last_report_at": self._last_report_at,
            }


# Global Authoritative Herdr Reporter Singleton (zero-op outside HERDR_ENV=1)
HERDR_REPORTER = HerdrAgentReporter()


def _validate_herdr_pane_command(command: str) -> None:
    """Hard-Rail safety gate for commands dispatched into Herdr panes."""
    clean = (command or "").strip()
    if not clean:
        raise ValueError("Pane command cannot be empty.")
    assert_target_not_protected(clean)
    low = clean.lower()
    for pf in PROTECTED_KERNEL_FILES:
        if pf.lower() in low:
            raise PermissionError(
                f"[HARD-RAIL RULE 6 VIOLATION] Command referencing protected kernel '{pf}' is blocked in Herdr pane execution."
            )
    for pat in _BLOCKED_HERDR_COMMANDS:
        if re.search(pat, low, re.IGNORECASE):
            raise PermissionError(
                f"[HARD-RAIL SAFETY] Destructive or server-terminating command blocked in Herdr pane execution: '{clean[:100]}'."
            )


def _run_herdr_cli(args: List[str], timeout: float = 5.0) -> Tuple[bool, str]:
    herdr_bin = resolve_herdr_binary()
    if not herdr_bin:
        return False, "Herdr binary (`herdr`) is not installed on this machine. Install from https://herdr.dev."
    try:
        proc = subprocess.run(
            [herdr_bin] + args,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_subprocess_creationflags(),
        )
        combined = ((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip()
        return proc.returncode == 0, combined or f"(exit code {proc.returncode})"
    except Exception as exc:
        return False, f"Herdr CLI error: {str(exc)[:180]}"


@require_hard_rail_clearance("manage_herdr_workspace", high_impact=True)
def manage_herdr_workspace(
    action: str = "status",
    pane_id: str = "",
    direction: str = "right",
    command: str = "",
    lines: int = 50,
    state: str = "idle",
    message: str = "",
    apply: bool = False,
) -> str:
    """Opt-in Herdr (herdr.dev v0.9.5) terminal workspace reporter and Hard-Rail-gated pane controller.
    Operates as a zero-overhead no-op outside `HERDR_ENV=1` for agent reporting, and requires
    `HERDR_ENV=1` plus Hard-Rail clearance for any mutating pane action.

    Args:
        action: 'status', 'recommended_config', 'agents', 'panes', 'read_pane', 'report_state', 'release', 'split_pane', or 'run_command'.
        pane_id: Target Herdr pane ID (defaults to current `HERDR_PANE_ID`).
        direction: Split direction for 'split_pane' ('right', 'down', 'left', 'up').
        command: Command text for 'run_command' (dry-runs unless `apply=True`).
        lines: Number of recent output lines for 'read_pane' (1-500).
        state: Agent state for 'report_state' ('working', 'idle', or 'blocked').
        message: Optional status/block explanation for 'report_state'.
        apply: Must be True to execute 'run_command'; False prints a dry-run preview.
    """
    act = (action or "status").strip().lower().replace("-", "_")
    snap = HERDR_REPORTER.snapshot_status()
    target_pane = (pane_id or snap.get("pane_id") or "").strip()

    if act == "recommended_config":
        cfg_txt = (
            "**Recommended Hard-Rail-Safe Herdr Config for MK-PC (Windows Terminal)**\n"
            "Save to `%USERPROFILE%\\.config\\herdr\\config.toml`:\n"
            "```toml\n"
            "[terminal]\n"
            "kitty_graphics = false\n\n"
            "[ui]\n"
            "host_cursor = \"auto\"\n\n"
            "[server]\n"
            "allow_unelevated_clients = false\n\n"
            "[session]\n"
            "resume_agents_on_restore = true\n"
            "```\n"
            "• `kitty_graphics = false` prevents unsupported Kitty graphic sequences in Windows Terminal.\n"
            "• `allow_unelevated_clients = false` preserves Windows privilege isolation under Hard-Rail Pillar III."
        )
        _record_handover("manage_herdr_workspace:recommended_config", "manage_herdr_workspace", cfg_txt)
        return cfg_txt

    if act == "status":
        out = (
            "**Bud_Genius Herdr Terminal Bridge Status (Apache-2.0 • `herdr.dev` v0.9.5 Protocol)**\n"
            f"• **Inside Herdr Pane (`HERDR_ENV=1`)**: `{snap['inside_herdr']}` (Pane=`{snap['pane_id'] or 'N/A'}`)\n"
            f"• **Herdr Binary Detected**: `{snap['herdr_bin'] or 'Not installed (adapter inactive / zero-overhead no-op)'}`\n"
            f"• **Windows Terminal (`wt.exe`)**: `{snap['windows_terminal_installed']}`\n"
            f"• **Last Self-Reported State**: `{snap['last_state'] or 'none'}` (seq=`{snap['last_seq']}`, at=`{snap['last_report_at'] or 'N/A'}`)\n"
            f"• **Commands**: `/herdr status`, `/herdr config`, `/herdr agents`, `/herdr panes`, `/herdr read <pane>`, `/herdr split [right|down]`"
        )
        _record_handover("manage_herdr_workspace:status", "manage_herdr_workspace", out)
        return out

    if act == "agents":
        ok, out_cli = _run_herdr_cli(["agent", "list"])
        out = f"**Herdr Active Agents (`ok={ok}`)**\n```\n{out_cli[:3000]}\n```"
        _record_handover("manage_herdr_workspace:agents", "manage_herdr_workspace", out)
        return out

    if act == "panes":
        ok_w, out_w = _run_herdr_cli(["workspace", "list"])
        ok_p, out_p = _run_herdr_cli(["pane", "list"])
        out = (
            f"**Herdr Workspaces & Panes (`ok={ok_w and ok_p}`)**\n"
            f"Workspaces:\n```\n{out_w[:1500]}\n```\n"
            f"Panes:\n```\n{out_p[:1500]}\n```"
        )
        _record_handover("manage_herdr_workspace:panes", "manage_herdr_workspace", out)
        return out

    if act == "read_pane":
        if not target_pane:
            return "Herdr `read_pane` requires a `pane_id` (or running inside `HERDR_ENV=1`)."
        n_lines = max(1, min(500, int(lines or 50)))
        ok, out_cli = _run_herdr_cli(["pane", "read", target_pane, "--source", "recent", "--lines", str(n_lines)])
        out = f"**Herdr Pane Output (`{target_pane}`, last {n_lines} lines, `ok={ok}`)**\n```\n{out_cli[:4000]}\n```"
        _record_handover(f"manage_herdr_workspace:read:{target_pane}", "manage_herdr_workspace", out)
        return out

    if act == "report_state":
        if not snap["inside_herdr"]:
            return "**Herdr Reporter (No-Op)**: Not running inside a Herdr pane (`HERDR_ENV != 1`). No action taken."
        res = HERDR_REPORTER.report_state(
            state=state,
            message=message,
            resume_argv=["budgenius"],
            blocking=True,
        )
        return f"**Herdr State Reported**: state=`{res.get('state')}` | seq=`{res.get('seq')}` | sent=`{res.get('sent')}`"

    if act == "release":
        res = HERDR_REPORTER.release_on_exit()
        return f"**Herdr Pane Release**: released=`{res.get('released')}` | detail=`{res.get('reason') or res.get('detail') or 'ok'}`"

    # Mutating pane actions strictly require HERDR_ENV=1 so we never hijack an unrelated focused pane
    if not snap["inside_herdr"]:
        return (
            "**Herdr Mutating Action Blocked (Outside Herdr Pane)**\n"
            "• Mutating actions (`split_pane`, `run_command`) require `HERDR_ENV=1` and `HERDR_PANE_ID` "
            "so Bud_Genius never alters an unrelated terminal session."
        )

    if act == "split_pane":
        dir_clean = (direction or "right").strip().lower()
        if dir_clean not in _VALID_SPLIT_DIRECTIONS:
            dir_clean = "right"
        if not target_pane:
            return "Herdr `split_pane` requires `HERDR_PANE_ID` or an explicit `pane_id`."
        ok, out_cli = _run_herdr_cli(["pane", "split", target_pane, "--direction", dir_clean])
        out = f"**Herdr Pane Split (`{target_pane}` -> `{dir_clean}`, `ok={ok}`)**\n```\n{out_cli[:1500]}\n```"
        _record_handover("manage_herdr_workspace:split", "manage_herdr_workspace", out)
        return out

    if act == "run_command":
        _validate_herdr_pane_command(command)
        if not target_pane:
            return "Herdr `run_command` requires `HERDR_PANE_ID` or an explicit `pane_id`."
        if not apply:
            return (
                "**Herdr Pane Command Preview (DRY RUN — Not Executed)**\n"
                f"• **Target Pane**: `{target_pane}`\n"
                f"• **Command**: `{command.strip()}`\n"
                "• Re-run with `apply=True` after confirming intent."
            )
        ok, out_cli = _run_herdr_cli(["pane", "run", target_pane, command.strip()])
        out = f"**Herdr Pane Command Dispatched (`{target_pane}`, `ok={ok}`)**\n```\n{out_cli[:1500]}\n```"
        _record_handover(f"manage_herdr_workspace:run:{target_pane}", "manage_herdr_workspace", out)
        return out

    return (
        f"Unknown Herdr action `{action}`. Valid actions: "
        "`status`, `recommended_config`, `agents`, `panes`, `read_pane`, `report_state`, `release`, `split_pane`, `run_command`."
    )


HERDR_BRIDGE_SKILL: Dict[str, Dict[str, Any]] = {
    "herdr-terminal-workspace-bridge": {
        "title": "Herdr Terminal Runtime Reporter & Hard-Rail Pane Bridge (herdr.dev v0.9.5)",
        "category": "System Resilience & Self-Diagnostics (Herdr Bridge)",
        "summary": "Opt-in Apache-2.0 Herdr v0.9.5 agent self-reporter (HERDR_ENV=1 working/idle/blocked + monotonic seq + atexit release; O(1) no-op outside Herdr) and Hard-Rail-gated workspace/pane inspection and control (/herdr).",
        "commands": ["manage_herdr_workspace", "/herdr"],
    }
}


__all__ = [
    "HerdrAgentReporter",
    "HERDR_REPORTER",
    "HERDR_BRIDGE_SKILL",
    "resolve_herdr_binary",
    "manage_herdr_workspace",
]
