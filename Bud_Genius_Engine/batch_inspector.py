"""
Bud_Genius 2.0 — Read-Only Single-Pass Multi-File Batch Inspector (`batch_inspector.py`)
Implements Upgrade 3 to eliminate multi-turn sequential file-read overhead during Antigravity
and `MCP_BRIDGE` audits and ticket reviews:
  - Inspects multiple workspace files, specific line ranges (`path:start-end` or dict specs),
    AST symbol inventories + required-symbol assertions, SHA-256 digests, and in-memory
    `py_compile`-equivalent bytecode compilation checks in ONE deterministic read-only pass.
  - Strictly enforces zero disk writes (even bytecode checks compile purely in RAM without writing `.pyc`),
    workspace root containment (no path/symlink traversal outside workspace), `SEC-02` secret-file blocking,
    and `DEF-02` `assert_target_not_protected` boundary protection.
  - Scrubs egress (`SEC-05`) and wraps every inspected file excerpt inside a nonce-bound `DEF-03`
    `<UNTRUSTED_DATA_PAYLOAD frame_id="DEF03-..." executable="false">` frame.
"""

from __future__ import annotations

import ast
import hashlib
import os
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

try:
    from .atomic_io import resolve_workspace_root
    from .hard_rail_kernel import assert_target_not_protected, verify_kernel_integrity
    from .runtime_security_shields import (
        assert_path_not_secret_or_restricted,
        scrub_sensitive_egress,
    )
    from .untrusted_ingress_guard import frame_untrusted_payload
except ImportError:
    from atomic_io import resolve_workspace_root  # type: ignore
    from hard_rail_kernel import assert_target_not_protected, verify_kernel_integrity  # type: ignore
    from runtime_security_shields import (  # type: ignore
        assert_path_not_secret_or_restricted,
        scrub_sensitive_egress,
    )
    from untrusted_ingress_guard import frame_untrusted_payload  # type: ignore

TargetSpec = Union[str, Dict[str, Any]]

_RANGE_SUFFIX_RE = re.compile(r"^(.*?):(\d+)(?:-(\d+))?$")
_MAX_FILE_READ_BYTES = 4 * 1024 * 1024  # 4 MB per-file read ceiling


def _parse_target_spec(spec: TargetSpec, default_max_lines: int) -> Dict[str, Any]:
    if isinstance(spec, dict):
        raw_path = str(spec.get("path") or spec.get("filepath") or "").strip()
        start_line = spec.get("start_line")
        end_line = spec.get("end_line")
        req_syms = list(spec.get("required_symbols") or [])
    else:
        s = str(spec or "").strip()
        req_syms = []
        start_line = None
        end_line = None
        # Avoid splitting Windows drive letter `E:\...`; match trailing `:start-end` only after char index > 2
        m = _RANGE_SUFFIX_RE.match(s)
        if m and len(m.group(1)) >= 2 and not re.fullmatch(r"[A-Za-z]", m.group(1)):
            raw_path = m.group(1).strip()
            start_line = int(m.group(2))
            end_line = int(m.group(3)) if m.group(3) else int(m.group(2))
        else:
            raw_path = s

    s_ln = max(1, int(start_line)) if start_line is not None else 1
    e_ln = max(s_ln, int(end_line)) if end_line is not None else (s_ln + max(1, int(default_max_lines)) - 1)
    return {
        "raw_path": raw_path,
        "start_line": s_ln,
        "end_line": e_ln,
        "explicit_range": (start_line is not None or end_line is not None),
        "required_symbols": [str(sym).strip() for sym in req_syms if str(sym).strip()],
    }


def _assert_readonly_workspace_boundary(
    candidate_path: str,
    ws_root: str,
    *,
    enforce_protected_guard: bool = True,
) -> Tuple[str, str]:
    """Resolves `candidate_path` strictly inside `ws_root` and enforces SEC-02 + DEF-02 read-only guards."""
    if not candidate_path:
        raise PermissionError("Empty target path rejected by batch_inspector.")

    ws_real = os.path.realpath(os.path.abspath(ws_root))
    joined = candidate_path if os.path.isabs(candidate_path) else os.path.join(ws_real, candidate_path)
    target_real = os.path.realpath(os.path.abspath(joined))

    try:
        common = os.path.commonpath([ws_real, target_real])
    except ValueError as exc:
        raise PermissionError(
            f"[BATCH_INSPECTOR WORKSPACE BOUNDARY BLOCK] Cross-drive path '{candidate_path}' is outside workspace '{ws_real}'."
        ) from exc

    if os.path.normcase(common) != os.path.normcase(ws_real):
        raise PermissionError(
            f"[BATCH_INSPECTOR WORKSPACE BOUNDARY BLOCK] Path traversal outside workspace blocked: '{candidate_path}'."
        )

    assert_path_not_secret_or_restricted(target_real, mode="read")
    if enforce_protected_guard:
        assert_target_not_protected(target_real)

    rel_path = os.path.relpath(target_real, ws_real).replace("\\", "/")
    return target_real, rel_path


