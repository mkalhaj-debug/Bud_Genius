"""
Bud_Genius 2.0 — SQLite WAL Ledger, Human-Review, Spend, Snapshot & Mobile Reconciliation Mixin
Companion module for `Bud_Genius_Engine/sqlite_state_store.py` (Consecutive Split 3).

Preserves 100% of:
- `needs_human_review` queue operations (`enqueue_human_review`, `list_human_review_queue`, `get_human_review_item`, `resolve_human_review_item`)
- `oss_install_ledger` audit operations (`record_oss_install_ledger`, `list_oss_install_ledger`)
- `storage_partition_telemetry` bounded rolling retention (`max_retained=2000`)
- `gemini_spend_ledger` daily spend & circuit-breaker accounting
- `drive_snapshots` bounded rolling retention (`max_retained=2000`) and safe hot `VACUUM INTO` export to the 500.00 GiB Google Drive partition
- `a2a_tasks` persistence and idempotent mobile Drive sync op reconciliation
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import sqlite3
import tempfile
import time
from typing import Any, Dict, List, Optional

try:
    from .storage_partition_guard import (
        DEFAULT_SNAPSHOT_RETENTION,
        STORAGE_PARTITION_GUARD,
        is_google_drive_synced_path,
        resolve_gdrive_partition_dir,
    )
except ImportError:
    from storage_partition_guard import (
        DEFAULT_SNAPSHOT_RETENTION,
        STORAGE_PARTITION_GUARD,
        is_google_drive_synced_path,
        resolve_gdrive_partition_dir,
    )

DEFAULT_TELEMETRY_ROW_RETENTION = 2000
DEFAULT_DRIVE_SNAPSHOT_ROW_RETENTION = 2000


class _SQLiteLedgerAndSnapshotMixin:
    """Mixin for `SQLiteStateStore` delegating domain ledgers, retention pruning, and hot Drive snapshots."""

    def enqueue_human_review(
        self,
        *,
        record_type: str,
        source_tool: str = "",
        document_ref: str = "",
        confidence_score: float = 0.0,
        reasons: Optional[List[str]] = None,
        extracted_payload: Optional[Dict[str, Any]] = None,
        raw_excerpt: str = "",
        review_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persists an uncertain, incomplete, or math-mismatched record into `needs_human_review`."""
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        rid = (review_id or "").strip() or (
            f"REV-{int(now_ep * 1000)}-{hashlib.sha256(f'{record_type}:{document_ref}:{now_ep}:{random.random()}'.encode('utf-8')).hexdigest()[:8]}"
        )
        clean_reasons = [str(r) for r in (reasons or []) if str(r).strip()]
        clean_payload = dict(extracted_payload) if isinstance(extracted_payload, dict) else {"value": extracted_payload}
        conf_val = round(max(0.0, min(1.0, float(confidence_score))), 4)
        excerpt_val = str(raw_excerpt or "")[:2000]

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO needs_human_review (
                    review_id, record_type, source_tool, document_ref,
                    confidence_score, reasons_json, extracted_payload_json,
                    raw_excerpt, status, reviewer_notes,
                    created_at, updated_at, updated_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'NEEDS_HUMAN_REVIEW', '', ?, ?, ?)
                ON CONFLICT(review_id) DO UPDATE SET
                    confidence_score = excluded.confidence_score,
                    reasons_json = excluded.reasons_json,
                    extracted_payload_json = excluded.extracted_payload_json,
                    raw_excerpt = excluded.raw_excerpt,
                    status = 'NEEDS_HUMAN_REVIEW',
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch;
                """,
                (
                    rid,
                    str(record_type or "document"),
                    str(source_tool or ""),
                    str(document_ref or ""),
                    conf_val,
                    json.dumps(clean_reasons, ensure_ascii=False),
                    json.dumps(clean_payload, ensure_ascii=False, default=str),
                    excerpt_val,
                    now_str,
                    now_str,
                    now_ep,
                ),
            )

        self._run_sqlite_retry(_op, write=True)
        return {
            "review_id": rid,
            "record_type": str(record_type or "document"),
            "source_tool": str(source_tool or ""),
            "document_ref": str(document_ref or ""),
            "confidence_score": conf_val,
            "reasons": clean_reasons,
            "extracted_payload": clean_payload,
            "raw_excerpt": excerpt_val,
            "status": "NEEDS_HUMAN_REVIEW",
            "created_at": now_str,
            "updated_at": now_str,
        }

    def list_human_review_queue(
        self,
        status: Optional[str] = "NEEDS_HUMAN_REVIEW",
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Lists queued records awaiting (or resolved from) human review."""
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
            if status:
                rows = conn.execute(
                    "SELECT * FROM needs_human_review WHERE status = ? ORDER BY updated_epoch DESC LIMIT ?;",
                    (status, max(1, int(limit))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM needs_human_review ORDER BY updated_epoch DESC LIMIT ?;",
                    (max(1, int(limit)),),
                ).fetchall()
            items: List[Dict[str, Any]] = []
            for r in rows:
                items.append({
                    "review_id": str(r["review_id"]),
                    "record_type": str(r["record_type"]),
                    "source_tool": str(r["source_tool"]),
                    "document_ref": str(r["document_ref"]),
                    "confidence_score": float(r["confidence_score"]),
                    "reasons": json.loads(r["reasons_json"]) if r["reasons_json"] else [],
                    "extracted_payload": json.loads(r["extracted_payload_json"]) if r["extracted_payload_json"] else {},
                    "raw_excerpt": str(r["raw_excerpt"]),
                    "status": str(r["status"]),
                    "reviewer_notes": str(r["reviewer_notes"]),
                    "created_at": str(r["created_at"]),
                    "updated_at": str(r["updated_at"]),
                })
            return items

        return list(self._run_sqlite_retry(_op, write=False) or [])

    def get_human_review_item(self, review_id: str) -> Optional[Dict[str, Any]]:
        """Fetches a single `needs_human_review` entry by `review_id`."""
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
            r = conn.execute(
                "SELECT * FROM needs_human_review WHERE review_id = ?;",
                (str(review_id),),
            ).fetchone()
            if r is None:
                return None
            return {
                "review_id": str(r["review_id"]),
                "record_type": str(r["record_type"]),
                "source_tool": str(r["source_tool"]),
                "document_ref": str(r["document_ref"]),
                "confidence_score": float(r["confidence_score"]),
                "reasons": json.loads(r["reasons_json"]) if r["reasons_json"] else [],
                "extracted_payload": json.loads(r["extracted_payload_json"]) if r["extracted_payload_json"] else {},
                "raw_excerpt": str(r["raw_excerpt"]),
                "status": str(r["status"]),
                "reviewer_notes": str(r["reviewer_notes"]),
                "created_at": str(r["created_at"]),
                "updated_at": str(r["updated_at"]),
            }

        return self._run_sqlite_retry(_op, write=False)

    def resolve_human_review_item(
        self,
        review_id: str,
        status: str = "APPROVED",
        reviewer_notes: str = "",
    ) -> bool:
        """Marks a `needs_human_review` record as APPROVED, REJECTED, or CORRECTED."""
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")

        def _op(conn: sqlite3.Connection) -> bool:
            cur = conn.execute(
                """
                UPDATE needs_human_review
                SET status = ?, reviewer_notes = ?, updated_at = ?, updated_epoch = ?
                WHERE review_id = ?;
                """,
                (str(status), str(reviewer_notes)[:1000], now_str, now_ep, str(review_id)),
            )
            return int(cur.rowcount or 0) > 0

        return bool(self._run_sqlite_retry(_op, write=True))

    def record_oss_install_ledger(
        self,
        *,
        action: str,
        ecosystem: str,
        package_id: str,
        package_name: str = "",
        version: str = "",
        license_name: str = "",
        digest: str = "",
        dry_run: bool = True,
        approval_status: str = "DRY_RUN_PREVIEW",
        status: str = "DRY_RUN_PLANNED",
        install_command: str = "",
        uninstall_command: str = "",
        details: Optional[Dict[str, Any]] = None,
        ledger_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Logs an OSS check, dry-run plan, Hard-Rail block, or verified install into `oss_install_ledger`."""
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        lid = (ledger_id or "").strip() or (
            f"OSS-{int(now_ep * 1000)}-{hashlib.sha256(f'{ecosystem}:{package_id}:{now_ep}:{random.random()}'.encode('utf-8')).hexdigest()[:8]}"
        )
        dry_int = 1 if dry_run else 0
        details_dict = dict(details) if isinstance(details, dict) else {}

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO oss_install_ledger (
                    ledger_id, action, ecosystem, package_id, package_name,
                    version, license, digest, dry_run, approval_status, status,
                    install_command, uninstall_command, details_json,
                    recorded_at, recorded_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ledger_id) DO UPDATE SET
                    status = excluded.status,
                    approval_status = excluded.approval_status,
                    details_json = excluded.details_json,
                    recorded_at = excluded.recorded_at,
                    recorded_epoch = excluded.recorded_epoch;
                """,
                (
                    lid,
                    str(action or "check"),
                    str(ecosystem or "auto"),
                    str(package_id or ""),
                    str(package_name or package_id or ""),
                    str(version or ""),
                    str(license_name or ""),
                    str(digest or ""),
                    dry_int,
                    str(approval_status or ""),
                    str(status or ""),
                    str(install_command or ""),
                    str(uninstall_command or ""),
                    json.dumps(details_dict, ensure_ascii=False, default=str),
                    now_str,
                    now_ep,
                ),
            )

        self._run_sqlite_retry(_op, write=True)
        return {
            "ledger_id": lid,
            "action": str(action or "check"),
            "ecosystem": str(ecosystem or "auto"),
            "package_id": str(package_id or ""),
            "package_name": str(package_name or package_id or ""),
            "version": str(version or ""),
            "license": str(license_name or ""),
            "digest": str(digest or ""),
            "dry_run": bool(dry_run),
            "approval_status": str(approval_status or ""),
            "status": str(status or ""),
            "install_command": str(install_command or ""),
            "uninstall_command": str(uninstall_command or ""),
            "details": details_dict,
            "recorded_at": now_str,
            "recorded_epoch": now_ep,
        }

    def list_oss_install_ledger(
        self,
        *,
        package_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Queries recent `oss_install_ledger` audit rows."""
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
            clauses: List[str] = []
            params: List[Any] = []
            if package_id:
                clauses.append("package_id = ?")
                params.append(str(package_id))
            if status:
                clauses.append("status = ?")
                params.append(str(status))
            where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
            params.append(max(1, int(limit)))
            rows = conn.execute(
                f"SELECT * FROM oss_install_ledger {where_sql} ORDER BY recorded_epoch DESC LIMIT ?;",
                tuple(params),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                out.append({
                    "ledger_id": str(r["ledger_id"]),
                    "action": str(r["action"]),
                    "ecosystem": str(r["ecosystem"]),
                    "package_id": str(r["package_id"]),
                    "package_name": str(r["package_name"]),
                    "version": str(r["version"]),
                    "license": str(r["license"]),
                    "digest": str(r["digest"]),
                    "dry_run": bool(int(r["dry_run"])),
                    "approval_status": str(r["approval_status"]),
                    "status": str(r["status"]),
                    "install_command": str(r["install_command"]),
                    "uninstall_command": str(r["uninstall_command"]),
                    "details": json.loads(r["details_json"]) if r["details_json"] else {},
                    "recorded_at": str(r["recorded_at"]),
                    "recorded_epoch": float(r["recorded_epoch"]),
                })
            return out

        return list(self._run_sqlite_retry(_op, write=False) or [])

    def record_storage_telemetry(self, rec: Dict[str, Any], max_retained: int = DEFAULT_TELEMETRY_ROW_RETENTION) -> None:
        self.ensure_initialized(auto_migrate=False)
        now_ep = float(rec.get("recorded_epoch") or time.time())
        now_str = str(rec.get("recorded_at") or time.strftime("%Y-%m-%d %H:%M:%S"))
        breakdown_json = json.dumps(rec.get("shard_breakdown") or {}, ensure_ascii=False)
        allowed_int = 1 if rec.get("allowed") else 0
        keep_cap = max(1, int(max_retained))

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO storage_partition_telemetry (
                    recorded_at, recorded_epoch, partition_path, operation,
                    current_usage_bytes, projected_write_bytes, projected_total_bytes,
                    ceiling_bytes, warning_bytes, drive_free_bytes, drive_total_bytes,
                    shard_breakdown_json, pruned_files_count, pruned_bytes,
                    allowed, status, alert_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    now_str,
                    now_ep,
                    str(rec.get("partition_path") or ""),
                    str(rec.get("operation") or "check"),
                    int(rec.get("current_usage_bytes") or 0),
                    int(rec.get("projected_write_bytes") or 0),
                    int(rec.get("projected_total_bytes") or 0),
                    int(rec.get("ceiling_bytes") or 0),
                    int(rec.get("warning_bytes") or 0),
                    int(rec.get("drive_free_bytes") or 0),
                    int(rec.get("drive_total_bytes") or 0),
                    breakdown_json,
                    int(rec.get("pruned_files_count") or 0),
                    int(rec.get("pruned_bytes") or 0),
                    allowed_int,
                    str(rec.get("status") or ""),
                    str(rec.get("alert_message") or ""),
                ),
            )
            cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM storage_partition_telemetry;").fetchone()
            total_cnt = int(cnt_row["cnt"]) if cnt_row is not None else 0
            if total_cnt > keep_cap:
                conn.execute(
                    """
                    DELETE FROM storage_partition_telemetry
                    WHERE id IN (
                        SELECT id FROM storage_partition_telemetry ORDER BY recorded_epoch ASC, id ASC LIMIT ?
                    );
                    """,
                    (total_cnt - keep_cap,),
                )
            if not allowed_int or rec.get("alert_message"):
                conn.execute(
                    """
                    INSERT INTO runtime_state (namespace, state_key, payload_json, updated_at, updated_epoch, pid)
                    VALUES ('storage_alerts', 'latest_alert', ?, ?, ?, ?)
                    ON CONFLICT(namespace, state_key) DO UPDATE SET
                        payload_json = excluded.payload_json,
                        updated_at = excluded.updated_at,
                        updated_epoch = excluded.updated_epoch,
                        pid = excluded.pid;
                    """,
                    (json.dumps(rec, ensure_ascii=False, default=str), now_str, now_ep, os.getpid()),
                )

        self._run_sqlite_retry(_op, write=True)

    def record_gemini_spend_event(
        self,
        *,
        model_id: str,
        tier: str = "tier_2_agentic",
        input_tokens: int = 0,
        output_tokens: int = 0,
        cached_input_tokens: int = 0,
        estimated_cost_usd: float = 0.0,
        is_background: bool = False,
        status: str = "OK",
        day_utc: Optional[str] = None,
        max_retained: int = 5000,
    ) -> Dict[str, Any]:
        """Persists a Gemini API token/cost event in `gemini_spend_ledger` with bounded rolling retention."""
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        eff_day = (day_utc or time.strftime("%Y-%m-%d", time.gmtime(now_ep))).strip()
        in_tok = max(0, int(input_tokens))
        cached_tok = max(0, min(in_tok, int(cached_input_tokens)))
        out_tok = max(0, int(output_tokens))
        cost_val = round(max(0.0, float(estimated_cost_usd)), 8)
        bg_int = 1 if is_background else 0
        keep_cap = max(100, int(max_retained))

        def _op(conn: sqlite3.Connection) -> float:
            conn.execute(
                """
                INSERT INTO gemini_spend_ledger (
                    day_utc, model_id, tier, is_background,
                    input_tokens, cached_input_tokens, output_tokens,
                    estimated_cost_usd, status, recorded_at, recorded_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    eff_day,
                    str(model_id or "unknown"),
                    str(tier or "tier_2_agentic"),
                    bg_int,
                    in_tok,
                    cached_tok,
                    out_tok,
                    cost_val,
                    str(status or "OK"),
                    now_str,
                    now_ep,
                ),
            )
            cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM gemini_spend_ledger;").fetchone()
            total_cnt = int(cnt_row["cnt"]) if cnt_row is not None else 0
            if total_cnt > keep_cap:
                conn.execute(
                    """
                    DELETE FROM gemini_spend_ledger
                    WHERE id IN (
                        SELECT id FROM gemini_spend_ledger ORDER BY recorded_epoch ASC, id ASC LIMIT ?
                    );
                    """,
                    (total_cnt - keep_cap,),
                )
            sum_row = conn.execute(
                "SELECT COALESCE(SUM(estimated_cost_usd), 0.0) AS day_usd FROM gemini_spend_ledger WHERE day_utc = ?;",
                (eff_day,),
            ).fetchone()
            return float(sum_row["day_usd"]) if sum_row is not None else cost_val

        day_total = float(self._run_sqlite_retry(_op, write=True) or 0.0)
        return {
            "day_utc": eff_day,
            "model_id": str(model_id or "unknown"),
            "tier": str(tier or "tier_2_agentic"),
            "is_background": bool(is_background),
            "input_tokens": in_tok,
            "cached_input_tokens": cached_tok,
            "output_tokens": out_tok,
            "estimated_cost_usd": cost_val,
            "daily_cumulative_usd": round(day_total, 8),
            "status": str(status or "OK"),
            "recorded_at": now_str,
        }

    def get_gemini_daily_spend_summary(self, day_utc: Optional[str] = None) -> Dict[str, Any]:
        """Aggregates daily token counts and USD spend across models for `day_utc` (default today UTC)."""
        self.ensure_initialized(auto_migrate=False)
        eff_day = (day_utc or time.strftime("%Y-%m-%d", time.gmtime())).strip()

        def _op(conn: sqlite3.Connection) -> Dict[str, Any]:
            tot = conn.execute(
                """
                SELECT
                    COUNT(*) AS calls,
                    COALESCE(SUM(input_tokens), 0) AS in_tok,
                    COALESCE(SUM(cached_input_tokens), 0) AS cached_tok,
                    COALESCE(SUM(output_tokens), 0) AS out_tok,
                    COALESCE(SUM(estimated_cost_usd), 0.0) AS total_usd
                FROM gemini_spend_ledger
                WHERE day_utc = ?;
                """,
                (eff_day,),
            ).fetchone()
            rows = conn.execute(
                """
                SELECT
                    model_id,
                    COUNT(*) AS calls,
                    COALESCE(SUM(input_tokens), 0) AS in_tok,
                    COALESCE(SUM(cached_input_tokens), 0) AS cached_tok,
                    COALESCE(SUM(output_tokens), 0) AS out_tok,
                    COALESCE(SUM(estimated_cost_usd), 0.0) AS model_usd
                FROM gemini_spend_ledger
                WHERE day_utc = ?
                GROUP BY model_id
                ORDER BY model_usd DESC;
                """,
                (eff_day,),
            ).fetchall()
            by_model: Dict[str, Dict[str, Any]] = {}
            for r in rows:
                by_model[str(r["model_id"])] = {
                    "calls": int(r["calls"]),
                    "input_tokens": int(r["in_tok"]),
                    "cached_input_tokens": int(r["cached_tok"]),
                    "output_tokens": int(r["out_tok"]),
                    "estimated_cost_usd": round(float(r["model_usd"]), 8),
                }
            return {
                "day_utc": eff_day,
                "calls": int(tot["calls"]) if tot else 0,
                "input_tokens": int(tot["in_tok"]) if tot else 0,
                "cached_input_tokens": int(tot["cached_tok"]) if tot else 0,
                "output_tokens": int(tot["out_tok"]) if tot else 0,
                "total_usd": round(float(tot["total_usd"]) if tot else 0.0, 8),
                "by_model": by_model,
            }

        return dict(
            self._run_sqlite_retry(_op, write=False)
            or {"day_utc": eff_day, "total_usd": 0.0, "calls": 0, "by_model": {}}
        )

    def record_drive_snapshot_entry(
        self,
        *,
        snapshot_filename: str,
        snapshot_path: str,
        byte_size: int,
        sha256: str,
        integrity_check: str = "ok",
        trigger_reason: str = "scheduled_15m",
        created_at: Optional[str] = None,
        created_epoch: Optional[float] = None,
        max_retained: int = DEFAULT_DRIVE_SNAPSHOT_ROW_RETENTION,
    ) -> Dict[str, Any]:
        """Records a Drive snapshot row in `drive_snapshots` with automatic bounded rolling retention (`B-08`)."""
        self.ensure_initialized(auto_migrate=False)
        now_ep = float(created_epoch if created_epoch is not None else time.time())
        now_str = str(created_at or time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now_ep)))
        keep_cap = max(1, int(max_retained))
        snap_fn = str(snapshot_filename).strip()
        snap_p = str(snapshot_path).strip()
        b_size = max(0, int(byte_size))
        sha_s = str(sha256).strip()
        integ_s = str(integrity_check or "ok").strip()
        reason_s = str(trigger_reason or "scheduled_15m").strip()

        def _log_snap(conn: sqlite3.Connection) -> int:
            conn.execute(
                """
                INSERT INTO drive_snapshots (
                    snapshot_filename, snapshot_path, byte_size, sha256,
                    integrity_check, created_at, created_epoch, trigger_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(snapshot_filename) DO UPDATE SET
                    snapshot_path = excluded.snapshot_path,
                    byte_size = excluded.byte_size,
                    sha256 = excluded.sha256,
                    integrity_check = excluded.integrity_check,
                    created_at = excluded.created_at,
                    created_epoch = excluded.created_epoch,
                    trigger_reason = excluded.trigger_reason;
                """,
                (snap_fn, snap_p, b_size, sha_s, integ_s, now_str, now_ep, reason_s),
            )
            snap_cnt_row = conn.execute("SELECT COUNT(*) AS cnt FROM drive_snapshots;").fetchone()
            snap_total = int(snap_cnt_row["cnt"]) if snap_cnt_row is not None else 0
            pruned_db_rows = 0
            if snap_total > keep_cap:
                pruned_db_rows = snap_total - keep_cap
                conn.execute(
                    """
                    DELETE FROM drive_snapshots
                    WHERE id IN (
                        SELECT id FROM drive_snapshots ORDER BY created_epoch ASC, id ASC LIMIT ?
                    );
                    """,
                    (pruned_db_rows,),
                )
            conn.execute(
                """
                INSERT INTO runtime_state (namespace, state_key, payload_json, updated_at, updated_epoch, pid)
                VALUES ('snapshots', 'last_export', ?, ?, ?, ?)
                ON CONFLICT(namespace, state_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch,
                    pid = excluded.pid;
                """,
                (
                    json.dumps({
                        "snapshot_filename": snap_fn,
                        "snapshot_path": snap_p,
                        "byte_size": b_size,
                        "sha256": sha_s,
                        "integrity_check": integ_s,
                        "exported_at": now_str,
                        "exported_epoch": now_ep,
                        "trigger_reason": reason_s,
                    }),
                    now_str,
                    now_ep,
                    os.getpid(),
                ),
            )
            return max(0, snap_total - pruned_db_rows)

        retained_rows = int(self._run_sqlite_retry(_log_snap, write=True) or 0)
        return {
            "snapshot_filename": snap_fn,
            "snapshot_path": snap_p,
            "byte_size": b_size,
            "sha256": sha_s,
            "integrity_check": integ_s,
            "created_at": now_str,
            "created_epoch": now_ep,
            "retained_db_rows": retained_rows,
            "max_retained": keep_cap,
        }

    def export_hot_snapshot_to_gdrive(
        self,
        trigger_reason: str = "scheduled_15m",
        partition_dir: Optional[str] = None,
        max_keep: int = DEFAULT_SNAPSHOT_RETENTION,
    ) -> Dict[str, Any]:
        """Exports a self-contained SQLite snapshot (`bud_genius_snapshot_<YYYYMMDD_HHMMSS>.db`)
        using `VACUUM INTO` (fallback `Connection.backup()`) -> local staging -> `PRAGMA integrity_check;` ->
        500.00 GiB partition pre-flight check -> atomic move into `<Partition>\\snapshots\\` -> retain last 5."""
        self.ensure_initialized(auto_migrate=False)
        src_db = self.db_path
        target_part = partition_dir or resolve_gdrive_partition_dir(create_if_missing=True)
        if not target_part or not os.path.isdir(target_part):
            return {
                "exported": False,
                "status": "GDRIVE_UNMOUNTED",
                "reason": "Google Drive 500.00 GiB partition is not currently mounted.",
            }

        staging_dir = os.path.join(os.path.dirname(src_db), "staging")
        os.makedirs(staging_dir, exist_ok=True)
        if is_google_drive_synced_path(staging_dir):
            staging_dir = os.path.join(tempfile.gettempdir(), "bud_genius_sqlite_staging")
            os.makedirs(staging_dir, exist_ok=True)

        ts = time.strftime("%Y%m%d_%H%M%S")
        snap_name = f"bud_genius_snapshot_{ts}.db"
        snap_dir = os.path.join(target_part, "snapshots")
        os.makedirs(snap_dir, exist_ok=True)
        dest_path = os.path.join(snap_dir, snap_name)
        if os.path.exists(dest_path):
            snap_name = f"bud_genius_snapshot_{ts}_{int(time.time() * 1000) % 1000:03d}.db"
            dest_path = os.path.join(snap_dir, snap_name)

        staged_path = os.path.join(staging_dir, f"stage_{os.getpid()}_{snap_name}")
        tmp_dest: Optional[str] = None
        if os.path.exists(staged_path):
            try:
                os.remove(staged_path)
            except OSError:
                pass

        try:
            def _vacuum_or_backup(conn: sqlite3.Connection) -> str:
                try:
                    conn.execute("PRAGMA wal_checkpoint(PASSIVE);")
                except sqlite3.Error as ckpt_err:
                    _SQLITE_LEDGER_LOGGER.debug("Pre-snapshot PASSIVE WAL checkpoint notice: %s", ckpt_err) if "_SQLITE_LEDGER_LOGGER" in globals() else None
                try:
                    escaped = staged_path.replace("'", "''")
                    conn.execute(f"VACUUM INTO '{escaped}';")
                    return "VACUUM_INTO"
                except sqlite3.Error:
                    for candidate in (staged_path, f"{staged_path}-wal", f"{staged_path}-shm", f"{staged_path}-journal"):
                        if os.path.exists(candidate):
                            try:
                                os.remove(candidate)
                            except OSError:
                                pass
                    b_conn = sqlite3.connect(staged_path)
                    try:
                        conn.backup(b_conn)
                        b_conn.execute("PRAGMA journal_mode=DELETE;")
                    finally:
                        b_conn.close()
                    return "SQLITE_BACKUP_API"

            method_used = self._run_sqlite_retry(_vacuum_or_backup, write=False)

            chk_conn = sqlite3.connect(staged_path)
            try:
                row = chk_conn.execute("PRAGMA integrity_check;").fetchone()
                integrity = str(row[0] if row else "failed").strip()
            finally:
                chk_conn.close()

            if integrity.lower() != "ok":
                raise RuntimeError(f"Staged SQLite snapshot failed PRAGMA integrity_check: {integrity}")

            staged_bytes = os.path.getsize(staged_path)
            h = hashlib.sha256()
            with open(staged_path, "rb") as sf:
                for chunk in iter(lambda: sf.read(65536), b""):
                    h.update(chunk)
            sha_hex = h.hexdigest()

            preflight = STORAGE_PARTITION_GUARD.preflight_check_and_enforce(
                projected_write_bytes=staged_bytes,
                operation=f"snapshot_export:{trigger_reason}",
                partition_dir=target_part,
                target_file_path=dest_path,
                raise_on_block=False,
            )
            if not preflight.get("allowed", False):
                return {
                    "exported": False,
                    "status": preflight.get("status", "HARD_RAIL_RULE_4_BLOCKED"),
                    "preflight": preflight,
                    "reason": preflight.get("alert_message", "Blocked by 500.00 GiB partition guard."),
                }

            tmp_dest = os.path.join(snap_dir, f".tmp_{os.getpid()}_{snap_name}")
            shutil.copy2(staged_path, tmp_dest)
            try:
                with open(tmp_dest, "rb") as tf:
                    os.fsync(tf.fileno())
            except OSError:
                pass
            max_replace_attempts = 5
            for attempt in range(max_replace_attempts):
                try:
                    os.replace(tmp_dest, dest_path)
                    tmp_dest = None
                    break
                except PermissionError:
                    if attempt >= max_replace_attempts - 1:
                        raise
                    backoff_s = (0.15 * (2 ** attempt)) + random.uniform(0.01, 0.05)
                    time.sleep(backoff_s)

            pruned_cnt, pruned_b, _pruned_list = STORAGE_PARTITION_GUARD.prune_snapshots_and_archives(
                target_part,
                keep_snapshots=max_keep,
                bytes_to_reclaim=0,
            )

            now_ep = time.time()
            now_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now_ep))
            self.record_drive_snapshot_entry(
                snapshot_filename=snap_name,
                snapshot_path=dest_path,
                byte_size=staged_bytes,
                sha256=sha_hex,
                integrity_check=integrity,
                trigger_reason=trigger_reason,
                created_at=now_str,
                created_epoch=now_ep,
                max_retained=DEFAULT_DRIVE_SNAPSHOT_ROW_RETENTION,
            )

            return {
                "exported": True,
                "status": "OK",
                "method": method_used,
                "snapshot_filename": snap_name,
                "snapshot_path": dest_path,
                "partition_dir": target_part,
                "byte_size": staged_bytes,
                "sha256": sha_hex,
                "integrity_check": integrity,
                "pruned_old_snapshots": pruned_cnt,
                "pruned_bytes": pruned_b,
                "retained_limit": max_keep,
                "preflight": preflight,
            }
        finally:
            if tmp_dest and os.path.exists(tmp_dest):
                try:
                    os.remove(tmp_dest)
                except OSError:
                    pass
            if os.path.exists(staged_path):
                try:
                    os.remove(staged_path)
                except OSError:
                    pass

    def upsert_a2a_task(self, task_obj: Dict[str, Any], max_retained: int = 1000) -> Dict[str, Any]:
        """Persists or updates an A2A JSON-RPC task object so `tasks/get` and `tasks/cancel` survive restarts."""
        if not isinstance(task_obj, dict) or not str(task_obj.get("id") or "").strip():
            raise ValueError("upsert_a2a_task requires a task dict with a non-empty 'id'.")
        self.ensure_initialized()
        task_id = str(task_obj["id"]).strip()
        session_id = str(task_obj.get("sessionId") or "").strip()
        meta = task_obj.get("metadata") if isinstance(task_obj.get("metadata"), dict) else {}
        skill_id = str(meta.get("skillId") or "default").strip() or "default"
        status_obj = task_obj.get("status") if isinstance(task_obj.get("status"), dict) else {}
        state_str = str(status_obj.get("state") or "working").strip() or "working"
        now_ep = time.time()
        now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ep))
        serialized = json.dumps(task_obj, ensure_ascii=False, default=str)
        keep_cap = max(50, int(max_retained))

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO a2a_tasks (
                    task_id, session_id, skill_id, state, task_json, created_at, updated_at, updated_epoch
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    session_id = excluded.session_id,
                    skill_id = excluded.skill_id,
                    state = excluded.state,
                    task_json = excluded.task_json,
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch;
                """,
                (task_id, session_id, skill_id, state_str, serialized, now_iso, now_iso, now_ep),
            )
            total_row = conn.execute("SELECT COUNT(*) AS cnt FROM a2a_tasks;").fetchone()
            total_cnt = int(total_row["cnt"]) if total_row is not None else 0
            if total_cnt > keep_cap:
                excess = total_cnt - keep_cap
                conn.execute(
                    """
                    DELETE FROM a2a_tasks
                    WHERE task_id IN (
                        SELECT task_id FROM a2a_tasks ORDER BY updated_epoch ASC LIMIT ?
                    );
                    """,
                    (excess,),
                )

        self._run_sqlite_retry(_op, write=True)
        return task_obj

    def get_a2a_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a persisted A2A task record by `task_id` (returns `None` when absent)."""
        clean_id = str(task_id or "").strip()
        if not clean_id:
            return None
        self.ensure_initialized()

        def _op(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
            row = conn.execute(
                "SELECT task_json FROM a2a_tasks WHERE task_id = ?;",
                (clean_id,),
            ).fetchone()
            if row is None:
                return None
            parsed = json.loads(row["task_json"])
            return parsed if isinstance(parsed, dict) else None

        return self._run_sqlite_retry(_op, write=False)

    def is_mobile_sync_op_processed(self, op_id: str) -> bool:
        """Returns True if `op_id` from `<Drive>/mobile_sync_queue/` was already reconciled into local WAL."""
        clean_op = str(op_id or "").strip()
        if not clean_op:
            return False
        existing = self.get_runtime_state("mobile_drive_sync_ops", clean_op, default=None)
        return isinstance(existing, dict) and bool(existing.get("processed"))

    def record_mobile_sync_reconciliation(
        self,
        op_id: str,
        envelope: Dict[str, Any],
        outcome: str,
        max_retained: int = 1000,
    ) -> Dict[str, Any]:
        """Persists an idempotent reconciliation receipt for a mobile Drive sync envelope with rolling pruning."""
        self.ensure_initialized(auto_migrate=False)
        clean_op = str(op_id or "").strip()
        if not clean_op:
            raise ValueError("record_mobile_sync_reconciliation requires a non-empty op_id.")
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now_ep))
        keep_cap = max(25, int(max_retained))
        receipt = {
            "op_id": clean_op,
            "processed": True,
            "outcome": str(outcome or "applied"),
            "project_slug": str((envelope or {}).get("project_slug") or "default_project"),
            "version": int((envelope or {}).get("version") or 1),
            "mobile_epoch": float((envelope or {}).get("updated_epoch") or now_ep),
            "device_id": str((envelope or {}).get("device_id") or "mobile_client"),
            "reconciled_at": now_str,
            "reconciled_epoch": now_ep,
        }

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO runtime_state (namespace, state_key, payload_json, updated_at, updated_epoch, pid)
                VALUES ('mobile_drive_sync_ops', ?, ?, ?, ?, ?)
                ON CONFLICT(namespace, state_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch,
                    pid = excluded.pid;
                """,
                (clean_op, json.dumps(receipt, ensure_ascii=False), now_str, now_ep, os.getpid()),
            )
            cnt_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM runtime_state WHERE namespace = 'mobile_drive_sync_ops';"
            ).fetchone()
            total_ops = int(cnt_row["cnt"]) if cnt_row is not None else 0
            if total_ops > keep_cap:
                conn.execute(
                    """
                    DELETE FROM runtime_state
                    WHERE namespace = 'mobile_drive_sync_ops'
                      AND state_key IN (
                          SELECT state_key FROM runtime_state
                          WHERE namespace = 'mobile_drive_sync_ops'
                          ORDER BY updated_epoch ASC
                          LIMIT ?
                      );
                    """,
                    (total_ops - keep_cap,),
                )
            msg = (
                f"[MOBILE-DRIVE-SYNC] op_id={clean_op} project={receipt['project_slug']} "
                f"v={receipt['version']} outcome={receipt['outcome']}"
            )
            conn.execute(
                "INSERT INTO comms_events (event_type, message, created_at, created_epoch) VALUES (?, ?, ?, ?);",
                ("MOBILE_DRIVE_RECONCILED", msg, now_str, now_ep),
            )

        self._run_sqlite_retry(_op, write=True)
        return receipt
