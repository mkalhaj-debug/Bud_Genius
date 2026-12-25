"""
Bud_Genius 2.0 — Vetted Open-Source Software Discovery & Local Pre-Check Backends
Companion module for `Bud_Genius_Engine/oss_provisioner.py` (Consecutive Split 4).
"""

from __future__ import annotations

import importlib.metadata as importlib_meta
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

try:
    from .runtime_security_shields import (
        build_scrubbed_subprocess_env,
        safe_urlopen,
        scrub_sensitive_egress,
    )
    from .untrusted_ingress_guard import inspect_and_frame_untrusted_input
except ImportError:
    from runtime_security_shields import (  # type: ignore
        build_scrubbed_subprocess_env,
        safe_urlopen,
        scrub_sensitive_egress,
    )
    from untrusted_ingress_guard import inspect_and_frame_untrusted_input  # type: ignore

ALLOWED_OSS_LICENSE_TOKENS: Tuple[str, ...] = (
    "mit",
    "apache",
    "bsd",
    "isc",
    "mpl",
    "lgpl",
    "gpl",
    "agpl",
    "psf",
    "python software foundation",
    "unlicense",
    "cc0",
    "cc-by",
    "zlib",
    "artistic",
    "epl",
    "eclipse public",
    "boost",
    "bsl",
    "0bsd",
    "public domain",
    "osi approved",
    "wtfpl",
    "postgresql",
)

REJECTED_NON_OSS_LICENSE_TOKENS: Tuple[str, ...] = (
    "proprietary",
    "commercial",
    "shareware",
    "trialware",
    "trial",
    "freeware",
    "all rights reserved",
    "closed source",
    "unlicensed",
    "other/proprietary",
    "non-commercial",
)

DISALLOWED_THIRD_PARTY_AI_PACKAGES = frozenset({
    "openai",
    "anthropic",
    "kimi",
    "moonshot",
})

_COMMON_CLI_ALIASES: Dict[str, Tuple[str, ...]] = {
    "ripgrep": ("rg", "ripgrep"),
    "burntsushi.ripgrep.msvc": ("rg",),
    "jqlang.jq": ("jq",),
    "gyan.ffmpeg": ("ffmpeg",),
    "git.git": ("git",),
    "sharkdp.fd": ("fd",),
    "sharkdp.bat": ("bat",),
    "graphviz.graphviz": ("dot",),
    "7zip.7zip": ("7z",),
}

_SHELL_METACHAR_OR_SCRIPT_RE = re.compile(
    r"(?:[;&|`$><\r\n]|https?://|ftp://|file://|git\+|\.(?:ps1|bat|cmd|vbs|sh|msi|exe)\b|"
    r"\b(?:invoke-expression|iex|curl|wget)\b)",
    re.IGNORECASE,
)
_PYPI_PKG_ID_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._\-]{0,98}[A-Za-z0-9])?$")
_WINGET_PKG_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+\-]{1,120}$")
_GITHUB_REPO_RE = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$")
_SAFE_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+\-]{0,48}$")
_SHA256_HEX_RE = re.compile(r"^(?:sha256:)?([0-9a-fA-F]{64})$")


def _active_urlopen() -> Any:
    parent = sys.modules.get("Bud_Genius_Engine.oss_provisioner") or sys.modules.get("oss_provisioner")
    return getattr(parent, "safe_urlopen", safe_urlopen) if parent is not None else safe_urlopen


def _active_subproc_run() -> Any:
    parent = sys.modules.get("Bud_Genius_Engine.oss_provisioner") or sys.modules.get("oss_provisioner")
    sub_mod = getattr(parent, "subprocess", subprocess) if parent is not None else subprocess
    return getattr(sub_mod, "run", subprocess.run)


def _subproc_kwargs(timeout: float = 10.0) -> Dict[str, Any]:
    kw: Dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "env": build_scrubbed_subprocess_env(),
        "shell": False,
    }
    if sys.platform.startswith("win"):
        kw["creationflags"] = 0x08000000
    return kw


