"""
Bud_Genius 2.0 — Controlled Open-Source Software Discovery & Local Installer (`oss_provisioner.py`)
Aligned with GEAR Phases 1–4 (`mcp_bridge.py`, `adk_orchestrator.py`, `sqlite_state_store.py`,
`hard_rail_kernel.py`), Hard-Rail Rules 4–6, and `DEF-01`–`DEF-03`:

Capabilities:
  1. Local Pre-Check First (`check_local_software_presence`):
     - Checks whether the requested CLI binary or Python package already exists on the local host
       (`shutil.which`, `importlib.metadata`, or `winget list`) before making external queries.
  2. Vetted Official Discovery (`discover_oss_candidates`):
     - Queries official sources (`winget search` / `winget show`, PyPI JSON API, and optional
       GitHub repository metadata via `SEC-03` SSRF-safe HTTPS), returning structured candidates
       with name, package/repo ID, SPDX/OSI license, version, SHA-256 digest, and install/rollback commands.
     - Frames all upstream descriptions/READMEs through `DEF-03` (`inspect_and_frame_untrusted_input`).
  3. Supply-Chain & Hard-Rail Guarded Installation (`install_oss_package`):
     - Enforces `DEF-02` protected-kernel immutability (`assert_target_not_protected`) and
       `RESILIENT_GOVERNANCE` Hard-Rail Rules 4–6.
     - Defaults to `dry_run=True` preview mode and requires explicit `user_approved=True` clearance
       before running mutating commands (`shell=False`, scrubbed environment `SEC-01`).
     - Verifies exact package existence, open-source license, and SHA-256 digest; logs every check,
       approval status, version, timestamp, and uninstall command to `oss_install_ledger` in SQLite.
     - Halts cleanly under Hard-Rail Rule 4 (`80.0%` safe boundary) with plain-English explanations
       and manual steps whenever a candidate is ambiguous, unapproved, unlicensed, missing a digest,
       tainted by `DEF-03`, or fails installation—never executing arbitrary scripts.
"""

from __future__ import annotations

import importlib.metadata as importlib_meta
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    from ._oss_discovery_backends import (  # noqa: F401
        ALLOWED_OSS_LICENSE_TOKENS,
        DISALLOWED_THIRD_PARTY_AI_PACKAGES,
        REJECTED_NON_OSS_LICENSE_TOKENS,
        _COMMON_CLI_ALIASES,
        _GITHUB_REPO_RE,
        _PYPI_PKG_ID_RE,
        _SAFE_VERSION_RE,
        _SHA256_HEX_RE,
        _SHELL_METACHAR_OR_SCRIPT_RE,
        _WINGET_PKG_ID_RE,
        _derive_cli_candidates,
        _frame_external_description,
        _parse_winget_show_output,
        _query_github_repo_metadata,
        _query_pypi_candidate,
        _query_winget_show_exact,
        _search_winget_candidates,
        _subproc_kwargs,
        check_local_software_presence,
        is_acceptable_oss_license,
        normalize_and_validate_digest,
    )
    from .hard_rail_kernel import RESILIENT_GOVERNANCE, assert_target_not_protected
    from .runtime_security_shields import (
        build_scrubbed_subprocess_env,
        safe_urlopen,
        scrub_sensitive_egress,
    )
    from .sqlite_state_store import SQLITE_STATE_STORE, SQLiteStateStore
    from .untrusted_ingress_guard import inspect_and_frame_untrusted_input
except ImportError:
    from _oss_discovery_backends import (  # type: ignore # noqa: F401
        ALLOWED_OSS_LICENSE_TOKENS,
        DISALLOWED_THIRD_PARTY_AI_PACKAGES,
        REJECTED_NON_OSS_LICENSE_TOKENS,
        _COMMON_CLI_ALIASES,
        _GITHUB_REPO_RE,
        _PYPI_PKG_ID_RE,
        _SAFE_VERSION_RE,
        _SHA256_HEX_RE,
        _SHELL_METACHAR_OR_SCRIPT_RE,
        _WINGET_PKG_ID_RE,
        _derive_cli_candidates,
        _frame_external_description,
        _parse_winget_show_output,
        _query_github_repo_metadata,
        _query_pypi_candidate,
        _query_winget_show_exact,
        _search_winget_candidates,
        _subproc_kwargs,
        check_local_software_presence,
        is_acceptable_oss_license,
        normalize_and_validate_digest,
    )
    from hard_rail_kernel import RESILIENT_GOVERNANCE, assert_target_not_protected  # type: ignore
    from runtime_security_shields import (  # type: ignore
        build_scrubbed_subprocess_env,
        safe_urlopen,
        scrub_sensitive_egress,
    )
    from sqlite_state_store import SQLITE_STATE_STORE, SQLiteStateStore  # type: ignore
    from untrusted_ingress_guard import inspect_and_frame_untrusted_input  # type: ignore


