#!/usr/bin/env python3
"""
Bud_Genius 2.0 (v2.0.1) — Automated PyInstaller Windows x64 `.exe` Builder (`scripts/build_windows_exe.py`).

Executes:
  1. Verifies `pyinstaller >= 6.22.0` is installed (installing it automatically if missing).
  2. Verifies `DEF-02` protected kernel SHA-256 & AST integrity pre-build.
  3. Runs `pyinstaller --noconfirm --clean packaging/bud_genius.spec`.
  4. Scans `dist/Bud_Genius/` to enforce `0` `.env`, `.db`, `.db-wal`, `.db-shm`, `.token`, or `AIza...` secrets.
  5. Runs a non-interactive frozen `.exe` smoke check (`Bud_Genius.exe --smoke-test --smoke-test-out ...`).
  6. Packages `dist/Bud_Genius/` into `dist/Bud_Genius_v2.0.1_Windows_x64.zip` and writes `.sha256`.
  7. Emits all sizes and durations in metric SI/IEC units (`MiB`, `ms`, `s`).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from typing import Any, Dict, List, Tuple

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_WS_ROOT = os.path.dirname(_SCRIPT_DIR)
if _WS_ROOT not in sys.path:
    sys.path.insert(0, _WS_ROOT)

from Bud_Genius_Engine.hard_rail_kernel import verify_kernel_integrity

RELEASE_VERSION = "v2.0.1"
ZIP_BASENAME = f"Bud_Genius_{RELEASE_VERSION}_Windows_x64.zip"
MIN_PYINSTALLER_TUPLE = (6, 22, 0)

_GOOGLE_API_KEY_RE = re.compile(rb"(?<![A-Za-z0-9_\-])AIza[A-Za-z0-9_\-]{20,}")
_ALLOWED_PUBLIC_CA_BUNDLES = {"_internal/certifi/cacert.pem", "certifi/cacert.pem"}
_FORBIDDEN_BUNDLE_EXTS = (
    ".db",
    ".db-wal",
    ".db-shm",
    ".sqlite",
    ".sqlite3",
    ".token",
    ".key",
    ".pem",
    ".pfx",
    ".p12",
    ".kdbx",
)
_FORBIDDEN_BUNDLE_FILENAMES = {
    ".env",
    ".env.local",
    ".env.production",
    "credentials.json",
    "token.json",
    "service_account.json",
    "application_default_credentials.json",
    "settings.json",
    "assimilated_tools.json",
    "learned_skills.json",
}


def _parse_version_tuple(ver_str: str) -> Tuple[int, int, int]:
    nums = [int(p) for p in re.findall(r"\d+", ver_str or "")[:3]]
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def ensure_pyinstaller_installed() -> str:
    """Ensures `pyinstaller >= 6.22.0` is available in the active Python environment."""
    try:
        ver = importlib.metadata.version("pyinstaller")
        if _parse_version_tuple(ver) >= MIN_PYINSTALLER_TUPLE:
            return ver
    except importlib.metadata.PackageNotFoundError:
        pass

    subprocess.run(
        [sys.executable, "-m", "pip", "install", "pyinstaller>=6.22.0"],
        check=True,
        cwd=_WS_ROOT,
    )
    return importlib.metadata.version("pyinstaller")


def audit_frozen_bundle_for_leaks(bundle_dir: str) -> Dict[str, Any]:
    """Scans every file in `dist/Bud_Genius/` for forbidden `.env`/`.db`/`.token` files and `AIza` API keys."""
    leaks: List[str] = []
    file_count = 0
    total_bytes = 0

    for cur_root, _, files in os.walk(bundle_dir):
        for fn in sorted(files):
            file_count += 1
            abs_p = os.path.join(cur_root, fn)
            rel_p = os.path.relpath(abs_p, bundle_dir).replace("\\", "/")
            low = fn.lower()
            sz = os.path.getsize(abs_p)
            total_bytes += sz

            if low in _FORBIDDEN_BUNDLE_FILENAMES or (low.startswith(".env.") and low != ".env.example"):
                leaks.append(f"{rel_p}:forbidden_filename")
            if low.endswith(_FORBIDDEN_BUNDLE_EXTS) and rel_p.lower() not in _ALLOWED_PUBLIC_CA_BUNDLES:
                leaks.append(f"{rel_p}:forbidden_extension")

            with open(abs_p, "rb") as fp:
                raw = fp.read()
            if _GOOGLE_API_KEY_RE.search(raw):
                leaks.append(f"{rel_p}:google_api_key_pattern")

    return {
        "file_count": file_count,
        "total_bytes": total_bytes,
        "total_mib": round(total_bytes / (1024.0 * 1024.0), 3),
        "leak_count": len(leaks),
        "leaks": leaks,
    }


def run_frozen_exe_smoke_test(exe_path: str) -> Dict[str, Any]:
    """Executes `Bud_Genius.exe --smoke-test` in an isolated clean temp AppData environment."""
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="bud_exe_smoke_", ignore_cleanup_errors=True) as tmp_dir:
        out_json = os.path.join(tmp_dir, "smoke_result.json")
        clean_env = dict(os.environ)
        clean_env.pop("BUD_WORKSPACE_ROOT", None)
        clean_env.pop("GEMINI_API_KEY", None)
        clean_env.pop("GOOGLE_API_KEY", None)
        clean_env.pop("GEMINI_FREE_API_KEY", None)
        clean_env.pop("GEMINI_PAID_API_KEY", None)
        clean_env["BUD_APPDATA_DIR"] = os.path.join(tmp_dir, "BudGenius")
        clean_env["BUD_GDRIVE_PARTITION_DIR"] = os.path.join(tmp_dir, "Bud_Genius_500GB_Partition")

        proc = subprocess.run(
            [exe_path, "--smoke-test", "--smoke-test-out", out_json],
            cwd=os.path.dirname(os.path.abspath(exe_path)),
            env=clean_env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if proc.returncode != 0 or not os.path.isfile(out_json):
            raise RuntimeError(
                f"Frozen smoke test failed (exit={proc.returncode}, elapsed={elapsed_ms} ms): "
                f"stdout={proc.stdout!r} stderr={proc.stderr!r}"
            )
        with open(out_json, "r", encoding="utf-8") as fp:
            smoke_doc = json.load(fp)
        smoke_doc["elapsed_ms"] = elapsed_ms
        if not (
            smoke_doc.get("frozen") is True
            and smoke_doc.get("ui_index_exists") is True
            and smoke_doc.get("kernel_integrity", {}).get("verified") is True
            and smoke_doc.get("verified") is True
        ):
            raise RuntimeError(f"Frozen smoke test assertions failed: {smoke_doc}")
        return smoke_doc


def create_release_zip_and_sha256(bundle_dir: str, zip_path: str) -> Tuple[int, str, str]:
    """Compresses `dist/Bud_Genius/` into `dist/Bud_Genius_v2.0.1_Windows_x64.zip` and writes `.sha256`."""
    parent_dir = os.path.dirname(os.path.abspath(bundle_dir))
    if os.path.exists(zip_path):
        os.remove(zip_path)

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for cur_root, dirs, files in os.walk(bundle_dir):
            dirs.sort()
            for fn in sorted(files):
                abs_p = os.path.join(cur_root, fn)
                arcname = os.path.relpath(abs_p, parent_dir).replace("\\", "/")
                zf.write(abs_p, arcname)

    h = hashlib.sha256()
    with open(zip_path, "rb") as fp:
        for chunk in iter(lambda: fp.read(1024 * 1024), b""):
            h.update(chunk)
    digest = h.hexdigest()
    sha_path = f"{zip_path}.sha256"
    with open(sha_path, "w", encoding="utf-8", newline="\n") as sfp:
        sfp.write(f"{digest}  {os.path.basename(zip_path)}\n")
    return os.path.getsize(zip_path), digest, sha_path


def build_windows_bundle(*, skip_smoke: bool = False) -> Dict[str, Any]:
    t_start = time.perf_counter()
    pre_kernel = verify_kernel_integrity(_WS_ROOT)
    if not pre_kernel.get("verified"):
        raise RuntimeError(f"Pre-build DEF-02 kernel integrity failed: {pre_kernel}")

    pyi_ver = ensure_pyinstaller_installed()
    spec_path = os.path.join(_WS_ROOT, "packaging", "bud_genius.spec")
    dist_dir = os.path.join(_WS_ROOT, "dist")
    work_dir = os.path.join(_WS_ROOT, "build")

    t_pyi = time.perf_counter()
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            dist_dir,
            "--workpath",
            work_dir,
            spec_path,
        ],
        check=True,
        cwd=_WS_ROOT,
    )
    pyi_elapsed_s = round(time.perf_counter() - t_pyi, 2)

    bundle_dir = os.path.join(dist_dir, "Bud_Genius")
    exe_path = os.path.join(bundle_dir, "Bud_Genius.exe")
    if not os.path.isfile(exe_path):
        raise FileNotFoundError(f"Expected frozen executable missing: {exe_path}")

    leak_audit = audit_frozen_bundle_for_leaks(bundle_dir)
    if leak_audit["leak_count"] > 0:
        raise RuntimeError(f"Frozen bundle failed zero-leak gate: {leak_audit['leaks']}")

    smoke_report = None if skip_smoke else run_frozen_exe_smoke_test(exe_path)

    t_zip = time.perf_counter()
    zip_path = os.path.join(dist_dir, ZIP_BASENAME)
    zip_bytes, sha256_hex, sha_path = create_release_zip_and_sha256(bundle_dir, zip_path)
    zip_elapsed_s = round(time.perf_counter() - t_zip, 2)
    total_elapsed_s = round(time.perf_counter() - t_start, 2)

    return {
        "version": RELEASE_VERSION,
        "pyinstaller_version": pyi_ver,
        "exe_path": exe_path,
        "exe_mib": round(os.path.getsize(exe_path) / (1024.0 * 1024.0), 3),
        "onedir_path": bundle_dir,
        "onedir_files": leak_audit["file_count"],
        "onedir_mib": leak_audit["total_mib"],
        "leak_count": leak_audit["leak_count"],
        "zip_path": zip_path,
        "zip_bytes": zip_bytes,
        "zip_mib": round(zip_bytes / (1024.0 * 1024.0), 3),
        "sha256": sha256_hex,
        "sha256_path": sha_path,
        "smoke_test": smoke_report,
        "pyinstaller_elapsed_s": pyi_elapsed_s,
        "zip_elapsed_s": zip_elapsed_s,
        "total_elapsed_s": total_elapsed_s,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build standalone Windows x64 PyInstaller bundle for Bud_Genius 2.0.")
    parser.add_argument("--skip-smoke", action="store_true", help="Skip post-build frozen .exe smoke test.")
    parser.add_argument("--json", action="store_true", help="Emit JSON build summary.")
    args = parser.parse_args(argv)

    report = build_windows_bundle(skip_smoke=bool(args.skip_smoke))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Bud_Genius {report['version']} Windows x64 Build Complete ({report['total_elapsed_s']:.2f} s)")
        print(f"  PyInstaller    : v{report['pyinstaller_version']} ({report['pyinstaller_elapsed_s']:.2f} s)")
        print(f"  Executable     : {report['exe_path']} ({report['exe_mib']:.3f} MiB)")
        print(f"  Bundle Folder  : {report['onedir_path']} ({report['onedir_files']} files, {report['onedir_mib']:.3f} MiB)")
        print(f"  Leak Audit     : {report['leak_count']} secret/database leaks")
        if report["smoke_test"]:
            sm = report["smoke_test"]
            print(
                f"  Frozen Smoke   : verified={sm['verified']} (frozen={sm['frozen']}, "
                f"tools={sm['tools_count']}, skills={sm['skills_count']}, {sm['elapsed_ms']:.2f} ms)"
            )
        print(f"  Release Zip    : {report['zip_path']} ({report['zip_mib']:.3f} MiB, {report['zip_elapsed_s']:.2f} s)")
        print(f"  SHA-256        : {report['sha256']}")
        print(f"  Checksum File  : {report['sha256_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