def is_acceptable_oss_license(license_str: str) -> bool:
    """Returns True only if `license_str` clearly identifies an open-source / OSI-approved license."""
    low = (license_str or "").strip().lower()
    if not low or low in ("unknown", "none", "n/a", "noassertion", "null"):
        return False
    if any(bad in low for bad in REJECTED_NON_OSS_LICENSE_TOKENS):
        return False
    return any(tok in low for tok in ALLOWED_OSS_LICENSE_TOKENS)


def normalize_and_validate_digest(digest_str: str) -> Tuple[bool, str]:
    """Validates a 64-hex SHA-256 package/installer digest and normalizes to `sha256:<lowercase>`."""
    raw = (digest_str or "").strip()
    m = _SHA256_HEX_RE.match(raw)
    if not m:
        return False, ""
    return True, f"sha256:{m.group(1).lower()}"


def _derive_cli_candidates(query_or_id: str) -> List[str]:
    clean = (query_or_id or "").strip()
    low = clean.lower()
    cands: List[str] = []
    if low in _COMMON_CLI_ALIASES:
        cands.extend(_COMMON_CLI_ALIASES[low])
    if re.fullmatch(r"[A-Za-z0-9_\-]+", clean):
        cands.append(clean)
    if "." in clean and "/" not in clean:
        tail = clean.split(".")[-1]
        if tail.lower() in ("msvc", "gnu", "cli", "portable") and len(clean.split(".")) >= 2:
            tail = clean.split(".")[-2]
        if re.fullmatch(r"[A-Za-z0-9_\-]+", tail):
            if tail.lower() in _COMMON_CLI_ALIASES:
                cands.extend(_COMMON_CLI_ALIASES[tail.lower()])
            cands.append(tail)
    seen = set()
    ordered: List[str] = []
    for c in cands:
        cl = c.lower()
        if cl not in seen:
            seen.add(cl)
            ordered.append(c)
    return ordered


def check_local_software_presence(
    query_or_id: str,
    *,
    ecosystem: str = "auto",
    check_winget: bool = False,
) -> Dict[str, Any]:
    """Checks local CLI PATH (`shutil.which`), installed Python distributions (`importlib.metadata`),
    and optionally `winget list` before performing any online discovery or installation."""
    raw = (query_or_id or "").strip()
    eco = (ecosystem or "auto").strip().lower()
    cli_path = ""
    cli_version = ""
    py_pkg: Optional[Dict[str, Any]] = None
    winget_pkg: Optional[Dict[str, Any]] = None

    if not raw or _SHELL_METACHAR_OR_SCRIPT_RE.search(raw):
        return {
            "already_installed": False,
            "cli_binary_path": "",
            "cli_version": "",
            "python_package": None,
            "winget_installed": None,
            "summary": "No valid local software identifier matched.",
        }

    if eco in ("auto", "cli", "winget"):
        for bin_cand in _derive_cli_candidates(raw):
            found_bin = shutil.which(bin_cand)
            if found_bin:
                cli_path = found_bin
                try:
                    proc = _active_subproc_run()([found_bin, "--version"], **_subproc_kwargs(timeout=3.5))
                    first_ln = ((proc.stdout or proc.stderr or "").strip().splitlines() or [""])[0].strip()
                    cli_version = first_ln[:120]
                except Exception:
                    cli_version = "detected"
                break

    if eco in ("auto", "pypi", "python") and "." not in raw and "/" not in raw:
        for name_variant in (raw, raw.replace("-", "_"), raw.replace("_", "-")):
            try:
                dist = importlib_meta.distribution(name_variant)
                meta = dist.metadata
                lic = str(meta.get("License-Expression") or meta.get("License") or "").strip().splitlines()[0:1]
                lic_str = lic[0].strip() if lic else ""
                if not lic_str:
                    for clf in meta.get_all("Classifier") or []:
                        if "License ::" in clf:
                            lic_str = clf.split("::")[-1].strip()
                            break
                py_pkg = {
                    "name": str(meta.get("Name") or name_variant),
                    "version": str(dist.version or ""),
                    "license": lic_str,
                }
                break
            except importlib_meta.PackageNotFoundError:
                continue
            except Exception:
                continue

    if check_winget and eco in ("auto", "winget") and shutil.which("winget") and _WINGET_PKG_ID_RE.match(raw):
        try:
            proc = _active_subproc_run()(
                ["winget", "list", "--exact", "--id", raw, "--accept-source-agreements"],
                **_subproc_kwargs(timeout=8.0),
            )
            out_txt = (proc.stdout or "").strip()
            if proc.returncode == 0 and raw.lower() in out_txt.lower() and "no installed package" not in out_txt.lower():
                winget_pkg = {"package_id": raw, "raw_match": out_txt.splitlines()[-1].strip()[:160]}
        except Exception:
            winget_pkg = None

    already = bool(cli_path or py_pkg or winget_pkg)
    bits: List[str] = []
    if cli_path:
        bits.append(f"CLI binary at `{cli_path}` ({cli_version or 'installed'})")
    if py_pkg:
        bits.append(f"Python package `{py_pkg['name']}=={py_pkg['version']}`")
    if winget_pkg:
        bits.append(f"winget package `{winget_pkg['package_id']}`")
    summary = ("Found locally: " + "; ".join(bits)) if bits else f"`{raw}` is not currently installed locally."

    return {
        "already_installed": already,
        "cli_binary_path": cli_path,
        "cli_version": cli_version,
        "python_package": py_pkg,
        "winget_installed": winget_pkg,
        "summary": summary,
    }


