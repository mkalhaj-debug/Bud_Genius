"""
Bud_Genius 2.0 — Clean Public Repository Exporter (`scripts/export_public_repo.py`).
Stages a secret-free, SQLite-free, verified public repository snapshot ready for GitHub publishing:
  - Defaults to `dry_run=True` (read-only audit & candidate manifest).
  - Excludes `.env*` (except `.env.example`), `*.token`, `*.key`, `*.pem`, `*.db*`, logs, caches,
    virtual environments, personal runtime configs (`settings.json`), and temporary AI Studio bundles.
  - Scans every exported text file through `SEC-05` `scrub_sensitive_egress()`.
  - Copies `DEF-02` protected kernel files verbatim after verifying zero secrets and validates
    `verify_kernel_integrity(dest_dir)` on the exported tree.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
from typing import Any, Dict, List, Optional, Set, Tuple

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_WS_ROOT = os.path.dirname(_SCRIPT_DIR)
if _WS_ROOT not in sys.path:
    sys.path.insert(0, _WS_ROOT)

from Bud_Genius_Engine.hard_rail_kernel import PROTECTED_KERNEL_FILES, verify_kernel_integrity
from Bud_Genius_Engine.runtime_security_shields import scrub_sensitive_egress

EXCLUDED_DIRS: Set[str] = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".vscode",
    "legacy_json_backup",
    "_ai_studio_py_copies",
    "complete_code_export",
    "augmented_apps",
    "artifacts",
    "logs",
    "restore_points",
    "Desktop_Outputs",
    "build",
    "dist",
}

EXCLUDED_EXACT_FILENAMES: Set[str] = {
    ".env",
    ".env.local",
    ".env.production",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "credentials.json",
    "token.json",
    "service_account.json",
    "application_default_credentials.json",
    "settings.json",
    "learned_skills.json",
    "assimilated_tools.json",
    "doctor_declined.json",
    "daemon_heartbeat.json",
    "bud_genius_unified_manifest.json",
}

EXCLUDED_PREFIXES = (
    "_ai_studio_",
    "bud_genius_state",
)

EXCLUDED_EXTENSIONS = (
    ".token",
    ".key",
    ".pem",
    ".pfx",
    ".p12",
    ".kdbx",
    ".cer",
    ".crt",
    ".db",
    ".db-wal",
    ".db-shm",
    ".sqlite",
    ".sqlite3",
    ".log",
    ".pid",
    ".signal",
    ".pyc",
    ".pyo",
    ".bak",
    ".tmp",
)

ALLOWED_PUBLIC_EXTENSIONS = (
    ".py",
    ".md",
    ".json",
    ".html",
    ".css",
    ".js",
    ".txt",
    ".toml",
    ".yaml",
    ".yml",
    ".bat",
    ".sh",
    ".cfg",
    ".ini",
    ".spec",
)

ALLOWED_EXACT_FILENAMES: Set[str] = {
    ".gitignore",
    ".gitattributes",
    ".env.example",
    "LICENSE",
    "Dockerfile",
}


_PUBLIC_PERSONAL_SANITIZERS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[A-Za-z0-9._%+\-]+@gmail\.com", re.IGNORECASE), "operator@example.com"),
    (re.compile(r"(Authorization\s*:\s*Bearer\s+)[A-Za-z0-9._\-]{20,}", re.IGNORECASE), r"\1[SEC-05_REDACTED_BEARER_TOKEN]"),
    (re.compile(r"\bAIza[A-Za-z0-9_\-]{20,}\b"), "[SEC-05_REDACTED_GOOGLE_API_KEY]"),
    (re.compile(r"\bG:(?:\\\\|\\|/)+My Drive(?:\\\\|\\|/)+", re.IGNORECASE), "./gdrive_partition/"),
    (re.compile(r"\bG:(?:\\\\|\\|/)+", re.IGNORECASE), "./gdrive_partition/"),
    (re.compile(r"\bE:(?:\\\\|\\|/)+MK(?:\\\\|\\|/)+Bud-Data(?:\\\\|\\|/)+", re.IGNORECASE), "./workspace_data/"),
    (re.compile(r"\bE:(?:\\\\|\\|/)+MK(?:\\\\|\\|/)+", re.IGNORECASE), "./workspace_data/"),
)

_PUBLIC_LEAK_AUDIT_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("gmail_address", re.compile(r"[A-Za-z0-9._%+\-]+@gmail\.com", re.IGNORECASE)),
    ("google_api_key", re.compile(r"\bAIza[A-Za-z0-9_\-]{20,}\b")),
    ("bearer_secret", re.compile(r"Authorization\s*:\s*Bearer\s+(?!\[SEC-05_REDACTED)[A-Za-z0-9._\-]{20,}", re.IGNORECASE)),
    ("gdrive_mount_path", re.compile(r"\bG:(?:\\\\|\\|/)", re.IGNORECASE)),
    ("personal_emk_path", re.compile(r"\bE:(?:\\\\|\\|/)+MK(?:\\\\|\\|/)", re.IGNORECASE)),
)


def _sanitize_public_export_text(text: str) -> Tuple[str, int]:
    out, redactions = scrub_sensitive_egress(text)
    for pat, repl in _PUBLIC_PERSONAL_SANITIZERS:
        out, n = pat.subn(repl, out)
        redactions += n
    return out, redactions


def _audit_public_export_leaks(rel_path: str, text: str) -> List[str]:
    leaks: List[str] = []
    low_rel = rel_path.lower()
    if low_rel.endswith((".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3", ".token", ".key", ".pem")):
        leaks.append(f"{rel_path}:forbidden_extension")
    for category, pat in _PUBLIC_LEAK_AUDIT_PATTERNS:
        if pat.search(text):
            leaks.append(f"{rel_path}:{category}")
    return leaks


def _should_include_file(rel_path: str, filename: str) -> bool:
    low_name = filename.lower()
    if low_name == ".env.example":
        return True
    if low_name in EXCLUDED_EXACT_FILENAMES or low_name.startswith(".env."):
        return False
    if any(low_name.startswith(pref) for pref in EXCLUDED_PREFIXES):
        return False
    if low_name.endswith(EXCLUDED_EXTENSIONS):
        return False
    if filename in ALLOWED_EXACT_FILENAMES:
        return True
    return low_name.endswith(ALLOWED_PUBLIC_EXTENSIONS)


def export_clean_public_repo(
    dest_dir: str = "",
    *,
    dry_run: bool = True,
    workspace_root: Optional[str] = None,
) -> Dict[str, Any]:
    """Scans `workspace_root`, scrubs any residual secrets via `SEC-05`, and optionally writes a clean
    public repository tree to `dest_dir` (`dry_run=True` by default)."""
    t0 = time.perf_counter()
    ws_root = os.path.abspath(workspace_root or _WS_ROOT)
    clean_dest = os.path.abspath(dest_dir) if dest_dir else ""

    if not dry_run:
        if not clean_dest:
            raise ValueError("`dest_dir` is required when `dry_run=False`.")
        ws_norm = os.path.normcase(os.path.realpath(ws_root))
        dest_norm = os.path.normcase(os.path.realpath(clean_dest))
        if dest_norm == ws_norm:
            raise PermissionError("Refusing to overwrite active workspace root in-place.")
        try:
            if os.path.commonpath([ws_norm, dest_norm]) == ws_norm:
                raise PermissionError("`dest_dir` must be located outside the active workspace directory.")
        except ValueError:
            pass

    protected_lower = {p.lower() for p in PROTECTED_KERNEL_FILES}
    selected_files: List[str] = []
    excluded_count = 0
    total_bytes = 0
    secrets_scrubbed_count = 0
    files_scrubbed_count = 0
    residual_leaks: List[str] = []

    for cur_root, dirs, files in os.walk(ws_root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS and (d == ".github" or not d.startswith(".git")))
        for fn in sorted(files):
            abs_src = os.path.join(cur_root, fn)
            rel_p = os.path.relpath(abs_src, ws_root).replace("\\", "/")
            if not _should_include_file(rel_p, fn):
                excluded_count += 1
                continue

            try:
                with open(abs_src, "rb") as src_fp:
                    raw_bytes = src_fp.read()
            except OSError:
                excluded_count += 1
                continue

            raw_text = raw_bytes.decode("utf-8", errors="replace")
            is_protected_kernel = fn.lower() in protected_lower or rel_p.lower() in protected_lower
            if is_protected_kernel:
                scrubbed_text, redactions = scrub_sensitive_egress(raw_text)
                if redactions > 0:
                    raise RuntimeError(
                        f"Protected kernel file '{rel_p}' triggered SEC-05 redaction; refusing to mutate immutable kernel."
                    )
            else:
                scrubbed_text, redactions = _sanitize_public_export_text(raw_text)

            residual_leaks.extend(_audit_public_export_leaks(rel_p, scrubbed_text))

            if redactions > 0:
                secrets_scrubbed_count += redactions
                files_scrubbed_count += 1
                out_bytes = scrubbed_text.encode("utf-8")
            else:
                out_bytes = raw_bytes

            selected_files.append(rel_p)
            total_bytes += len(out_bytes)

            if not dry_run:
                dst_path = os.path.join(clean_dest, *rel_p.split("/"))
                os.makedirs(os.path.dirname(dst_path), exist_ok=True)
                if redactions == 0:
                    shutil.copy2(abs_src, dst_path)
                else:
                    with open(dst_path, "wb") as out_fp:
                        out_fp.write(out_bytes)

    exported_kernel_verified: Optional[bool] = None
    if not dry_run:
        k_check = verify_kernel_integrity(clean_dest)
        exported_kernel_verified = bool(k_check.get("verified"))
        if not exported_kernel_verified:
            raise RuntimeError(f"Exported repository failed DEF-02 kernel integrity check: {k_check}")

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "dry_run": bool(dry_run),
        "workspace_root": ws_root,
        "dest_dir": clean_dest or None,
        "files_selected": len(selected_files),
        "excluded_count": excluded_count,
        "total_bytes": total_bytes,
        "total_mib": round(total_bytes / (1024.0 * 1024.0), 3),
        "secrets_scrubbed_count": secrets_scrubbed_count,
        "files_scrubbed_count": files_scrubbed_count,
        "leak_count": len(residual_leaks),
        "residual_leaks": residual_leaks,
        "zero_leaks_verified": len(residual_leaks) == 0,
        "exported_kernel_verified": exported_kernel_verified,
        "elapsed_ms": elapsed_ms,
        "sample_files": selected_files[:25],
    }


def _main() -> int:
    parser = argparse.ArgumentParser(description="Export a clean, secret-free Bud_Genius public repository tree.")
    parser.add_argument("--output", "-o", default="", help="Destination directory outside workspace (required with --execute).")
    parser.add_argument("--execute", action="store_true", help="Write exported files to --output (default is --dry-run).")
    parser.add_argument("--dry-run", action="store_true", default=False, help="Preview export inventory without writing files.")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON report.")
    args = parser.parse_args()

    is_dry = not args.execute or bool(args.dry_run)
    report = export_clean_public_repo(args.output, dry_run=is_dry)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        mode_lbl = "DRY-RUN PREVIEW" if report["dry_run"] else "EXPORT EXECUTED"
        print(f"Bud_Genius Public Repo Exporter [{mode_lbl}]")
        print(f"  Files Selected : {report['files_selected']} ({report['total_mib']:.3f} MiB)")
        print(f"  Files Excluded : {report['excluded_count']}")
        print(f"  Secrets/Paths Scrubbed: {report['secrets_scrubbed_count']} across {report['files_scrubbed_count']} file(s)")
        print(f"  Residual Leaks : {report['leak_count']} (zero_leaks_verified={report['zero_leaks_verified']})")
        if not report["dry_run"]:
            print(f"  Destination    : {report['dest_dir']}")
            print(f"  Kernel Verified: {report['exported_kernel_verified']}")
        print(f"  Elapsed        : {report['elapsed_ms']:.2f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
