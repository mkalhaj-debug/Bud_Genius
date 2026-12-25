#!/usr/bin/env python3
"""
Bud_Genius 2.0 — Read-Only Single-Pass Batch Audit CLI (`scripts/run_batch_audit.py`)
Usage examples:
  python scripts/run_batch_audit.py --files Bud_Genius_Engine/evidence_verifier.py Bud_Genius_Engine/batch_inspector.py:1-80 --symbols --compile
  python scripts/run_batch_audit.py --files Bud_Genius_Engine/adk_orchestrator.py --require-symbol Bud_Genius_Engine/adk_orchestrator.py:GearHardRailCallbacks --json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from Bud_Genius_Engine.batch_inspector import batch_inspect_files  # noqa: E402


def _build_target_specs(file_args: List[str], symbol_reqs: List[str], max_lines: int) -> List[Any]:
    sym_map: Dict[str, List[str]] = {}
    for item in symbol_reqs:
        if ":" in item:
            f_part, s_part = item.rsplit(":", 1)
            norm_key = f_part.strip().replace("\\", "/")
            sym_map.setdefault(norm_key, []).append(s_part.strip())

    specs: List[Any] = []
    for f_arg in file_args:
        base_path = f_arg
        start_ln = None
        end_ln = None
        if ":" in f_arg and not (len(f_arg) >= 2 and f_arg[1] == ":" and f_arg.count(":") == 1):
            lhs, rhs = f_arg.rsplit(":", 1)
            if rhs.replace("-", "").isdigit():
                base_path = lhs
                if "-" in rhs:
                    p1, p2 = rhs.split("-", 1)
                    start_ln, end_ln = int(p1), int(p2)
                else:
                    start_ln = end_ln = int(rhs)
        norm_p = base_path.strip().replace("\\", "/")
        req_for_file = sym_map.get(norm_p, [])
        if req_for_file or start_ln is not None:
            entry: Dict[str, Any] = {"path": base_path, "required_symbols": req_for_file}
            if start_ln is not None:
                entry["start_line"] = start_ln
                entry["end_line"] = end_ln if end_ln is not None else (start_ln + max_lines - 1)
            specs.append(entry)
        else:
            specs.append(f_arg)
    return specs


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run a deterministic single-pass read-only DEF-03 batch inspection & py_compile/AST audit."
    )
    parser.add_argument(
        "--files",
        nargs="+",
        required=True,
        help="Workspace-relative file paths (optionally with :start-end line range, e.g. foo.py:1-120).",
    )
    parser.add_argument(
        "--require-symbol",
        action="append",
        default=[],
        help="Require AST symbol in a target file using <rel_path>:<SymbolName> (repeatable).",
    )
    parser.add_argument("--max-lines", type=int, default=200, help="Default max lines per file when no range is specified.")
    parser.add_argument("--symbols", action="store_true", default=True, help="Extract AST symbol inventory (default: enabled).")
    parser.add_argument("--no-symbols", action="store_false", dest="symbols", help="Disable AST symbol inventory.")
    parser.add_argument("--compile", action="store_true", default=True, help="Run in-memory py_compile check (default: enabled).")
    parser.add_argument("--no-compile", action="store_false", dest="compile", help="Disable in-memory py_compile check.")
    parser.add_argument("--no-content", action="store_true", default=False, help="Omit DEF-03 framed source excerpts (metadata/compile only).")
    parser.add_argument("--strict", action="store_true", default=False, help="Raise immediately on protected/secret boundary violations.")
    parser.add_argument("--json", action="store_true", default=False, help="Emit structured JSON report.")

    args = parser.parse_args(argv)
    specs = _build_target_specs(args.files, args.require_symbol, args.max_lines)
    report = batch_inspect_files(
        specs,
        workspace_root=_REPO_ROOT,
        default_max_lines=args.max_lines,
        check_ast_symbols=bool(args.symbols),
        check_py_compile=bool(args.compile),
        include_content=not bool(args.no_content),
        strict=bool(args.strict),
    )

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(report["bundle_markdown"])

    return 0 if report.get("all_passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
