"""
Bud_Genius 2.0 — Read-Only Spec-vs-Code Drift Reporter (`scripts/run_drift_report.py`).
Compares workspace specifications (`specs/*.md`), IDE governance rules (`.agents/rules/*.md`),
and externalized registries (`tools/tools_manifest.json`, `skills/skills_index.json`) against
the live Python codebase without ever mutating workspace source files.

Checks Performed:
  1. `DEF-01` Line Ceilings (`Bud_Genius_Engine/Bud_Genius_Engine.py <= 700`,
     `Bud_Genius_Engine/adk_orchestrator.py <= 700`, root `Bud_Genius_Engine.py <= 130`).
  2. `DEF-02` Protected Kernel SHA-256 Integrity (`verify_kernel_integrity()["verified"] == True`).
  3. `MCP_BRIDGE` Registered Tool Count & `tools/tools_manifest.json` Callable Parameter Parity.
  4. `skills/skills_index.json` vs `skills/**/*.md` Blueprint Parity.
  5. Stale Deprecated Model Strings (e.g., active references to retired `argon` model IDs)
     across active rules, docs, `.env.example`, and specifications (`DEF-03` framed & `SEC-05` scrubbed).
"""

from __future__ import annotations

import argparse
import glob
import importlib
import inspect
import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional, Sequence

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_WS_ROOT = os.path.dirname(_SCRIPT_DIR)
if _WS_ROOT not in sys.path:
    sys.path.insert(0, _WS_ROOT)

from Bud_Genius_Engine import MCP_BRIDGE
from Bud_Genius_Engine.atomic_io import resolve_tool_output_dir
from Bud_Genius_Engine.hard_rail_kernel import verify_kernel_integrity
from Bud_Genius_Engine.runtime_security_shields import (
    assert_path_not_secret_or_restricted,
    scrub_sensitive_egress,
)
from Bud_Genius_Engine.untrusted_ingress_guard import frame_untrusted_payload

LINE_CEILINGS: Dict[str, int] = {
    "Bud_Genius_Engine/Bud_Genius_Engine.py": 700,
    "Bud_Genius_Engine/adk_orchestrator.py": 700,
    "Bud_Genius_Engine.py": 130,
}

_STALE_MODEL_RE = re.compile(r"\bgemini-4-" + r"argon\b|\bgemini-3\.8-" + r"flash\b(?![-\w])", re.IGNORECASE)
_HISTORICAL_DEPRECATION_CONTEXT_TOKENS = (
    "deprecat",
    "retir",
    "remov",
    "remap",
    "maps legacy",
    "zero `gemini-4-",
    "absent from active",
    "stale deprecated model",
    "synthetic stale",
)


def _count_file_lines(abs_path: str) -> int:
    with open(abs_path, "r", encoding="utf-8", errors="replace") as fp:
        return len(fp.read().splitlines())