def _frame_external_description(raw_desc: str, source_label: str) -> Tuple[str, bool, List[str]]:
    clean_desc, _ = scrub_sensitive_egress(str(raw_desc or "").strip()[:1200])
    inspected = inspect_and_frame_untrusted_input(
        clean_desc or "(no upstream description provided)",
        source=source_label,
        block_on_hijack=False,
    )
    return (
        str(inspected.get("framed_payload") or ""),
        bool(inspected.get("injection_detected", False)),
        list(inspected.get("matched_rules") or []),
    )


def _query_pypi_candidate(package_name: str, requested_version: str = "") -> Optional[Dict[str, Any]]:
    slug = package_name.strip()
    if not _PYPI_PKG_ID_RE.match(slug):
        return None
    ver_clean = requested_version.strip()
    if ver_clean and not _SAFE_VERSION_RE.match(ver_clean):
        return None

    url = (
        f"https://pypi.org/pypi/{urllib.parse.quote(slug)}/{urllib.parse.quote(ver_clean)}/json"
        if ver_clean
        else f"https://pypi.org/pypi/{urllib.parse.quote(slug)}/json"
    )
    try:
        raw_bytes = _active_urlopen()(url, timeout=6.0, max_bytes=1_500_000, user_agent="BudGenius-OSSProvisioner/2.0")
        doc = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError, PermissionError, OSError):
        return None

    if not isinstance(doc, dict) or not isinstance(doc.get("info"), dict):
        return None

    info = doc["info"]
    canonical_name = str(info.get("name") or slug).strip()
    version = str(info.get("version") or ver_clean or "").strip()

    lic_str = str(info.get("license_expression") or "").strip()
    if not lic_str:
        raw_lic = str(info.get("license") or "").strip()
        first_lic_line = raw_lic.splitlines()[0].strip() if raw_lic else ""
        if len(first_lic_line) <= 80:
            lic_str = first_lic_line
    if not lic_str:
        for clf in info.get("classifiers") or []:
            if isinstance(clf, str) and "License ::" in clf:
                lic_str = clf.split("::")[-1].strip()
                break

    urls_list = doc.get("urls") if isinstance(doc.get("urls"), list) else []
    chosen_art: Optional[Dict[str, Any]] = None
    for art in urls_list:
        if isinstance(art, dict) and art.get("packagetype") == "bdist_wheel":
            chosen_art = art
            break
    if chosen_art is None:
        for art in urls_list:
            if isinstance(art, dict):
                chosen_art = art
                break

    sha_hex = ""
    has_wheel = False
    if chosen_art:
        has_wheel = chosen_art.get("packagetype") == "bdist_wheel"
        digests = chosen_art.get("digests") if isinstance(chosen_art.get("digests"), dict) else {}
        sha_hex = str(digests.get("sha256") or "").strip()
    _, norm_digest = normalize_and_validate_digest(sha_hex)

    summary_raw = str(info.get("summary") or "").strip()
    framed_desc, tainted, hijack_rules = _frame_external_description(summary_raw, f"pypi:{canonical_name}")
    install_cmd = (
        f'"{sys.executable}" -m pip install --disable-pip-version-check --no-input --only-binary=:all: '
        f'"{canonical_name}=={version}"'
    )
    uninstall_cmd = f'"{sys.executable}" -m pip uninstall -y "{canonical_name}"'

    return {
        "name": canonical_name,
        "package_id": canonical_name,
        "ecosystem": "pypi",
        "version": version,
        "license": lic_str or "UNKNOWN",
        "license_verified_oss": is_acceptable_oss_license(lic_str),
        "digest": norm_digest,
        "has_binary_wheel": has_wheel,
        "source_url": f"https://pypi.org/project/{canonical_name}/{version}/",
        "install_command": install_cmd,
        "uninstall_command": uninstall_cmd,
        "description_framed": framed_desc,
        "tainted_metadata": tainted,
        "hijack_rules": hijack_rules,
    }


