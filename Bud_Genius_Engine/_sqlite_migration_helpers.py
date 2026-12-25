"""
Bud_Genius 2.0 — Extracted Legacy JSON-to-SQLite Migration Helpers (`_sqlite_migration_helpers.py`)
Companion helper module for `sqlite_state_store.py` (`C-10` modularization) handling one-time
atomic import of legacy `SHARD-01..05.json`, `Shard_0..Shard_9.json`, and runtime registries into
local WAL SQLite (`bud_genius_state.db`) with timestamped archival under `legacy_json_backup/`.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import time
from typing import Any, Callable, Dict, List, Optional, Tuple


def _merge_legacy_dicts(primary: Any, secondary: Any) -> Any:
    """Additive union merge used during one-time legacy JSON import so local & Drive history both survive."""
    if isinstance(primary, dict) and isinstance(secondary, dict):
        out = dict(secondary)
        for k, v in primary.items():
            if k not in out:
                out[k] = v
            elif isinstance(v, dict) and isinstance(out[k], dict):
                t1 = float(v.get("timestamp", 0) or 0) if isinstance(v.get("timestamp"), (int, float)) else 0.0
                t2 = float(out[k].get("timestamp", 0) or 0) if isinstance(out[k].get("timestamp"), (int, float)) else 0.0
                out[k] = _merge_legacy_dicts(v, out[k]) if t1 >= t2 else _merge_legacy_dicts(out[k], v)
            else:
                out[k] = v
        return out
    return primary if primary is not None else secondary


def _safe_read_json_file(filepath: str) -> Optional[Any]:
    if not filepath or not os.path.isfile(filepath):
        return None
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            return json.load(f)
    except Exception:
        return None


def execute_legacy_json_to_sqlite_migration(
    store: Any,
    *,
    bud_appdata_dir: Optional[str] = None,
    gdrive_legacy_dir: Optional[str] = None,
    appdata_resolver: Callable[[], str],
    retry_runner: Callable[..., Any],
) -> Dict[str, Any]:
    """Scans existing SHARD-01..05.json, Shard_1..9.json, shards_manifest.json, and master_index.json,
    imports all records into SQLite inside ONE single atomic transaction, and archives original local
    JSON shard files into `%LOCALAPPDATA%\\BudGenius\\legacy_json_backup\\<YYYYMMDD_HHMMSS>\\`."""
    existing_receipt = store.get_runtime_state("migration", "legacy_json_to_sqlite_v1", default=None)
    if isinstance(existing_receipt, dict) and existing_receipt.get("completed"):
        return existing_receipt

    app_dir = bud_appdata_dir or appdata_resolver()
    local_shards_dir = os.path.join(app_dir, "GoogleDrive_Shards")
    local_sip10_dir = os.path.join(app_dir, "SIP10_Shards")

    if gdrive_legacy_dir is None:
        for letter in ("G", "H", "I", "J"):
            cand = f"{letter}:\\My Drive\\Bud_Genius_Memory_Shards"
            if os.path.isdir(cand):
                gdrive_legacy_dir = cand
                break

    shard_payloads: Dict[str, Dict[str, Any]] = {}
    manifest_payload: Optional[Dict[str, Any]] = None
    local_files_to_archive: List[Tuple[str, str]] = []

    for fname in ("shards_manifest.json", "SHARD-01.json", "SHARD-02.json", "SHARD-03.json", "SHARD-04.json", "SHARD-05.json"):
        lp = os.path.join(local_shards_dir, fname)
        gp = os.path.join(gdrive_legacy_dir, fname) if gdrive_legacy_dir else ""
        l_obj = _safe_read_json_file(lp)
        g_obj = _safe_read_json_file(gp) if gp else None
        merged = _merge_legacy_dicts(l_obj, g_obj)
        if os.path.isfile(lp):
            local_files_to_archive.append((lp, os.path.join("GoogleDrive_Shards", fname)))
        if fname == "shards_manifest.json":
            if isinstance(merged, dict):
                manifest_payload = merged
        else:
            sid = os.path.splitext(fname)[0]
            if isinstance(merged, dict):
                shard_payloads[sid] = merged

    sip10_payloads: Dict[str, Dict[str, Any]] = {}
    gdrive_sip_dir = os.path.join(gdrive_legacy_dir, "SIP10_Shards") if gdrive_legacy_dir else ""
    sip_files = [("Shard_0", "master_index.json")] + [(f"Shard_{i}", f"Shard_{i}.json") for i in range(1, 10)]
    for sid, fname in sip_files:
        lp = os.path.join(local_sip10_dir, fname)
        gp = os.path.join(gdrive_sip_dir, fname) if gdrive_sip_dir else ""
        l_obj = _safe_read_json_file(lp)
        g_obj = _safe_read_json_file(gp) if gp else None
        merged = _merge_legacy_dicts(l_obj, g_obj)
        if os.path.isfile(lp):
            local_files_to_archive.append((lp, os.path.join("SIP10_Shards", fname)))
        if isinstance(merged, dict) and merged:
            sip10_payloads[sid] = merged

    registry_payloads: Dict[str, Any] = {}
    gdrive_reg_dir = os.path.join(gdrive_legacy_dir, "Unified_State_Registries") if gdrive_legacy_dir else ""
    for reg_fn in ("learned_skills.json", "assimilated_tools.json", "scheduled_tasks.json", "dormant_learning_state.json", "persistent_memory.json"):
        lp = os.path.join(app_dir, reg_fn)
        gp = os.path.join(gdrive_reg_dir, reg_fn) if gdrive_reg_dir else ""
        l_obj = _safe_read_json_file(lp)
        g_obj = _safe_read_json_file(gp) if gp else None
        merged = _merge_legacy_dicts(l_obj, g_obj) if (isinstance(l_obj, dict) and isinstance(g_obj, dict)) else (l_obj if l_obj is not None else g_obj)
        if merged is not None:
            registry_payloads[os.path.splitext(reg_fn)[0]] = merged

    ts_tag = time.strftime("%Y%m%d_%H%M%S")
    archive_root = os.path.join(app_dir, "legacy_json_backup", ts_tag)
    now_ep = time.time()
    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    counts = {"memory_shard_records": 0, "sip10_records": 0, "registry_keys": 0, "archived_files": 0}

    def _atomic_import(conn: sqlite3.Connection) -> None:
        if manifest_payload is not None:
            conn.execute(
                """
                INSERT INTO runtime_state (namespace, state_key, payload_json, updated_at, updated_epoch, pid)
                VALUES ('shards', 'shards_manifest', ?, ?, ?, ?)
                ON CONFLICT(namespace, state_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch;
                """,
                (json.dumps(manifest_payload, ensure_ascii=False, default=str), now_str, now_ep, os.getpid()),
            )

        for sid, records_map in shard_payloads.items():
            for r_key, r_entry in records_map.items():
                if isinstance(r_entry, dict) and "value" in r_entry:
                    ep = float(r_entry.get("timestamp") or now_ep)
                    wrapped = {"value": r_entry.get("value"), "timestamp": ep, "sync_state": "migrated_sqlite_wal"}
                else:
                    ep = now_ep
                    wrapped = {"value": r_entry, "timestamp": ep, "sync_state": "migrated_sqlite_wal"}
                raw = json.dumps(wrapped, ensure_ascii=False, default=str)
                rec_at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ep))
                conn.execute(
                    """
                    INSERT INTO memory_shards (shard_id, record_key, value_json, byte_size, sync_state, recorded_epoch, recorded_at)
                    VALUES (?, ?, ?, ?, 'migrated_sqlite_wal', ?, ?)
                    ON CONFLICT(shard_id, record_key) DO NOTHING;
                    """,
                    (sid, str(r_key), raw, len(raw.encode("utf-8")), ep, rec_at),
                )
                counts["memory_shard_records"] += 1

        for sid, doc in sip10_payloads.items():
            if sid == "Shard_0":
                raw0 = json.dumps(doc, ensure_ascii=False, default=str)
                conn.execute(
                    """
                    INSERT INTO sip10_shards (shard_id, record_key, value_json, data_only_quarantine, byte_size, recorded_epoch, recorded_at)
                    VALUES ('Shard_0', '__master_index__', ?, 0, ?, ?, ?)
                    ON CONFLICT(shard_id, record_key) DO UPDATE SET
                        value_json = excluded.value_json,
                        byte_size = excluded.byte_size,
                        recorded_epoch = excluded.recorded_epoch,
                        recorded_at = excluded.recorded_at;
                    """,
                    (raw0, len(raw0.encode("utf-8")), now_ep, now_str),
                )
                counts["sip10_records"] += 1
            else:
                header = {k: v for k, v in doc.items() if k != "records"}
                raw_h = json.dumps(header, ensure_ascii=False, default=str)
                conn.execute(
                    """
                    INSERT INTO sip10_shards (shard_id, record_key, value_json, data_only_quarantine, byte_size, recorded_epoch, recorded_at)
                    VALUES (?, '__meta__', ?, 0, ?, ?, ?)
                    ON CONFLICT(shard_id, record_key) DO NOTHING;
                    """,
                    (sid, raw_h, len(raw_h.encode("utf-8")), now_ep, now_str),
                )
                recs = doc.get("records")
                if isinstance(recs, dict):
                    for rk, rv in recs.items():
                        ep_s = float(rv.get("timestamp") or now_ep) if isinstance(rv, dict) else now_ep
                        q_flag = 1 if (isinstance(rv, dict) and rv.get("data_only_quarantine")) or sid in ("Shard_5", "Shard_9") else 0
                        raw_r = json.dumps(rv, ensure_ascii=False, default=str)
                        rec_at_s = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ep_s))
                        conn.execute(
                            """
                            INSERT INTO sip10_shards (shard_id, record_key, value_json, data_only_quarantine, byte_size, recorded_epoch, recorded_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(shard_id, record_key) DO NOTHING;
                            """,
                            (sid, str(rk), raw_r, q_flag, len(raw_r.encode("utf-8")), ep_s, rec_at_s),
                        )
                        counts["sip10_records"] += 1

        for reg_key, reg_val in registry_payloads.items():
            conn.execute(
                """
                INSERT INTO runtime_state (namespace, state_key, payload_json, updated_at, updated_epoch, pid)
                VALUES ('registry', ?, ?, ?, ?, ?)
                ON CONFLICT(namespace, state_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch;
                """,
                (reg_key, json.dumps(reg_val, ensure_ascii=False, default=str), now_str, now_ep, os.getpid()),
            )
            counts["registry_keys"] += 1

        receipt_preview = {
            "completed": True,
            "migrated_at": now_str,
            "sqlite_db_path": store.db_path,
            "archive_dir": archive_root if local_files_to_archive else "",
            "counts": counts,
        }
        conn.execute(
            """
            INSERT INTO runtime_state (namespace, state_key, payload_json, updated_at, updated_epoch, pid)
            VALUES ('migration', 'legacy_json_to_sqlite_v1', ?, ?, ?, ?)
            ON CONFLICT(namespace, state_key) DO UPDATE SET
                payload_json = excluded.payload_json,
                updated_at = excluded.updated_at,
                updated_epoch = excluded.updated_epoch;
            """,
            (json.dumps(receipt_preview, ensure_ascii=False), now_str, now_ep, os.getpid()),
        )

    retry_runner(_atomic_import, db_path=store.db_path, write=True)

    archived_paths: List[str] = []
    if local_files_to_archive:
        os.makedirs(archive_root, exist_ok=True)
        for src_fp, rel_sub in local_files_to_archive:
            if os.path.isfile(src_fp):
                dst_fp = os.path.join(archive_root, rel_sub)
                os.makedirs(os.path.dirname(dst_fp), exist_ok=True)
                shutil.move(src_fp, dst_fp)
                archived_paths.append(dst_fp)
        for reg_fn in ("learned_skills.json", "assimilated_tools.json", "scheduled_tasks.json", "dormant_learning_state.json", "persistent_memory.json"):
            src_r = os.path.join(app_dir, reg_fn)
            if os.path.isfile(src_r):
                dst_r = os.path.join(archive_root, "registries", reg_fn)
                os.makedirs(os.path.dirname(dst_r), exist_ok=True)
                shutil.copy2(src_r, dst_r)

    counts["archived_files"] = len(archived_paths)
    final_receipt = {
        "completed": True,
        "migrated_at": now_str,
        "sqlite_db_path": store.db_path,
        "archive_dir": archive_root if archived_paths else "",
        "archived_files": archived_paths,
        "counts": counts,
    }
    store.set_runtime_state("migration", "legacy_json_to_sqlite_v1", final_receipt)
    return final_receipt