def generate_drift_report(
    *,
    workspace_root: Optional[str] = None,
    extra_scan_files: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Executes all read-only spec-vs-code drift checks and returns a structured report + Markdown."""
    t0 = time.perf_counter()
    ws_root = os.path.abspath(workspace_root or _WS_ROOT)
    checks: List[Dict[str, Any]] = []
    drift_items: List[str] = []
    framed_drift_excerpts: List[str] = []

    # 1. DEF-01 Line Ceilings
    ceiling_details: Dict[str, Dict[str, Any]] = {}
    ceilings_ok = True
    for rel_p, max_ln in LINE_CEILINGS.items():
        abs_p = os.path.join(ws_root, *rel_p.split("/"))
        if not os.path.isfile(abs_p):
            ceilings_ok = False
            ceiling_details[rel_p] = {"exists": False, "lines": None, "ceiling": max_ln, "ok": False}
            drift_items.append(f"[DEF-01] Missing required module `{rel_p}`.")
            continue
        ln_cnt = _count_file_lines(abs_p)
        is_ok = ln_cnt <= max_ln
        ceiling_details[rel_p] = {"exists": True, "lines": ln_cnt, "ceiling": max_ln, "ok": is_ok}
        if not is_ok:
            ceilings_ok = False
            drift_items.append(f"[DEF-01] `{rel_p}` has `{ln_cnt}` lines (exceeds `<= {max_ln}` ceiling).")
    checks.append({
        "id": "def01_line_ceilings",
        "status": "PASS" if ceilings_ok else "DRIFT",
        "details": ceiling_details,
    })

    # 2. DEF-02 Protected Kernel Integrity
    kernel_res = verify_kernel_integrity(ws_root)
    kernel_ok = bool(kernel_res.get("verified"))
    if not kernel_ok:
        drift_items.append(f"[DEF-02] Protected kernel SHA-256 verification failed: {kernel_res}")
    checks.append({
        "id": "def02_kernel_integrity",
        "status": "PASS" if kernel_ok else "DRIFT",
        "details": kernel_res,
    })

    # 3. MCP_BRIDGE Tool Count & tools_manifest.json Parameter Parity
    mcp_tools = MCP_BRIDGE.list_mcp_tools()
    mcp_count = len(mcp_tools)
    manifest_path = os.path.join(ws_root, "tools", "tools_manifest.json")
    manifest_param_mismatches: List[Dict[str, Any]] = []
    manifest_count = 0
    if os.path.isfile(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as mf_fp:
            mf_doc = json.load(mf_fp)
        entries = mf_doc.get("tools", []) if isinstance(mf_doc, dict) else []
        manifest_count = len(entries)
        if os.path.normcase(os.path.realpath(ws_root)) == os.path.normcase(os.path.realpath(_WS_ROOT)):
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                mod_name = str(entry.get("module") or "")
                attr_name = str(entry.get("attr") or entry.get("name") or "")
                try:
                    mod = importlib.import_module(mod_name)
                    fn = getattr(mod, attr_name)
                    sig = inspect.signature(fn)
                    live_params = [
                        p.name
                        for p in sig.parameters.values()
                        if p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
                    ]
                    mf_params = [str(p.get("name")) for p in (entry.get("parameters") or []) if isinstance(p, dict)]
                    if live_params != mf_params:
                        manifest_param_mismatches.append({
                            "tool": attr_name,
                            "manifest_params": mf_params,
                            "live_params": live_params,
                        })
                except Exception as exc:
                    manifest_param_mismatches.append({"tool": attr_name, "error": str(exc)})
    else:
        drift_items.append("[MCP-MANIFEST] `tools/tools_manifest.json` not found.")

    tools_ok = (mcp_count >= 102) and (len(manifest_param_mismatches) == 0) and os.path.isfile(manifest_path)
    if mcp_count < 102:
        drift_items.append(f"[DEF-01] `MCP_BRIDGE` registered `{mcp_count}` tools (expected `>= 102`).")
    for mm in manifest_param_mismatches:
        drift_items.append(f"[TOOL-PARITY] Parameter drift on `{mm.get('tool')}`: {mm}")
    checks.append({
        "id": "mcp_tools_and_manifest_parity",
        "status": "PASS" if tools_ok else "DRIFT",
        "details": {
            "mcp_registered_tools": mcp_count,
            "manifest_static_tools": manifest_count,
            "parameter_mismatches": manifest_param_mismatches,
        },
    })

    # 4. skills_index.json vs skills/**/*.md Blueprint Parity
    skills_idx_path = os.path.join(ws_root, "skills", "skills_index.json")
    missing_skill_mds: List[str] = []
    orphan_skill_mds: List[str] = []
    indexed_skills_count = 0
    disk_skill_mds_count = 0
    if os.path.isfile(skills_idx_path):
        with open(skills_idx_path, "r", encoding="utf-8") as sk_fp:
            sk_doc = json.load(sk_fp)
        sk_map = sk_doc.get("skills", {}) if isinstance(sk_doc, dict) else {}
        indexed_skills_count = len(sk_map)
        referenced_rel_mds = set()
        for slug, meta in sk_map.items():
            md_rel = str((meta or {}).get("md_path") or "").replace("\\", "/").strip()
            if not md_rel:
                missing_skill_mds.append(f"{slug} (empty md_path)")
                continue
            referenced_rel_mds.add(md_rel)
            if not os.path.isfile(os.path.join(ws_root, *md_rel.split("/"))):
                missing_skill_mds.append(f"{slug} -> {md_rel}")
        skills_dir = os.path.join(ws_root, "skills")
        if os.path.isdir(skills_dir):
            for r_dir, _, f_names in os.walk(skills_dir):
                for fn in sorted(f_names):
                    if fn.lower().endswith(".md"):
                        disk_skill_mds_count += 1
                        rel_md = os.path.relpath(os.path.join(r_dir, fn), ws_root).replace("\\", "/")
                        if rel_md not in referenced_rel_mds:
                            orphan_skill_mds.append(rel_md)
    else:
        drift_items.append("[SKILLS-INDEX] `skills/skills_index.json` not found.")

    skills_ok = (
        os.path.isfile(skills_idx_path)
        and indexed_skills_count >= 102
        and not missing_skill_mds
        and not orphan_skill_mds
    )
    if missing_skill_mds:
        drift_items.append(f"[SKILLS-PARITY] Missing skill Markdown files: {missing_skill_mds[:5]}")
    if orphan_skill_mds:
        drift_items.append(f"[SKILLS-PARITY] Unindexed skill Markdown files: {orphan_skill_mds[:5]}")
    checks.append({
        "id": "skills_index_and_markdown_parity",
        "status": "PASS" if skills_ok else "DRIFT",
        "details": {
            "skills_index_count": indexed_skills_count,
            "skills_markdown_count": disk_skill_mds_count,
            "missing_markdown_files": missing_skill_mds,
            "unindexed_markdown_files": orphan_skill_mds,
        },
    })

    # 5. Stale Deprecated Model Identifiers in Active Rules, Docs, Specs & Extra Targets
    doc_candidates: List[str] = []
    for pattern in (".agents/rules/*.md", ".agents/workflows/*.md", "specs/*.md", ".env.example", "README.md"):
        doc_candidates.extend(sorted(glob.glob(os.path.join(ws_root, *pattern.split("/")))))
    for extra_p in (extra_scan_files or ()):
        if extra_p:
            doc_candidates.append(os.path.abspath(extra_p))

    stale_hits: List[Dict[str, Any]] = []
    seen_docs = set()
    for doc_abs in doc_candidates:
        norm_doc = os.path.normcase(os.path.abspath(doc_abs))
        if norm_doc in seen_docs or not os.path.isfile(doc_abs):
            continue
        seen_docs.add(norm_doc)
        try:
            assert_path_not_secret_or_restricted(doc_abs, mode="read")
        except PermissionError:
            continue
        try:
            rel_label = os.path.relpath(doc_abs, ws_root).replace("\\", "/")
            if rel_label.startswith(".."):
                rel_label = os.path.basename(doc_abs)
        except ValueError:
            rel_label = os.path.basename(doc_abs)

        with open(doc_abs, "r", encoding="utf-8", errors="replace") as dfp:
            for lineno, raw_ln in enumerate(dfp, 1):
                if not _STALE_MODEL_RE.search(raw_ln):
                    continue
                low_ln = raw_ln.lower()
                is_extra = extra_scan_files is not None and any(
                    os.path.normcase(os.path.abspath(ep)) == norm_doc for ep in extra_scan_files if ep
                )
                if not is_extra and any(tok in low_ln for tok in _HISTORICAL_DEPRECATION_CONTEXT_TOKENS):
                    continue
                scrubbed_ln, _ = scrub_sensitive_egress(raw_ln.strip()[:240])
                framed_ln, frame_id, _ = frame_untrusted_payload(
                    scrubbed_ln,
                    source=f"drift_scan:{rel_label}:L{lineno}",
                )
                stale_hits.append({
                    "file": rel_label,
                    "line": lineno,
                    "frame_id": frame_id,
                    "excerpt": scrubbed_ln,
                })
                framed_drift_excerpts.append(f"- `{rel_label}:L{lineno}`:\n{framed_ln}")
                drift_items.append(f"[STALE-MODEL] Deprecated model reference in `{rel_label}:L{lineno}`.")

    checks.append({
        "id": "stale_model_identifier_scan",
        "status": "PASS" if len(stale_hits) == 0 else "DRIFT",
        "details": {
            "files_scanned": len(seen_docs),
            "stale_references": stale_hits,
        },
    })

    all_passed = len(drift_items) == 0
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    date_str = time.strftime("%Y-%m-%d")
    ts_iso = time.strftime("%Y-%m-%dT%H:%M:%S%z")

    md_lines: List[str] = [
        f"# Bud_Genius 2.0 • Read-Only Spec-vs-Code Drift Report ({date_str})",
        "",
        f"- **Generated At**: `{ts_iso}`",
        f"- **Workspace Root**: `{ws_root}`",
        f"- **Overall Verdict**: **{'PASS (ZERO DRIFT DETECTED)' if all_passed else f'DRIFT DETECTED ({len(drift_items)} finding(s))'}**",
        f"- **Elapsed**: `{elapsed_ms:.2f} ms`",
        "- **Source Mutation Guarantee**: `STRICTLY READ-ONLY` (`SEC-05` scrubbed, `DEF-03` framed excerpts)",
        "",
        "## 1. Check Summary",
        "",
        "| Check ID | Status | Key Telemetry |",
        "| :--- | :--- | :--- |",
        f"| `def01_line_ceilings` | `{checks[0]['status']}` | "
        + ", ".join(f"`{k}`={v['lines']}/{v['ceiling']}" for k, v in ceiling_details.items())
        + " |",
        f"| `def02_kernel_integrity` | `{checks[1]['status']}` | `verified={kernel_ok}` |",
        f"| `mcp_tools_and_manifest_parity` | `{checks[2]['status']}` | `mcp_tools={mcp_count}`, `manifest_tools={manifest_count}`, `param_mismatches={len(manifest_param_mismatches)}` |",
        f"| `skills_index_and_markdown_parity` | `{checks[3]['status']}` | `skills_index={indexed_skills_count}`, `skills_md={disk_skill_mds_count}` |",
        f"| `stale_model_identifier_scan` | `{checks[4]['status']}` | `docs_scanned={len(seen_docs)}`, `stale_hits={len(stale_hits)}` |",
        "",
        "## 2. Drift Findings",
        "",
    ]
    if not drift_items:
        md_lines.append("- **Zero spec-vs-code drift findings detected.** All ceilings, SHA-256 kernel seals, tool/skill registries, and active model references match specification.")
    else:
        for item in drift_items:
            md_lines.append(f"- {item}")
        if framed_drift_excerpts:
            md_lines.extend(["", "### Framed Untrusted Excerpts (`DEF-03`)", ""] + framed_drift_excerpts)

    markdown_body, _ = scrub_sensitive_egress("\n".join(md_lines) + "\n")
    return {
        "date": date_str,
        "generated_at": ts_iso,
        "workspace_root": ws_root,
        "all_passed": all_passed,
        "drift_count": len(drift_items),
        "drift_items": drift_items,
        "checks": checks,
        "elapsed_ms": elapsed_ms,
        "markdown": markdown_body,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run a strictly read-only Spec-vs-Code drift audit for Bud_Genius 2.0.")
    parser.add_argument("--workspace-root", default="", help="Optional workspace root override.")
    parser.add_argument("--extra-file", action="append", default=[], help="Additional doc/spec file path to scan.")
    parser.add_argument("--output", "-o", default="", help="Explicit Markdown report output path.")
    parser.add_argument("--stdout", action="store_true", help="Print report to stdout without writing a report file.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output instead of Markdown.")
    args = parser.parse_args(list(argv) if argv is not None else None)

    report = generate_drift_report(
        workspace_root=args.workspace_root or None,
        extra_scan_files=args.extra_file or None,
    )

    output_file: Optional[str] = None
    if not args.stdout:
        if args.output:
            output_file = os.path.abspath(args.output)
            assert_path_not_secret_or_restricted(output_file, mode="write")
            os.makedirs(os.path.dirname(output_file), exist_ok=True)
        else:
            audit_dir = resolve_tool_output_dir("Code_Audits")
            output_file = os.path.join(audit_dir, f"{report['date']}_DRIFT_REPORT.md")
        with open(output_file, "w", encoding="utf-8", newline="\n") as out_fp:
            out_fp.write(report["markdown"])
        report["output_file"] = output_file

    if args.json:
        json_out = {k: v for k, v in report.items() if k != "markdown"}
        print(json.dumps(json_out, indent=2))
    else:
        print(report["markdown"], end="")
        if output_file:
            print(f"\nDrift report written to: {output_file}")

    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