def _parse_winget_show_output(raw_output: str, fallback_id: str) -> Optional[Dict[str, Any]]:
    if not raw_output or "no package found" in raw_output.lower():
        return None
    name = fallback_id
    pkg_id = fallback_id
    m_found = re.search(r"Found\s+(.+?)\s+\[([^\]]+)\]", raw_output)
    if m_found:
        name = m_found.group(1).strip()
        pkg_id = m_found.group(2).strip()

    def _field(label: str) -> str:
        m = re.search(rf"(?im)^\s*{re.escape(label)}\s*:\s*(.+)$", raw_output)
        return m.group(1).strip() if m else ""

    version = _field("Version")
    license_str = _field("License")
    sha_raw = _field("Installer SHA256")
    homepage = _field("Homepage") or _field("Publisher Url") or _field("Installer Url")
    desc = _field("Description") or _field("Short Description")
    if not version:
        return None

    _, norm_digest = normalize_and_validate_digest(sha_raw)
    framed_desc, tainted, hijack_rules = _frame_external_description(desc, f"winget:{pkg_id}")
    install_cmd = (
        f"winget install --exact --id {pkg_id} --version {version} "
        f"--source winget --scope user --accept-package-agreements --accept-source-agreements"
    )
    uninstall_cmd = f"winget uninstall --exact --id {pkg_id} --accept-source-agreements"

    return {
        "name": name,
        "package_id": pkg_id,
        "ecosystem": "winget",
        "version": version,
        "license": license_str or "UNKNOWN",
        "license_verified_oss": is_acceptable_oss_license(license_str),
        "digest": norm_digest,
        "source_url": homepage,
        "install_command": install_cmd,
        "uninstall_command": uninstall_cmd,
        "description_framed": framed_desc,
        "tainted_metadata": tainted,
        "hijack_rules": hijack_rules,
    }


def _query_winget_show_exact(package_id: str, requested_version: str = "") -> Optional[Dict[str, Any]]:
    if not shutil.which("winget") or not _WINGET_PKG_ID_RE.match(package_id):
        return None
    argv = ["winget", "show", "--exact", "--id", package_id, "--source", "winget", "--accept-source-agreements"]
    if requested_version and _SAFE_VERSION_RE.match(requested_version):
        argv.extend(["--version", requested_version])
    try:
        proc = _active_subproc_run()(argv, **_subproc_kwargs(timeout=10.0))
    except Exception:
        return None
    if proc.returncode != 0 and not (proc.stdout or "").strip():
        return None
    return _parse_winget_show_output(proc.stdout or "", fallback_id=package_id)