def _extract_python_ast_inventory(source_text: str, filename: str) -> Tuple[Optional[Dict[str, List[str]]], Optional[str]]:
    """Extracts top-level classes, functions, and assigned constants without executing any code."""
    try:
        tree = ast.parse(source_text, filename=filename)
    except SyntaxError as se:
        return None, f"SyntaxError at line {se.lineno}:{se.offset}: {se.msg}"

    classes: List[str] = []
    functions: List[str] = []
    constants: List[str] = []
    all_exports: List[str] = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            classes.append(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    constants.append(t.id)
                    if t.id == "__all__" and isinstance(node.value, (ast.List, ast.Tuple)):
                        for elt in node.value.elts:
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                                all_exports.append(elt.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            constants.append(node.target.id)

    return {
        "classes": classes,
        "functions": functions,
        "constants": constants,
        "dunder_all": all_exports,
    }, None


def _verify_in_memory_py_compile(source_text: str, filename: str) -> Tuple[bool, str]:
    """Runs Python's bytecode compiler strictly in RAM (zero `.pyc` disk writes) to verify `py_compile` health."""
    try:
        compile(source_text, filename, "exec", dont_inherit=True)
        return True, ""
    except SyntaxError as se:
        return False, f"SyntaxError at line {se.lineno}:{se.offset}: {se.msg}"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def batch_inspect_files(
    targets: Sequence[TargetSpec],
    *,
    workspace_root: Optional[str] = None,
    default_max_lines: int = 250,
    check_ast_symbols: bool = True,
    check_py_compile: bool = True,
    include_content: bool = True,
    enforce_protected_guard: bool = True,
    strict: bool = False,
) -> Dict[str, Any]:
    """Single-pass read-only multi-file inspector & verifier with DEF-03 `<UNTRUSTED_DATA_PAYLOAD>` framing."""
    t0 = time.perf_counter()
    ws_root = os.path.abspath(workspace_root or resolve_workspace_root())
    results: List[Dict[str, Any]] = []
    bundle_sections: List[str] = []

    passed_count = 0
    failed_count = 0
    blocked_count = 0

    for raw_target in targets:
        parsed = _parse_target_spec(raw_target, default_max_lines=default_max_lines)
        raw_path = parsed["raw_path"]
        req_symbols: List[str] = parsed["required_symbols"]

        try:
            abs_path, rel_path = _assert_readonly_workspace_boundary(
                raw_path,
                ws_root,
                enforce_protected_guard=enforce_protected_guard,
            )
        except PermissionError as pe:
            if strict:
                raise
            blocked_count += 1
            results.append({
                "requested": raw_path,
                "rel_path": raw_path,
                "allowed": False,
                "exists": False,
                "status": "BLOCKED",
                "error": str(pe),
                "py_compile_ok": None,
                "ast_symbols": None,
                "missing_symbols": req_symbols,
                "frame_id": "",
                "framed_content": "",
            })
            bundle_sections.append(f"### [BLOCKED] `{raw_path}`\nReason: {pe}")
            continue

        if not os.path.isfile(abs_path):
            failed_count += 1
            results.append({
                "requested": raw_path,
                "rel_path": rel_path,
                "allowed": True,
                "exists": False,
                "status": "MISSING_FILE",
                "error": f"File not found: {rel_path}",
                "py_compile_ok": False if rel_path.endswith(".py") else None,
                "ast_symbols": None,
                "missing_symbols": req_symbols,
                "frame_id": "",
                "framed_content": "",
            })
            bundle_sections.append(f"### [MISSING] `{rel_path}`")
            continue

        file_size = os.path.getsize(abs_path)
        if file_size > _MAX_FILE_READ_BYTES:
            failed_count += 1
            results.append({
                "requested": raw_path,
                "rel_path": rel_path,
                "allowed": True,
                "exists": True,
                "byte_size": file_size,
                "status": "OVERSIZED_FILE",
                "error": f"File size {file_size:,} bytes exceeds read-only inspection cap ({_MAX_FILE_READ_BYTES:,} bytes).",
                "py_compile_ok": None,
                "ast_symbols": None,
                "missing_symbols": req_symbols,
                "frame_id": "",
                "framed_content": "",
            })
            continue

        with open(abs_path, "rb") as rf:
            raw_bytes = rf.read()

        sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
        source_text = raw_bytes.decode("utf-8", errors="replace")
        all_lines = source_text.splitlines()
        total_lines = len(all_lines)

        s_idx = min(max(1, parsed["start_line"]), max(1, total_lines))
        e_idx = min(max(s_idx, parsed["end_line"]), total_lines) if total_lines > 0 else 0
        selected_lines = all_lines[s_idx - 1 : e_idx] if total_lines > 0 else []

        is_py = rel_path.lower().endswith(".py")
        py_compile_ok: Optional[bool] = None
        py_compile_error = ""
        ast_inventory: Optional[Dict[str, List[str]]] = None
        missing_symbols: List[str] = []

        if is_py and check_py_compile:
            py_compile_ok, py_compile_error = _verify_in_memory_py_compile(source_text, rel_path)

        if is_py and (check_ast_symbols or req_symbols):
            ast_inventory, ast_err = _extract_python_ast_inventory(source_text, rel_path)
            if ast_err and not py_compile_error:
                py_compile_error = ast_err
            defined_set = set()
            if ast_inventory:
                for grp in ("classes", "functions", "constants", "dunder_all"):
                    defined_set.update(ast_inventory.get(grp, []))
            missing_symbols = [sym for sym in req_symbols if sym not in defined_set]
        elif req_symbols:
            # Non-Python file symbol/substring presence check
            missing_symbols = [sym for sym in req_symbols if sym not in source_text]

        framed_excerpt = ""
        frame_id = ""
        breakout_neutralized = 0
        if include_content:
            numbered_excerpt = "\n".join(
                f"{line_no:4d}: {line_txt}"
                for line_no, line_txt in enumerate(selected_lines, start=s_idx)
            )
            scrubbed_excerpt, _ = scrub_sensitive_egress(numbered_excerpt)
            framed_excerpt, frame_id, breakout_neutralized = frame_untrusted_payload(
                scrubbed_excerpt,
                source=f"batch_inspector:{rel_path}",
            )

        file_ok = (py_compile_ok is not False) and (len(missing_symbols) == 0)
        if file_ok:
            passed_count += 1
            status_label = "OK"
        else:
            failed_count += 1
            status_label = "VERIFICATION_FAILED"

        rec = {
            "requested": raw_path,
            "rel_path": rel_path,
            "allowed": True,
            "exists": True,
            "status": status_label,
            "byte_size": file_size,
            "total_lines": total_lines,
            "inspected_range": [s_idx, e_idx],
            "truncated": e_idx < total_lines,
            "sha256": sha256_hex,
            "py_compile_ok": py_compile_ok,
            "py_compile_error": py_compile_error,
            "ast_symbols": ast_inventory,
            "missing_symbols": missing_symbols,
            "frame_id": frame_id,
            "breakout_tags_neutralized": breakout_neutralized,
            "framed_content": framed_excerpt,
        }
        results.append(rec)

        header_bits = [
            f"### `{rel_path}` (`{status_label}` • lines {s_idx}-{e_idx}/{total_lines} • sha256=`{sha256_hex[:12]}`)"
        ]
        if is_py and check_py_compile:
            header_bits.append(
                f"- **py_compile**: `{'PASS' if py_compile_ok else 'FAIL: ' + py_compile_error}`"
            )
        if ast_inventory is not None:
            cls_preview = ", ".join(ast_inventory["classes"][:10]) or "none"
            fn_preview = ", ".join(ast_inventory["functions"][:14]) or "none"
            header_bits.append(f"- **AST Classes**: `{cls_preview}` | **AST Functions**: `{fn_preview}`")
        if missing_symbols:
            header_bits.append(f"- **Missing Required Symbols**: `{', '.join(missing_symbols)}`")
        if framed_excerpt:
            header_bits.append(framed_excerpt)
        bundle_sections.append("\n".join(header_bits))

    kernel_state = verify_kernel_integrity(ws_root)
    all_ok = (failed_count == 0 and blocked_count == 0 and bool(kernel_state.get("verified")))
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    summary_header = (
        f"## Bud_Genius Read-Only Batch Inspection Bundle\n"
        f"- **Files Requested**: {len(targets)} | **Passed**: {passed_count} | "
        f"**Failed**: {failed_count} | **Blocked**: {blocked_count} | **Elapsed**: {elapsed_ms} ms\n"
        f"- **Read-Only Invariant**: `ENFORCED (zero disk writes, DEF-03 framed, SEC-02/DEF-02 active)`\n"
        f"- **Protected Kernel Integrity**: `verified={kernel_state.get('verified')}`"
    )
    bundle_markdown = summary_header + "\n\n" + "\n\n".join(bundle_sections)

    return {
        "all_passed": all_ok,
        "workspace_root": ws_root,
        "requested_count": len(targets),
        "passed_count": passed_count,
        "failed_count": failed_count,
        "blocked_count": blocked_count,
        "readonly_enforced": True,
        "def03_framed": bool(include_content),
        "kernel_integrity": kernel_state,
        "elapsed_ms": elapsed_ms,
        "files": results,
        "bundle_markdown": bundle_markdown,
    }