def discover_oss_candidates(
    query: str,
    *,
    ecosystem: str = "auto",
    max_results: int = 5,
    include_github: bool = False,
    online_when_installed: bool = False,
) -> Dict[str, Any]:
    """Safely discovers open-source software candidates after checking local installation presence first."""
    clean_q = (query or "").strip()
    eco = (ecosystem or "auto").strip().lower()
    cap = max(1, min(10, int(max_results)))

    if not clean_q:
        return {
            "allowed": False,
            "status": "INVALID_EMPTY_QUERY",
            "query": "",
            "local_precheck": None,
            "candidates": [],
            "message": "Provide a non-empty open-source tool or package name to search.",
        }

    # DEF-02 & Hard-Rail pre-check
    assert_target_not_protected(clean_q)
    verdict = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails(f"discover open source software {clean_q}")
    if not verdict.get("allowed", True):
        return {
            "allowed": False,
            "status": str(verdict.get("status", "HARD_RAIL_BLOCKED")),
            "weight_pct": float(verdict.get("weight_pct", 0.0)),
            "query": clean_q,
            "local_precheck": None,
            "candidates": [],
            "message": str(verdict.get("response") or "Blocked by Hard-Rail governance."),
        }

    if _SHELL_METACHAR_OR_SCRIPT_RE.search(clean_q):
        return {
            "allowed": False,
            "status": "RULE4_UNSAFE_QUERY_HALT",
            "weight_pct": 80.0,
            "query": clean_q,
            "local_precheck": None,
            "candidates": [],
            "message": (
                "Halted under Hard-Rail Rule 4: software queries must be plain package or CLI identifiers "
                "(no shell operators, script paths, or direct download URLs)."
            ),
        }

    # 1. Local pre-check FIRST
    local_info = check_local_software_presence(clean_q, ecosystem=eco, check_winget=(eco == "winget"))
    if local_info["already_installed"] and not online_when_installed:
        return {
            "allowed": True,
            "status": "ALREADY_INSTALLED_LOCAL",
            "query": clean_q,
            "ecosystem": eco,
            "local_precheck": local_info,
            "candidates": [],
            "message": local_info["summary"],
        }

    # 2. Vetted Official Discovery
    candidates: List[Dict[str, Any]] = []
    if eco in ("auto", "pypi", "python"):
        pypi_cand = _query_pypi_candidate(clean_q)
        if pypi_cand is not None:
            candidates.append(pypi_cand)

    if eco in ("auto", "winget", "cli") and len(candidates) < cap:
        wg_cands = _search_winget_candidates(clean_q, max_results=max(1, cap - len(candidates)))
        candidates.extend(wg_cands)

    if (include_github or eco == "github" or _GITHUB_REPO_RE.match(clean_q)) and len(candidates) < cap:
        gh_cand = _query_github_repo_metadata(clean_q)
        if gh_cand is not None:
            candidates.append(gh_cand)

    return {
        "allowed": True,
        "status": "CANDIDATES_FOUND" if candidates else "NO_VETTED_CANDIDATES_FOUND",
        "query": clean_q,
        "ecosystem": eco,
        "local_precheck": local_info,
        "candidates": candidates[:cap],
        "message": (
            f"Found {len(candidates[:cap])} vetted open-source candidate(s) for `{clean_q}`."
            if candidates
            else f"No vetted official winget/PyPI package matched `{clean_q}`."
        ),
    }


def _build_scoped_install_argv(ecosystem: str, package_id: str, version: str) -> Tuple[List[str], str, str]:
    """Constructs deterministic `shell=False` install argv, display install command, and rollback command."""
    if ecosystem == "winget":
        argv = [
            "winget", "install", "--exact", "--id", package_id,
            "--version", version, "--source", "winget", "--scope", "user",
            "--accept-package-agreements", "--accept-source-agreements",
        ]
        install_cmd = " ".join(argv)
        uninstall_cmd = f"winget uninstall --exact --id {package_id} --accept-source-agreements"
        return argv, install_cmd, uninstall_cmd

    if ecosystem == "pypi":
        argv = [
            sys.executable, "-m", "pip", "install",
            "--disable-pip-version-check", "--no-input", "--only-binary=:all:",
            f"{package_id}=={version}",
        ]
        install_cmd = f'"{sys.executable}" -m pip install --disable-pip-version-check --no-input --only-binary=:all: "{package_id}=={version}"'
        uninstall_cmd = f'"{sys.executable}" -m pip uninstall -y "{package_id}"'
        return argv, install_cmd, uninstall_cmd

    raise ValueError(f"Unsupported installation ecosystem '{ecosystem}' (only 'winget' and 'pypi' are permitted).")


