"""
Bud_Genius 2.0 Root Entrypoint (`main.py`).
Supports:
  - Live capability & security diagnostic check: `python main.py --doctor` (`--json` optional)
  - Interactive Desktop UI launch (`pywebview` Edge WebView2 HTML5 shell): `python main.py --ui`
  - CLI directive execution: `python main.py "<directive>"`
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Tuple

_ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)


def _assert_not_in_system32(root_dir: str = _ROOT_DIR, cwd: str | None = None) -> None:
    """Non-destructive startup guard: warns and refuses to run from inside %SystemRoot%\\System32."""
    if os.name != "nt":
        return
    sys_root = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
    sys32_dir = os.path.normcase(os.path.realpath(os.path.join(sys_root, "System32")))
    active_cwd = os.getcwd() if cwd is None else cwd
    for label, candidate in (
        ("project directory", root_dir),
        ("working directory", active_cwd),
    ):
        resolved = os.path.normcase(os.path.realpath(candidate))
        try:
            in_sys32 = os.path.commonpath([sys32_dir, resolved]) == sys32_dir
        except ValueError:
            in_sys32 = False
        if in_sys32:
            sys.stderr.write(
                "\n[BUD_GENIUS SAFETY GUARD] Refusing to launch from inside %SystemRoot%\\System32.\n"
                f"  Detected {label}: {candidate}\n"
                "  Please move or run Bud_Genius from a standard non-system user directory "
                "(for example: %USERPROFILE%\\Projects\\Bud_Genius).\n\n"
            )
            raise SystemExit(1)


def _safe_stdout_print(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        sys.stdout.buffer.write((text + "\n").encode("utf-8", errors="replace"))
        sys.stdout.buffer.flush()


def run_cli_doctor(*, as_json: bool = False) -> Tuple[int, str]:
    """Runs the non-interactive Bud_Genius capability, ADK runtime, and Hard-Rail kernel doctor."""
    from Bud_Genius_Engine import verify_kernel_integrity
    from Bud_Genius_Engine.lifeos_cherrypick import run_bud_genius_doctor

    kernel = verify_kernel_integrity(_ROOT_DIR)
    raw_json = run_bud_genius_doctor(action="json")
    try:
        parsed = json.loads(raw_json)
    except (TypeError, ValueError):
        parsed = {}

    checks = parsed.get("checks") if isinstance(parsed, dict) else []
    core_failures = [
        c for c in (checks or [])
        if isinstance(c, dict) and c.get("tier") == "CORE" and c.get("status") == "FAIL"
    ]
    exit_code = 0 if (kernel.get("verified") and not core_failures) else 1
    if as_json:
        return exit_code, raw_json
    report_md = run_bud_genius_doctor(action="audit")
    return exit_code, report_md


if __name__ == "__main__":
    _assert_not_in_system32()

from Bud_Genius_Engine import BudGenius, DEFAULT_FAST_MODEL, main as engine_main


async def run_cli_directive(directive: str) -> None:
    """Executes a custom CLI directive passed via command line arguments."""
    user_context = {
        "framework_identifier": "bot",
        "llm_engine": DEFAULT_FAST_MODEL,
        "architecture": "langgraph",
        "units": "metric",
        "operational_mode": "silent_recursive",
    }
    primary_node = BudGenius(account_context=user_context)
    result = await primary_node.execute_directive(directive)
    _safe_stdout_print("\nResult:\n" + result)


if __name__ == "__main__":
    argv_flags = set(sys.argv[1:])
    if "--doctor" in argv_flags:
        rc, out_txt = run_cli_doctor(as_json=("--json" in argv_flags))
        _safe_stdout_print(out_txt)
        raise SystemExit(rc)
    if "--ui" in argv_flags:
        from bud_genius_ui import main as ui_main

        ui_main()
    else:
        cli_args = [arg for arg in sys.argv[1:] if arg not in ("--ui", "--doctor", "--json")]
        if cli_args:
            custom_directive = " ".join(cli_args)
            asyncio.run(run_cli_directive(custom_directive))
        else:
            asyncio.run(engine_main())
