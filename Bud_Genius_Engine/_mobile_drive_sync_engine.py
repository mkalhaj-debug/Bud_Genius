"""
Bud_Genius 2.0 — Standalone Google Drive + Gemini API Mobile Continuity & Startup Catch-Up Engine
Companion module for `Bud_Genius_Engine/unified_ecosystem_sync.py` (Consecutive Split 3).

Strict Invariants:
- ZERO live SQLite `.db` / `.db-wal` / `.db-shm` files ever touch Google Drive (`assert_not_live_sqlite_in_gdrive`).
- Mobile clients stage `DEF-03`-screened, `SEC-05`-scrubbed atomic JSON sync envelopes into `mobile_sync_queue/`.
- On PC/UI/Daemon startup, `reconcile_pending_mobile_drive_updates` merges queued envelopes idempotently by `op_id`
  into local SQLite WAL, preserving newer local PC edits without data loss when timestamps/versions conflict.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    from .atomic_io import atomic_read_json, atomic_write_json
    from .gemini_cost_router import (
        build_prefix_locked_system_instruction,
        create_governed_genai_client,
        execute_with_deterministic_retry,
        resolve_deterministic_gemini_api_key,
    )
    from .runtime_security_shields import get_budgenius_logger, scrub_sensitive_egress
    from .sqlite_state_store import SQLITE_STATE_STORE
    from .storage_partition_guard import (
        HARD_PARTITION_CEILING_BYTES,
        STORAGE_PARTITION_GUARD,
        assert_not_live_sqlite_in_gdrive,
        compute_partition_usage,
        resolve_gdrive_partition_dir,
    )
    from .untrusted_ingress_guard import inspect_and_frame_untrusted_input
except ImportError:
    from atomic_io import atomic_read_json, atomic_write_json
    from gemini_cost_router import (
        build_prefix_locked_system_instruction,
        create_governed_genai_client,
        execute_with_deterministic_retry,
        resolve_deterministic_gemini_api_key,
    )
    from runtime_security_shields import get_budgenius_logger, scrub_sensitive_egress
    from sqlite_state_store import SQLITE_STATE_STORE
    from storage_partition_guard import (
        HARD_PARTITION_CEILING_BYTES,
        STORAGE_PARTITION_GUARD,
        assert_not_live_sqlite_in_gdrive,
        compute_partition_usage,
        resolve_gdrive_partition_dir,
    )
    from untrusted_ingress_guard import inspect_and_frame_untrusted_input

_MOBILE_SYNC_LOGGER = get_budgenius_logger("mobile_drive_sync")
_GIB_DIVISOR = float(1024 ** 3)


def resolve_mobile_drive_sync_dirs(
    partition_dir: Optional[str] = None,
    create_if_missing: bool = True,
) -> Optional[Dict[str, str]]:
    """Resolves strictly JSON-only Google Drive mobile sync directories (`mobile_sync_queue/` and `mobile_state/`).
    NEVER creates or permits live `.db` / `.db-wal` / `.db-shm` SQLite files inside Google Drive."""
    part = (os.path.abspath(partition_dir) if partition_dir else None) or resolve_gdrive_partition_dir(
        create_if_missing=create_if_missing
    )
    if not part:
        return None
    if not create_if_missing and not os.path.isdir(part):
        return None

    queue_dir = os.path.join(part, "mobile_sync_queue")
    processed_dir = os.path.join(queue_dir, "processed")
    state_dir = os.path.join(part, "mobile_state")
    status_card_path = os.path.join(state_dir, "project_status_card.json")

    assert_not_live_sqlite_in_gdrive(queue_dir)
    assert_not_live_sqlite_in_gdrive(state_dir)
    assert_not_live_sqlite_in_gdrive(status_card_path)

    if create_if_missing:
        os.makedirs(processed_dir, exist_ok=True)
        os.makedirs(state_dir, exist_ok=True)

    return {
        "partition_dir": part,
        "queue_dir": queue_dir,
        "processed_dir": processed_dir,
        "state_dir": state_dir,
        "status_card_path": status_card_path,
    }


def read_standalone_mobile_drive_state(partition_dir: Optional[str] = None) -> Dict[str, Any]:
    """Reads project/shard continuity state directly from Google Drive when the local PC is powered off (`E-14`)."""
    dirs = resolve_mobile_drive_sync_dirs(partition_dir=partition_dir, create_if_missing=False)
    if not dirs or not os.path.isdir(dirs["partition_dir"]):
        return {
            "available": False,
            "status": "GDRIVE_UNMOUNTED",
            "mode": "standalone_drive_offline",
            "pending_ops_count": 0,
            "projects": {},
            "latest_project_slug": "",
            "ceiling_gib": round(HARD_PARTITION_CEILING_BYTES / _GIB_DIVISOR, 2),
        }

    card = atomic_read_json(dirs["status_card_path"], default={})
    if not isinstance(card, dict):
        card = {}

    pending_files: List[str] = []
    if os.path.isdir(dirs["queue_dir"]):
        try:
            pending_files = sorted(
                fn
                for fn in os.listdir(dirs["queue_dir"])
                if fn.lower().endswith(".json")
                and not fn.startswith(".")
                and os.path.isfile(os.path.join(dirs["queue_dir"], fn))
            )
        except OSError as q_err:
            _MOBILE_SYNC_LOGGER.debug("Mobile queue directory listing warning: %s", q_err)

    snap_dir = os.path.join(dirs["partition_dir"], "snapshots")
    latest_snapshot = ""
    latest_snapshot_mb = 0.0
    if os.path.isdir(snap_dir):
        try:
            snaps = sorted(
                (fn for fn in os.listdir(snap_dir) if fn.lower().endswith(".db") and not fn.startswith(".")),
                reverse=True,
            )
            if snaps:
                latest_snapshot = snaps[0]
                latest_snapshot_mb = round(os.path.getsize(os.path.join(snap_dir, snaps[0])) / (1024.0 * 1024.0), 3)
        except OSError as s_err:
            _MOBILE_SYNC_LOGGER.debug("Snapshot metadata scan warning: %s", s_err)

    total_usage_bytes, _ = compute_partition_usage(dirs["partition_dir"])
    projects_map = card.get("projects") if isinstance(card.get("projects"), dict) else {}
    return {
        "available": True,
        "status": "OK",
        "mode": "standalone_google_drive_gemini",
        "partition_dir": dirs["partition_dir"],
        "pending_ops_count": len(pending_files),
        "pending_op_files": pending_files[:25],
        "latest_project_slug": str(card.get("latest_project_slug") or ""),
        "latest_status_summary": str(card.get("latest_status_summary") or ""),
        "updated_at": str(card.get("updated_at") or ""),
        "updated_epoch": float(card.get("updated_epoch") or 0.0),
        "projects": projects_map,
        "latest_pc_snapshot": latest_snapshot,
        "latest_pc_snapshot_mb": latest_snapshot_mb,
        "partition_usage_gib": round(int(total_usage_bytes or 0) / _GIB_DIVISOR, 4),
        "ceiling_gib": round(HARD_PARTITION_CEILING_BYTES / _GIB_DIVISOR, 2),
    }


def _synthesize_standalone_mobile_gemini_note(
    framed_payload: str,
    project_slug: str,
    prior_card: Dict[str, Any],
    api_key: Optional[str] = None,
) -> Tuple[str, str]:
    """Optional Pure-Gemini synthesis for standalone mobile Drive clients (`E-14`) without requiring PC runtime."""
    eff_key = (api_key or "").strip() or resolve_deterministic_gemini_api_key()
    if not eff_key:
        return "", "offline_no_api_key"
    client = create_governed_genai_client(api_key=eff_key)
    if client is None:
        return "", "genai_sdk_unavailable"

    try:
        from google.genai import types as _gtypes

        sys_inst = build_prefix_locked_system_instruction(
            dynamic_turn_context=(
                f"Standalone Mobile Drive Continuity Mode for project `{project_slug}`. "
                "Summarize the next actionable milestone in <= 3 concise bullet points using metric units."
            )
        )
        prior_proj = ((prior_card.get("projects") or {}).get(project_slug) or {}) if isinstance(prior_card, dict) else {}
        prior_note = scrub_sensitive_egress(str(prior_proj.get("status_summary") or ""))[0][:600]
        user_prompt = f"Prior Project Status: {prior_note}\nNew Framed Mobile Update:\n{framed_payload}"

        def _invoke() -> Any:
            return client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=user_prompt,
                config=_gtypes.GenerateContentConfig(
                    system_instruction=sys_inst,
                    temperature=0.2,
                    max_output_tokens=280,
                ),
            )

        resp = execute_with_deterministic_retry(_invoke, model_id="gemini-3.5-flash-lite", max_attempts=2)
        txt = scrub_sensitive_egress(str(getattr(resp, "text", "") or "").strip())[0]
        return txt[:1200], "synthesized_gemini_3_5_flash_lite"
    except Exception as gem_exc:
        _MOBILE_SYNC_LOGGER.debug("Standalone mobile Gemini synthesis fallback: %s", gem_exc)
        return "", f"gemini_fallback:{type(gem_exc).__name__}"


def stage_standalone_mobile_drive_update(
    project_slug: str,
    status_summary: str,
    *,
    directive: str = "",
    shard_id: str = "SHARD-02",
    record_key: str = "",
    device_id: str = "android_pocket_node",
    op_id: Optional[str] = None,
    version: Optional[int] = None,
    updated_epoch: Optional[float] = None,
    partition_dir: Optional[str] = None,
    run_gemini: bool = False,
    api_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Stages an atomic, `DEF-03`-screened, `SEC-05`-scrubbed JSON sync envelope on Google Drive (`E-14`).
    Operates 100% independently when the local PC is offline; zero SQLite WAL/SHM files touch Google Drive."""
    clean_slug = (
        re.sub(r"[^a-zA-Z0-9_.-]+", "_", str(project_slug or "default_project").strip()).strip("_")[:80]
        or "default_project"
    )
    raw_summary = str(status_summary or "").strip()
    raw_directive = str(directive or "").strip()
    if not raw_summary and not raw_directive:
        return {"staged": False, "status": "EMPTY_UPDATE", "reason": "Either status_summary or directive must be non-empty."}

    combined_check = f"{raw_summary}\n{raw_directive}".strip()
    verdict = inspect_and_frame_untrusted_input(
        combined_check,
        source=f"standalone_mobile_drive:{device_id}",
        block_on_hijack=True,
    )
    if not verdict.get("allowed", True) or verdict.get("injection_detected"):
        return {
            "staged": False,
            "blocked": True,
            "status": "DEF03_MOBILE_HIJACK_BLOCKED",
            "matched_rules": list(verdict.get("matched_rules") or []),
            "reason": str(verdict.get("response") or "Blocked by DEF-03 untrusted ingress guardrail."),
        }

    dirs = resolve_mobile_drive_sync_dirs(partition_dir=partition_dir, create_if_missing=True)
    if not dirs:
        return {
            "staged": False,
            "status": "GDRIVE_UNMOUNTED",
            "reason": "Google Drive 500.00 GiB partition path is not mounted or configured.",
        }

    eff_ep = float(updated_epoch if updated_epoch is not None else time.time())
    eff_ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(eff_ep))
    eff_op_id = re.sub(r"[^a-zA-Z0-9_.-]+", "_", str(op_id or "").strip()) or (
        f"mob_op_{int(eff_ep * 1000)}_{secrets.token_hex(4)}"
    )

    prior_card = atomic_read_json(dirs["status_card_path"], default={})
    if not isinstance(prior_card, dict):
        prior_card = {}
    projects_map = dict(prior_card.get("projects") if isinstance(prior_card.get("projects"), dict) else {})
    prior_proj = projects_map.get(clean_slug) if isinstance(projects_map.get(clean_slug), dict) else {}
    prior_ver = int(prior_proj.get("version") or 0)
    eff_ver = int(version) if version is not None else (prior_ver + 1)

    safe_summary, _ = scrub_sensitive_egress(raw_summary)
    safe_directive, _ = scrub_sensitive_egress(raw_directive)
    framed_text = str(verdict.get("framed_payload") or "")

    gemini_note = ""
    gemini_status = "skipped"
    if run_gemini:
        gemini_note, gemini_status = _synthesize_standalone_mobile_gemini_note(
            framed_payload=framed_text,
            project_slug=clean_slug,
            prior_card=prior_card,
            api_key=api_key,
        )

    eff_shard = str(shard_id or "SHARD-02").strip() or "SHARD-02"
    eff_rec_key = str(record_key or f"project_status::{clean_slug}").strip()
    envelope: Dict[str, Any] = {
        "schema_version": "bud_genius_mobile_drive_sync_v1",
        "op_id": eff_op_id,
        "project_slug": clean_slug,
        "version": eff_ver,
        "updated_epoch": eff_ep,
        "updated_at": eff_ts,
        "device_id": str(device_id or "android_pocket_node")[:64],
        "shard_id": eff_shard,
        "record_key": eff_rec_key,
        "status_summary": safe_summary[:4000],
        "directive": safe_directive[:4000],
        "def03_frame_id": str(verdict.get("frame_id") or ""),
        "gemini_synthesis": gemini_note,
        "gemini_status": gemini_status,
    }

    op_path = os.path.join(dirs["queue_dir"], f"{eff_op_id}.json")
    assert_not_live_sqlite_in_gdrive(op_path)
    projected_bytes = len(json.dumps(envelope, ensure_ascii=False).encode("utf-8")) + 2048
    pre = STORAGE_PARTITION_GUARD.preflight_check_and_enforce(
        projected_write_bytes=projected_bytes,
        operation=f"mobile_drive_stage:{clean_slug}",
        partition_dir=dirs["partition_dir"],
        target_file_path=op_path,
        raise_on_block=False,
    )
    if not pre.get("allowed", False):
        return {
            "staged": False,
            "status": str(pre.get("status") or "QUOTA_BLOCKED"),
            "reason": str(pre.get("alert_message") or "Blocked by 500.00 GiB partition guard."),
            "preflight": pre,
        }

    atomic_write_json(op_path, envelope)

    card_ep = float(prior_proj.get("updated_epoch") or 0.0)
    if eff_ep >= card_ep:
        projects_map[clean_slug] = {
            "project_slug": clean_slug,
            "status_summary": safe_summary[:4000],
            "last_directive": safe_directive[:1000],
            "gemini_synthesis": gemini_note,
            "version": eff_ver,
            "updated_epoch": eff_ep,
            "updated_at": eff_ts,
            "last_op_id": eff_op_id,
            "source_device": envelope["device_id"],
        }
    updated_card = {
        "schema_version": "bud_genius_mobile_status_card_v1",
        "latest_project_slug": clean_slug,
        "latest_status_summary": projects_map.get(clean_slug, {}).get("status_summary", safe_summary[:4000]),
        "updated_at": eff_ts,
        "updated_epoch": max(eff_ep, float(prior_card.get("updated_epoch") or 0.0)),
        "projects": projects_map,
    }
    atomic_write_json(dirs["status_card_path"], updated_card)

    return {
        "staged": True,
        "blocked": False,
        "status": "STAGED_ON_GDRIVE",
        "op_id": eff_op_id,
        "op_path": op_path,
        "status_card_path": dirs["status_card_path"],
        "project_slug": clean_slug,
        "version": eff_ver,
        "updated_epoch": eff_ep,
        "gemini_status": gemini_status,
        "gemini_synthesis": gemini_note,
    }