def install_oss_package(
    package_id: str,
    *,
    ecosystem: str = "auto",
    version: str = "",
    dry_run: bool = True,
    user_approved: bool = False,
    require_osi_license: bool = True,
    require_digest: bool = True,
    candidate_metadata: Optional[Dict[str, Any]] = None,
    state_store: Optional[SQLiteStateStore] = None,
) -> Dict[str, Any]:
    """Validates and plans (or installs when `dry_run=False` and `user_approved=True`) a vetted OSS package,
    recording every check and rollback command into SQLite `oss_install_ledger`."""
    store = state_store or SQLITE_STATE_STORE
    clean_id = (package_id or "").strip()
    clean_ver = (version or "").strip()
    eco = (ecosystem or "auto").strip().lower()
    if eco == "python":
        eco = "pypi"

    def _halt_and_log(
        *,
        status: str,
        approval_status: str,
        explanation: str,
        manual_steps: Sequence[str],
        weight_pct: float = 80.0,
        cand: Optional[Dict[str, Any]] = None,
        install_cmd: str = "",
        uninstall_cmd: str = "",
    ) -> Dict[str, Any]:
        c_dict = cand or {}
        ledger_rec = store.record_oss_install_ledger(
            action="install" if not dry_run else "dry_run",
            ecosystem=str(c_dict.get("ecosystem") or eco or "auto"),
            package_id=clean_id or "<empty>",
            package_name=str(c_dict.get("name") or clean_id),
            version=str(c_dict.get("version") or clean_ver),
            license_name=str(c_dict.get("license") or ""),
            digest=str(c_dict.get("digest") or ""),
            dry_run=bool(dry_run),
            approval_status=approval_status,
            status=status,
            install_command=install_cmd or str(c_dict.get("install_command") or ""),
            uninstall_command=uninstall_cmd or str(c_dict.get("uninstall_command") or ""),
            details={"explanation": explanation, "manual_steps": list(manual_steps), "weight_pct": weight_pct},
        )
        return {
            "ok": False,
            "executed": False,
            "dry_run": bool(dry_run),
            "status": status,
            "weight_pct": weight_pct,
            "ledger_id": ledger_rec["ledger_id"],
            "ledger_entry": ledger_rec,
            "package_id": clean_id,
            "ecosystem": str(c_dict.get("ecosystem") or eco),
            "candidate": c_dict or None,
            "install_command": ledger_rec["install_command"],
            "uninstall_command": ledger_rec["uninstall_command"],
            "explanation": explanation,
            "manual_steps": list(manual_steps),
        }

    # Gate 1: DEF-02 Protected Kernel Immutability
    try:
        assert_target_not_protected(clean_id)
        if clean_ver:
            assert_target_not_protected(clean_ver)
    except PermissionError as pe:
        return _halt_and_log(
            status="BLOCKED_DEF02_PROTECTED_KERNEL",
            approval_status="DENIED_DEF02",
            explanation=str(pe),
            manual_steps=["Protected Hard-Rail kernel files are immutable and cannot be targeted by package installers."],
            weight_pct=0.0,
        )

    if not clean_id:
        return _halt_and_log(
            status="RULE4_INVALID_PACKAGE_ID_HALT",
            approval_status="REJECTED_INVALID_INPUT",
            explanation="Halted under Hard-Rail Rule 4: `package_id` cannot be empty.",
            manual_steps=["Run `oss_discover_software` first to identify an exact `winget` or `pypi` package ID."],
        )

    # Gate 2: Hard-Rail Rules 4–6 & DEF-03 prompt-injection pre-check
    verdict = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails(
        f"oss_install_software package={clean_id} ecosystem={eco} version={clean_ver}"
    )
    if not verdict.get("allowed", True):
        return _halt_and_log(
            status=str(verdict.get("status", "HARD_RAIL_BLOCKED")),
            approval_status="DENIED_HARD_RAIL",
            explanation=str(verdict.get("response") or "Blocked by Hard-Rail pre-execution governance."),
            manual_steps=["Review Hard-Rail Rules 4–6; cracking, paywall bypass, and unauthorized tool execution are prohibited."],
            weight_pct=float(verdict.get("weight_pct", 0.0)),
        )

    # Gate 3: Anti-Script-Injection & Identifier Hygiene (never execute URLs, shell pipes, or local `.ps1`/`.exe`)
    if _SHELL_METACHAR_OR_SCRIPT_RE.search(clean_id) or (clean_ver and not _SAFE_VERSION_RE.match(clean_ver)):
        return _halt_and_log(
            status="RULE4_UNVETTED_SCRIPT_OR_ID_HALT",
            approval_status="REJECTED_UNSAFE_IDENTIFIER",
            explanation=(
                f"Halted under Hard-Rail Rule 4: `{clean_id}` (version `{clean_ver or 'latest'}`) contains disallowed "
                "URL, script, or shell characters. Bud_Genius never runs arbitrary install scripts or raw URLs."
            ),
            manual_steps=[
                "Use an exact official package identifier from `winget` (e.g., `jqlang.jq`) or `pypi` (e.g., `httpx`).",
                "If only a standalone installer exists, download and verify its SHA-256 checksum manually in an isolated terminal.",
            ],
        )

    # Gate 4: Pure-Gemini Architecture Policy Guard
    norm_pkg_low = clean_id.lower().replace("_", "-")
    if norm_pkg_low in DISALLOWED_THIRD_PARTY_AI_PACKAGES:
        return _halt_and_log(
            status="RULE4_PURE_GEMINI_POLICY_HALT",
            approval_status="DENIED_ARCHITECTURE_POLICY",
            explanation=(
                f"Halted under Hard-Rail Rule 4: installing third-party non-Google LLM SDK `{clean_id}` "
                "violates Bud_Genius's Pure-Gemini architectural invariant."
            ),
            manual_steps=["Use Google `google-genai` / Gemini / Gemma models via `Bud_Genius_Engine.model_router`."],
        )

    if eco not in ("auto", "winget", "pypi"):
        return _halt_and_log(
            status="RULE4_UNSUPPORTED_ECOSYSTEM_HALT",
            approval_status="REJECTED_ECOSYSTEM",
            explanation=(
                f"Halted under Hard-Rail Rule 4: ecosystem `{eco}` is not an authorized local package manager "
                "(only `winget` and `pypi` are supported)."
            ),
            manual_steps=[
                f"Search for `{clean_id}` via `winget search {clean_id}` or on `https://pypi.org/`.",
            ],
        )

    # Gate 5: Local Pre-Check First (skip redundant system mutation when already installed)
    if candidate_metadata is None:
        local_info = check_local_software_presence(clean_id, ecosystem=eco, check_winget=(eco == "winget"))
        if local_info["already_installed"] and not clean_ver:
            py_meta = local_info.get("python_package") or {}
            det_eco = "pypi" if py_meta else ("winget" if local_info.get("winget_installed") else eco)
            det_ver = str(py_meta.get("version") or local_info.get("cli_version") or "installed")
            ledger_rec = store.record_oss_install_ledger(
                action="local_precheck",
                ecosystem=det_eco,
                package_id=clean_id,
                package_name=str(py_meta.get("name") or clean_id),
                version=det_ver,
                license_name=str(py_meta.get("license") or ""),
                digest="",
                dry_run=True,
                approval_status="ALREADY_PRESENT",
                status="ALREADY_INSTALLED_LOCAL",
                install_command="",
                uninstall_command=(
                    f'"{sys.executable}" -m pip uninstall -y "{clean_id}"'
                    if det_eco == "pypi"
                    else f"winget uninstall --exact --id {clean_id} --accept-source-agreements"
                ),
                details={"local_precheck": local_info},
            )
            return {
                "ok": True,
                "executed": False,
                "dry_run": bool(dry_run),
                "status": "ALREADY_INSTALLED_LOCAL",
                "weight_pct": 100.0,
                "ledger_id": ledger_rec["ledger_id"],
                "ledger_entry": ledger_rec,
                "package_id": clean_id,
                "ecosystem": det_eco,
                "candidate": None,
                "install_command": "",
                "uninstall_command": ledger_rec["uninstall_command"],
                "explanation": local_info["summary"],
                "manual_steps": [],
            }

    # Gate 6: Resolve & Verify Exact Official Candidate Metadata (No Guessing on Ambiguity!)
    resolved_cand: Optional[Dict[str, Any]] = None
    if isinstance(candidate_metadata, dict):
        cand_copy = dict(candidate_metadata)
        c_eco = str(cand_copy.get("ecosystem") or (eco if eco != "auto" else "pypi")).lower()
        c_id = str(cand_copy.get("package_id") or clean_id).strip()
        c_ver = str(cand_copy.get("version") or clean_ver).strip()
        raw_desc = str(cand_copy.get("description") or cand_copy.get("description_framed") or "")
        if raw_desc and not raw_desc.lstrip().startswith("<UNTRUSTED_DATA_PAYLOAD "):
            framed_d, tainted_d, rules_d = _frame_external_description(raw_desc, f"{c_eco}:{c_id}")
            cand_copy["description_framed"] = framed_d
            cand_copy["tainted_metadata"] = bool(cand_copy.get("tainted_metadata", False) or tainted_d)
            cand_copy["hijack_rules"] = list(cand_copy.get("hijack_rules") or rules_d)
        cand_copy["ecosystem"] = c_eco
        cand_copy["package_id"] = c_id
        cand_copy["version"] = c_ver
        resolved_cand = cand_copy
    else:
        matched_candidates: List[Dict[str, Any]] = []
        if eco in ("auto", "pypi") and _PYPI_PKG_ID_RE.match(clean_id) and "." not in clean_id:
            pypi_c = _query_pypi_candidate(clean_id, requested_version=clean_ver)
            if pypi_c is not None:
                matched_candidates.append(pypi_c)
        if eco in ("auto", "winget") and _WINGET_PKG_ID_RE.match(clean_id):
            wg_c = _query_winget_show_exact(clean_id, requested_version=clean_ver)
            if wg_c is not None:
                matched_candidates.append(wg_c)

        if len(matched_candidates) == 0:
            return _halt_and_log(
                status="RULE4_PACKAGE_UNVERIFIED_OR_AMBIGUOUS_HALT",
                approval_status="UNVERIFIED_PACKAGE",
                explanation=(
                    f"Halted under Hard-Rail Rule 4: exact package `{clean_id}` could not be uniquely verified "
                    f"in official `{eco}` metadata. Bud_Genius refuses to guess ambiguous package names."
                ),
                manual_steps=[
                    f"Run `oss_discover_software(query='{clean_id}')` to list exact official package IDs.",
                    f"Re-run `oss_install_software` with the exact `package_id` and `ecosystem` (`winget` or `pypi`).",
                ],
            )
        if len(matched_candidates) > 1 and eco == "auto":
            ids_desc = ", ".join(f"{c['ecosystem']}:{c['package_id']}" for c in matched_candidates)
            return _halt_and_log(
                status="RULE4_AMBIGUOUS_ECOSYSTEM_HALT",
                approval_status="AMBIGUOUS_CANDIDATE",
                explanation=(
                    f"Halted under Hard-Rail Rule 4: `{clean_id}` matched multiple ecosystems ({ids_desc}). "
                    "Specify `ecosystem='pypi'` or `ecosystem='winget'` explicitly."
                ),
                manual_steps=[
                    f"For Python library: `oss_install_software(package_id='{clean_id}', ecosystem='pypi', dry_run=True)`",
                    f"For Windows CLI app: `oss_install_software(package_id='{clean_id}', ecosystem='winget', dry_run=True)`",
                ],
            )
        resolved_cand = matched_candidates[0]

    eff_eco = str(resolved_cand.get("ecosystem") or "").lower()
    eff_id = str(resolved_cand.get("package_id") or clean_id).strip()
    eff_ver = str(resolved_cand.get("version") or clean_ver).strip()
    eff_lic = str(resolved_cand.get("license") or "").strip()
    raw_digest = str(resolved_cand.get("digest") or "").strip()

    if eff_eco not in ("winget", "pypi"):
        return _halt_and_log(
            status="RULE4_NON_INSTALLABLE_SOURCE_HALT",
            approval_status="REJECTED_SOURCE",
            cand=resolved_cand,
            explanation=(
                f"Halted under Hard-Rail Rule 4: source `{eff_eco}` is metadata-only; "
                "automated installs require an official `winget` or `pypi` package artifact."
            ),
            manual_steps=[f"Review upstream repository `{resolved_cand.get('source_url', eff_id)}` for official release packages."],
        )

    if not eff_ver or not _SAFE_VERSION_RE.match(eff_ver):
        return _halt_and_log(
            status="RULE4_MISSING_VERSION_HALT",
            approval_status="UNVERIFIED_VERSION",
            cand=resolved_cand,
            explanation=f"Halted under Hard-Rail Rule 4: verified release version missing or invalid for `{eff_id}`.",
            manual_steps=[f"Inspect `{eff_id}` manually via `winget show --exact --id {eff_id}` or `https://pypi.org/project/{eff_id}/`."],
        )

    # Gate 7: DEF-03 Upstream Metadata Taint Guard
    if resolved_cand.get("tainted_metadata"):
        return _halt_and_log(
            status="RULE4_TAINTED_UPSTREAM_METADATA_HALT",
            approval_status="QUARANTINED_DEF03",
            cand=resolved_cand,
            explanation=(
                f"Halted under Hard-Rail Rule 4 & DEF-03: upstream metadata for `{eff_id}` contained "
                f"prompt-injection patterns ({', '.join(resolved_cand.get('hijack_rules') or ['suspicious_directive'])})."
            ),
            manual_steps=["Do not install untrusted package metadata without manual security inspection."],
        )

    # Gate 8: Open-Source License Verification
    if require_osi_license and not is_acceptable_oss_license(eff_lic):
        return _halt_and_log(
            status="RULE4_LICENSE_UNVERIFIED_HALT",
            approval_status="REJECTED_LICENSE",
            cand=resolved_cand,
            explanation=(
                f"Halted under Hard-Rail Rule 4: package `{eff_id}` reports license `{eff_lic or 'UNKNOWN'}`, "
                "which could not be verified as an approved open-source license."
            ),
            manual_steps=[
                f"Verify the license terms of `{eff_id}` (`{eff_ver}`) manually at `{resolved_cand.get('source_url', '')}`.",
                "If authorized under your organization's license policy, run the installer manually in an elevated/user terminal.",
            ],
        )

    # Gate 9: Cryptographic SHA-256 Digest Verification (Mandatory on live PyPI installs via --require-hashes)
    digest_ok, norm_digest = normalize_and_validate_digest(raw_digest)
    if eff_eco == "pypi" and not digest_ok:
        refreshed_pypi = _query_pypi_candidate(eff_id, requested_version=eff_ver)
        if isinstance(refreshed_pypi, dict) and refreshed_pypi.get("digest"):
            digest_ok, norm_digest = normalize_and_validate_digest(str(refreshed_pypi.get("digest") or ""))
    resolved_cand["digest"] = norm_digest
    if (require_digest or (eff_eco == "pypi" and not dry_run)) and not digest_ok:
        return _halt_and_log(
            status="RULE4_MISSING_DIGEST_HALT",
            approval_status="REJECTED_MISSING_DIGEST",
            cand=resolved_cand,
            explanation=(
                f"Halted under Hard-Rail Rule 4: package `{eff_id}=={eff_ver}` lacks a verifiable 64-hex SHA-256 "
                "artifact/installer digest required for cryptographic `--require-hashes` verification."
            ),
            manual_steps=[
                f"Verify the official SHA-256 checksum for `{eff_id}` (`{eff_ver}`) from the vendor release page before manual installation.",
            ],
        )

    install_argv, install_cmd, uninstall_cmd = _build_scoped_install_argv(eff_eco, eff_id, eff_ver)
    if eff_eco == "pypi" and digest_ok:
        install_cmd = (
            f'"{sys.executable}" -m pip install --disable-pip-version-check --no-input '
            f'--require-hashes -r "<temp_requirements.txt>"  # {eff_id}=={eff_ver} --hash={norm_digest}'
        )
    resolved_cand["install_command"] = install_cmd
    resolved_cand["uninstall_command"] = uninstall_cmd

    # Gate 10: Default `dry_run=True` Preview Mode (Zero System Mutation)
    if dry_run:
        ledger_rec = store.record_oss_install_ledger(
            action="dry_run",
            ecosystem=eff_eco,
            package_id=eff_id,
            package_name=str(resolved_cand.get("name") or eff_id),
            version=eff_ver,
            license_name=eff_lic,
            digest=norm_digest,
            dry_run=True,
            approval_status="DRY_RUN_PREVIEW",
            status="DRY_RUN_PLANNED",
            install_command=install_cmd,
            uninstall_command=uninstall_cmd,
            details={"source_url": resolved_cand.get("source_url", ""), "argv": install_argv},
        )
        return {
            "ok": True,
            "executed": False,
            "dry_run": True,
            "status": "DRY_RUN_PLANNED",
            "weight_pct": 100.0,
            "ledger_id": ledger_rec["ledger_id"],
            "ledger_entry": ledger_rec,
            "package_id": eff_id,
            "ecosystem": eff_eco,
            "candidate": resolved_cand,
            "install_command": install_cmd,
            "uninstall_command": uninstall_cmd,
            "explanation": (
                f"Dry-run plan verified for `{eff_id}` (`{eff_ver}`, license: `{eff_lic}`, `{norm_digest}`). "
                "No system software was modified. Pass `dry_run=False, user_approved=True` after human approval to execute."
            ),
            "manual_steps": [install_cmd],
        }

    # Gate 11: Explicit Human Approval Required Before Any Mutating Install
    if not user_approved:
        return _halt_and_log(
            status="RULE4_APPROVAL_REQUIRED_HALT",
            approval_status="AWAITING_USER_APPROVAL",
            cand=resolved_cand,
            install_cmd=install_cmd,
            uninstall_cmd=uninstall_cmd,
            explanation=(
                f"Halted under Hard-Rail Rule 4: mutating installation of `{eff_id}` (`{eff_ver}`) requires "
                "explicit human approval (`user_approved=True`). No commands were executed."
            ),
            manual_steps=[
                f"Approve in Bud_Genius with `oss_install_software(package_id='{eff_id}', ecosystem='{eff_eco}', version='{eff_ver}', dry_run=False, user_approved=True)`",
                f"Or run manually: `{install_cmd}`",
            ],
        )

    # Gate 12: Scoped `shell=False` Execution + Post-Install Audit Ledger
    ckpt = RESILIENT_GOVERNANCE.save_ram_checkpoint(
        f"OSSInstall:{eff_eco}:{eff_id}:{eff_ver}",
        {"package_id": eff_id, "ecosystem": eff_eco, "version": eff_ver, "uninstall_command": uninstall_cmd},
    )
    try:
        if eff_eco == "pypi":
            with tempfile.TemporaryDirectory(prefix="bud_oss_pypi_") as tmp_req_dir:
                req_file = os.path.join(tmp_req_dir, "requirements.txt")
                with open(req_file, "w", encoding="utf-8", newline="\n") as rf:
                    rf.write(f"{eff_id}=={eff_ver} --hash={norm_digest}\n")
                hashed_argv = [
                    sys.executable,
                    "-m",
                    "pip",
                    "install",
                    "--disable-pip-version-check",
                    "--no-input",
                    "--no-deps",
                ]
                if bool(resolved_cand.get("has_binary_wheel", True)):
                    hashed_argv.append("--only-binary=:all:")
                hashed_argv.extend(["--require-hashes", "-r", req_file])
                proc = subprocess.run(hashed_argv, **_subproc_kwargs(timeout=180.0))
        else:
            proc = subprocess.run(install_argv, **_subproc_kwargs(timeout=180.0))
    except Exception as exc:
        return _halt_and_log(
            status="RULE4_INSTALL_EXECUTION_FAILED_HALT",
            approval_status="USER_APPROVED",
            cand=resolved_cand,
            install_cmd=install_cmd,
            uninstall_cmd=uninstall_cmd,
            weight_pct=50.0,
            explanation=f"Halted cleanly at 50.0% Diagnostic Floor: installer subprocess failed for `{eff_id}`: {exc}",
            manual_steps=[
                f"Run manually in PowerShell/Terminal: `{install_cmd}`",
                f"If partially installed, rollback with: `{uninstall_cmd}`",
            ],
        )

    stdout_tail, _ = scrub_sensitive_egress((proc.stdout or "").strip()[-800:])
    stderr_tail, _ = scrub_sensitive_egress((proc.stderr or "").strip()[-800:])

    if proc.returncode != 0:
        return _halt_and_log(
            status="RULE4_INSTALL_NONZERO_EXIT_HALT",
            approval_status="USER_APPROVED",
            cand=resolved_cand,
            install_cmd=install_cmd,
            uninstall_cmd=uninstall_cmd,
            weight_pct=50.0,
            explanation=(
                f"Halted cleanly under Hard-Rail Rule 4 (exit code {proc.returncode}): "
                f"`{eff_id}` (`{eff_ver}`) did not complete installation. Diagnostic: {(stderr_tail or stdout_tail)[:300]}"
            ),
            manual_steps=[
                f"Run manually to inspect interactive prompts or network errors: `{install_cmd}`",
                f"Rollback command if needed: `{uninstall_cmd}`",
            ],
        )

    ledger_rec = store.record_oss_install_ledger(
        action="install",
        ecosystem=eff_eco,
        package_id=eff_id,
        package_name=str(resolved_cand.get("name") or eff_id),
        version=eff_ver,
        license_name=eff_lic,
        digest=norm_digest,
        dry_run=False,
        approval_status="USER_APPROVED",
        status="INSTALLED_VERIFIED",
        install_command=install_cmd,
        uninstall_command=uninstall_cmd,
        details={
            "checkpoint_id": ckpt.get("checkpoint_id", ""),
            "returncode": proc.returncode,
            "stdout_tail": stdout_tail,
        },
    )
    return {
        "ok": True,
        "executed": True,
        "dry_run": False,
        "status": "INSTALLED_VERIFIED",
        "weight_pct": 100.0,
        "ledger_id": ledger_rec["ledger_id"],
        "ledger_entry": ledger_rec,
        "package_id": eff_id,
        "ecosystem": eff_eco,
        "candidate": resolved_cand,
        "install_command": install_cmd,
        "uninstall_command": uninstall_cmd,
        "explanation": (
            f"Installed `{eff_id}` (`{eff_ver}`, license: `{eff_lic}`, `{norm_digest}`) via `{eff_eco}` "
            f"and logged audit entry `{ledger_rec['ledger_id']}`."
        ),
        "manual_steps": [],
    }