def _search_winget_candidates(query: str, max_results: int = 3) -> List[Dict[str, Any]]:
    if not shutil.which("winget"):
        return []
    clean_q = query.strip()
    if not clean_q or _SHELL_METACHAR_OR_SCRIPT_RE.search(clean_q):
        return []
    if "." in clean_q and " " not in clean_q and _WINGET_PKG_ID_RE.match(clean_q):
        exact = _query_winget_show_exact(clean_q)
        if exact is not None:
            return [exact]

    try:
        proc = _active_subproc_run()(
            [
                "winget",
                "search",
                "--query",
                clean_q,
                "--source",
                "winget",
                "--count",
                str(max(1, min(10, int(max_results)))),
                "--accept-source-agreements",
            ],
            **_subproc_kwargs(timeout=10.0),
        )
    except Exception:
        return []

    lines = (proc.stdout or "").splitlines()
    header_idx = -1
    id_col = -1
    ver_col = -1
    for idx, ln in enumerate(lines):
        if "Name" in ln and "Id" in ln and "Version" in ln:
            header_idx = idx
            id_col = ln.find("Id")
            ver_col = ln.find("Version")
            break
    if header_idx < 0 or id_col < 0 or ver_col <= id_col:
        return []

    candidate_ids: List[str] = []
    for ln in lines[header_idx + 1 :]:
        s = ln.strip()
        if not s or set(s) <= {"-"} or len(ln) < ver_col:
            continue
        cand_id = ln[id_col:ver_col].strip().split()[0] if ln[id_col:ver_col].strip() else ""
        if cand_id and _WINGET_PKG_ID_RE.match(cand_id) and cand_id not in candidate_ids:
            candidate_ids.append(cand_id)
        if len(candidate_ids) >= max(1, min(5, int(max_results))):
            break

    out: List[Dict[str, Any]] = []
    for cid in candidate_ids:
        shown = _query_winget_show_exact(cid)
        if shown is not None:
            out.append(shown)
    return out


def _query_github_repo_metadata(repo_slug: str) -> Optional[Dict[str, Any]]:
    slug = repo_slug.strip().strip("/")
    if not _GITHUB_REPO_RE.match(slug):
        return None
    api_url = f"https://api.github.com/repos/{slug}"
    try:
        raw_bytes = _active_urlopen()(api_url, timeout=6.0, max_bytes=1_000_000, user_agent="BudGenius-OSSProvisioner/2.0")
        repo = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError, PermissionError, OSError):
        return None
    if not isinstance(repo, dict) or not repo.get("full_name"):
        return None

    full_name = str(repo["full_name"])
    lic_obj = repo.get("license") if isinstance(repo.get("license"), dict) else {}
    spdx = str(lic_obj.get("spdx_id") or lic_obj.get("name") or "UNKNOWN")
    default_branch = str(repo.get("default_branch") or "main")
    desc_raw = str(repo.get("description") or "")
    framed_desc, tainted, hijack_rules = _frame_external_description(desc_raw, f"github:{full_name}")

    return {
        "name": str(repo.get("name") or full_name),
        "package_id": full_name,
        "ecosystem": "github",
        "version": default_branch,
        "license": spdx,
        "license_verified_oss": is_acceptable_oss_license(spdx),
        "digest": "",
        "source_url": str(repo.get("html_url") or f"https://github.com/{full_name}"),
        "install_command": f"# Metadata reference only — install via vetted winget/pypi package ID for {full_name}",
        "uninstall_command": "# N/A (GitHub metadata discovery does not run raw repo scripts)",
        "description_framed": framed_desc,
        "tainted_metadata": tainted,
        "hijack_rules": hijack_rules,
    }