def _archive_processed_queue_file(src_path: str, processed_dir: str, dest_name: str, max_keep: int = 200) -> None:
    """Atomically moves a reconciled queue JSON file into `mobile_sync_queue/processed/` and prunes oldest receipts."""
    os.makedirs(processed_dir, exist_ok=True)
    dst_path = os.path.join(processed_dir, dest_name)
    try:
        os.replace(src_path, dst_path)
    except OSError as mv_err:
        _MOBILE_SYNC_LOGGER.debug("Queue archive fallback copy+remove (%s): %s", src_path, mv_err)
        try:
            tmp_dst = f"{dst_path}.{os.getpid()}.tmp"
            shutil.copy2(src_path, tmp_dst)
            os.replace(tmp_dst, dst_path)
            os.remove(src_path)
        except OSError as rm_err:
            _MOBILE_SYNC_LOGGER.warning("Could not remove processed queue file %s: %s", src_path, rm_err)

    try:
        archived = sorted(
            (
                os.path.join(processed_dir, fn)
                for fn in os.listdir(processed_dir)
                if fn.lower().endswith(".json") and os.path.isfile(os.path.join(processed_dir, fn))
            ),
            key=lambda p: os.path.getmtime(p),
        )
        if len(archived) > max(20, int(max_keep)):
            for old_p in archived[: len(archived) - max(20, int(max_keep))]:
                try:
                    os.remove(old_p)
                except OSError as pr_err:
                    _MOBILE_SYNC_LOGGER.debug("Prune processed mobile receipt skipped (%s): %s", old_p, pr_err)
    except OSError as ls_err:
        _MOBILE_SYNC_LOGGER.debug("Processed queue retention check skipped: %s", ls_err)