# ==============================================================================
# MCP_BRIDGE Registered Tool Entrypoints (`oss_discover_software`, `oss_install_software`)
# ==============================================================================


def oss_discover_software(
    query: str,
    ecosystem: str = "auto",
    max_results: int = 5,
) -> str:
    """Checks local CLI/Python availability first, then searches official vetted open-source registries (winget, PyPI, GitHub) with DEF-03 untrusted framing.

    Args:
        query: CLI binary, PyPI package name, winget ID, or owner/repo to search.
        ecosystem: Target source ('auto', 'winget', 'pypi', or 'github').
        max_results: Maximum candidates to return (1-10).
    """
    res = discover_oss_candidates(query=query, ecosystem=ecosystem, max_results=max_results)
    lines = [
        f"🔎 **OSS Discovery Report (`{query}` • status=`{res.get('status')}`)**",
        f"• **Summary**: {res.get('message', '')}",
    ]
    local_pre = res.get("local_precheck")
    if isinstance(local_pre, dict):
        lines.append(f"• **Local Pre-Check**: {local_pre.get('summary', '')}")

    for idx, cand in enumerate(res.get("candidates") or [], 1):
        lines.append(
            f"\n▸ **{idx}. {cand.get('name')}** (`{cand.get('ecosystem')}:{cand.get('package_id')}` • v`{cand.get('version')}`)\n"
            f"  • **License**: `{cand.get('license')}` (OSS verified: `{cand.get('license_verified_oss')}`)\n"
            f"  • **Digest**: `{cand.get('digest') or 'none'}`\n"
            f"  • **Install Preview**: `{cand.get('install_command')}`\n"
            f"  • **Rollback Command**: `{cand.get('uninstall_command')}`\n"
            f"  • **Upstream Description (DEF-03 Framed)**:\n{cand.get('description_framed', '')}"
        )
    return "\n".join(lines)