def reconcile_pending_mobile_drive_updates(
    partition_dir: Optional[str] = None,
    store: Optional[Any] = None,
) -> Dict[str, Any]:
    """Idempotently reconciles pending Google Drive mobile updates into local WAL SQLite on PC startup (`E-15`),
    enforcing conflict-safe timestamp/version merging (never silently clobbering newer local edits) and DEF-03 checks."""
    target_store = store or SQLITE_STATE_STORE
    target_store.ensure_initialized(auto_migrate=False)
    dirs = resolve_mobile_drive_sync_dirs(partition_dir=partition_dir, create_if_missing=False)
    if not dirs or not os.path.isdir(dirs["partition_dir"]):
        return {
            "status": "GDRIVE_UNMOUNTED",
            "reconciled_count": 0,
            "skipped_duplicate_count": 0,
            "conflict_preserved_count": 0,
            "quarantined_count": 0,
            "local_wal_preserved": True,
            "projects_touched": [],
        }

    queue_dir = dirs["queue_dir"]
    processed_dir = dirs["processed_dir"]
    if not os.path.isdir(queue_dir):
        return {
            "status": "NO_QUEUE_DIR",
            "reconciled_count": 0,
            "skipped_duplicate_count": 0,
            "conflict_preserved_count": 0,
            "quarantined_count": 0,
            "local_wal_preserved": True,
            "projects_touched": [],
        }

    candidates: List[Tuple[float, int, str, str, Dict[str, Any]]] = []
    for fn in sorted(os.listdir(queue_dir)):
        if not fn.lower().endswith(".json") or fn.startswith("."):
            continue
        fp = os.path.join(queue_dir, fn)
        if not os.path.isfile(fp):
            continue
        env = atomic_read_json(fp, default=None)
        if not isinstance(env, dict):
            _MOBILE_SYNC_LOGGER.warning("Skipping malformed mobile sync JSON envelope: %s", fp)
            _archive_processed_queue_file(fp, processed_dir, f"malformed_{fn}")
            continue
        op_id = str(env.get("op_id") or os.path.splitext(fn)[0]).strip()
        ep = float(env.get("updated_epoch") or 0.0)
        ver = int(env.get("version") or 1)
        candidates.append((ep, ver, op_id, fp, env))

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))

    reconciled_count = 0
    skipped_duplicate_count = 0
    conflict_preserved_count = 0
    quarantined_count = 0
    projects_touched: List[str] = []
    latest_project_slug = ""
    latest_status_summary = ""

    for ep, ver, op_id, fp, env in candidates:
        if target_store.is_mobile_sync_op_processed(op_id):
            skipped_duplicate_count += 1
            _archive_processed_queue_file(fp, processed_dir, f"{op_id}.json")
            continue

        proj_slug = (
            re.sub(r"[^a-zA-Z0-9_.-]+", "_", str(env.get("project_slug") or "default_project").strip()).strip("_")[:80]
            or "default_project"
        )
        raw_sum = str(env.get("status_summary") or "")
        raw_dir = str(env.get("directive") or "")

        ingress_check = inspect_and_frame_untrusted_input(
            f"{raw_sum}\n{raw_dir}".strip(),
            source=f"gdrive_mobile_reconcile:{op_id}",
            block_on_hijack=True,
        )
        if not ingress_check.get("allowed", True) or ingress_check.get("injection_detected"):
            quarantined_count += 1
            target_store.record_mobile_sync_reconciliation(op_id, env, "quarantined_def03")
            _archive_processed_queue_file(fp, processed_dir, f"{op_id}.quarantined.json")
            _MOBILE_SYNC_LOGGER.warning("Quarantined DEF-03 hijack in mobile Drive envelope op_id=%s", op_id)
            continue

        safe_sum, _ = scrub_sensitive_egress(raw_sum)
        safe_dir, _ = scrub_sensitive_egress(raw_dir)
        safe_gem, _ = scrub_sensitive_egress(str(env.get("gemini_synthesis") or ""))

        local_proj = target_store.get_runtime_state("projects", proj_slug, default=None)
        local_ep = float(local_proj.get("updated_epoch") or 0.0) if isinstance(local_proj, dict) else 0.0
        local_ver = int(local_proj.get("version") or 0) if isinstance(local_proj, dict) else 0

        mobile_is_newer = (ep > local_ep) or (ep == local_ep and ver >= local_ver)
        if mobile_is_newer:
            prior_history = list(local_proj.get("history") or []) if isinstance(local_proj, dict) else []
            if isinstance(local_proj, dict) and local_proj.get("status_summary"):
                prior_history.append({
                    "version": local_ver,
                    "updated_epoch": local_ep,
                    "updated_at": str(local_proj.get("updated_at") or ""),
                    "status_summary": str(local_proj.get("status_summary") or "")[:600],
                    "source": str(local_proj.get("source") or "local_pc"),
                })
            merged_proj = {
                "project_slug": proj_slug,
                "status_summary": safe_sum,
                "last_directive": safe_dir,
                "gemini_synthesis": safe_gem,
                "version": max(ver, local_ver + 1) if ep > local_ep and ver <= local_ver else ver,
                "updated_epoch": ep,
                "updated_at": str(env.get("updated_at") or time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ep))),
                "last_op_id": op_id,
                "source": f"mobile_drive:{env.get('device_id', 'mobile')}",
                "history": prior_history[-15:],
                "conflict_preserved_mobile_updates": (
                    list(local_proj.get("conflict_preserved_mobile_updates") or [])[-15:]
                    if isinstance(local_proj, dict)
                    else []
                ),
            }
            target_store.set_runtime_state("projects", proj_slug, merged_proj)
            shard_id = str(env.get("shard_id") or "SHARD-02").strip() or "SHARD-02"
            rec_key = str(env.get("record_key") or f"project_status::{proj_slug}").strip()
            target_store.upsert_memory_shard_record(
                shard_id,
                rec_key,
                {
                    "project_slug": proj_slug,
                    "status_summary": safe_sum,
                    "directive": safe_dir,
                    "gemini_synthesis": safe_gem,
                    "version": merged_proj["version"],
                    "op_id": op_id,
                    "updated_epoch": ep,
                },
                sync_state="reconciled_mobile_drive",
            )
            target_store.record_mobile_sync_reconciliation(op_id, env, "applied_mobile_update")
            reconciled_count += 1
            latest_project_slug = proj_slug
            latest_status_summary = safe_sum
        else:
            preserved_doc = dict(local_proj) if isinstance(local_proj, dict) else {}
            conflicts = list(preserved_doc.get("conflict_preserved_mobile_updates") or [])
            conflicts.append({
                "op_id": op_id,
                "mobile_version": ver,
                "mobile_epoch": ep,
                "mobile_updated_at": str(env.get("updated_at") or ""),
                "status_summary": safe_sum[:1000],
                "directive": safe_dir[:600],
                "device_id": str(env.get("device_id") or "mobile"),
                "preserved_reason": f"newer_local_state_exists(local_epoch={local_ep}, mobile_epoch={ep})",
            })
            preserved_doc["conflict_preserved_mobile_updates"] = conflicts[-15:]
            target_store.set_runtime_state("projects", proj_slug, preserved_doc)
            target_store.record_mobile_sync_reconciliation(op_id, env, "preserved_newer_local")
            conflict_preserved_count += 1
            latest_project_slug = proj_slug
            latest_status_summary = str(preserved_doc.get("status_summary") or "")

        if proj_slug not in projects_touched:
            projects_touched.append(proj_slug)
        _archive_processed_queue_file(fp, processed_dir, f"{op_id}.json")

    all_local_projects = target_store.list_runtime_namespace("projects")
    if all_local_projects:
        card_doc = atomic_read_json(dirs["status_card_path"], default={})
        if not isinstance(card_doc, dict):
            card_doc = {}
        card_projects = dict(card_doc.get("projects") if isinstance(card_doc.get("projects"), dict) else {})
        newest_slug = str(card_doc.get("latest_project_slug") or "")
        newest_ep = float(card_doc.get("updated_epoch") or 0.0)
        for p_slug, p_val in all_local_projects.items():
            if not isinstance(p_val, dict):
                continue
            p_ep = float(p_val.get("updated_epoch") or 0.0)
            card_projects[p_slug] = {
                "project_slug": p_slug,
                "status_summary": str(p_val.get("status_summary") or "")[:4000],
                "last_directive": str(p_val.get("last_directive") or "")[:1000],
                "gemini_synthesis": str(p_val.get("gemini_synthesis") or "")[:1200],
                "version": int(p_val.get("version") or 1),
                "updated_epoch": p_ep,
                "updated_at": str(p_val.get("updated_at") or ""),
                "last_op_id": str(p_val.get("last_op_id") or ""),
                "source_device": str(p_val.get("source") or "local_pc"),
            }
            if p_ep >= newest_ep:
                newest_ep = p_ep
                newest_slug = p_slug
        if not latest_project_slug and newest_slug:
            latest_project_slug = newest_slug
            latest_status_summary = str((card_projects.get(newest_slug) or {}).get("status_summary") or "")
        converged_card = {
            "schema_version": "bud_genius_mobile_status_card_v1",
            "latest_project_slug": newest_slug or latest_project_slug,
            "latest_status_summary": str(
                (card_projects.get(newest_slug or latest_project_slug) or {}).get("status_summary") or latest_status_summary
            ),
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "updated_epoch": max(newest_ep, time.time()),
            "projects": card_projects,
        }
        try:
            atomic_write_json(dirs["status_card_path"], converged_card)
        except OSError as card_err:
            _MOBILE_SYNC_LOGGER.debug("Converged status card write skipped: %s", card_err)

    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    summary = {
        "status": "OK",
        "reconciled_at": now_str,
        "reconciled_epoch": time.time(),
        "partition_dir": dirs["partition_dir"],
        "reconciled_count": reconciled_count,
        "skipped_duplicate_count": skipped_duplicate_count,
        "conflict_preserved_count": conflict_preserved_count,
        "quarantined_count": quarantined_count,
        "projects_touched": projects_touched,
        "latest_project_slug": latest_project_slug,
        "latest_status_summary": latest_status_summary[:400],
        "local_wal_preserved": True,
    }
    target_store.set_runtime_state("mobile_drive_sync", "latest_summary", summary)
    return summary