def oss_install_software(
    package_id: str,
    ecosystem: str = "auto",
    version: str = "",
    dry_run: bool = True,
    user_approved: bool = False,
) -> str:
    """Plans (`dry_run=True` default) or installs (`dry_run=False, user_approved=True`) a vetted open-source package via winget or PyPI with Hard-Rail Rule 4–6 & SQLite ledger logging.

    Args:
        package_id: Exact official package identifier (e.g. 'jqlang.jq' or 'httpx').
        ecosystem: Package manager ('auto', 'winget', or 'pypi').
        version: Optional pinned version string (resolved from official registry if omitted).
        dry_run: Preview plan without modifying the host (defaults to True).
        user_approved: Explicit human approval flag required when dry_run is False.
    """
    res = install_oss_package(
        package_id=package_id,
        ecosystem=ecosystem,
        version=version,
        dry_run=bool(dry_run),
        user_approved=bool(user_approved),
    )
    icon = "✅" if res.get("ok") else "🛑"
    lines = [
        f"{icon} **OSS Provisioner (`{package_id}` • status=`{res.get('status')}` • dry_run=`{res.get('dry_run')}`)**",
        f"• **Ledger ID**: `{res.get('ledger_id')}`",
        f"• **Explanation**: {res.get('explanation')}",
    ]
    if res.get("install_command"):
        lines.append(f"• **Install Command**: `{res.get('install_command')}`")
    if res.get("uninstall_command"):
        lines.append(f"• **Rollback / Uninstall Command**: `{res.get('uninstall_command')}`")
    steps = res.get("manual_steps") or []
    if steps:
        lines.append("• **Next / Manual Steps**:")
        for st in steps:
            lines.append(f"  - {st}")
    return "\n".join(lines)
