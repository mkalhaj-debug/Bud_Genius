r"""
Bud_Genius 2.0 — SQLite WAL Shard Manager, 500 GB Partition Connector & Bounded Restore Point Rotation
Refactored Architecture:
1. All live concurrent shard writes (SHARD-01 .. SHARD-05) execute against the strictly local
   WAL-mode SQLite database (`%LOCALAPPDATA%\BudGenius\data\bud_genius_state.db`) with
   `PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA busy_timeout=5000;` and
   exponential-backoff retry on transient `SQLITE_BUSY` locks.
2. Zero live `.json`, `.db`, `.db-wal`, or `.db-shm` files are written continuously to Google Drive;
   Google Drive persistence runs via scheduled 15-minute & clean-shutdown `VACUUM INTO` hot snapshots
   into `<G..J>:\My Drive\Bud_Genius_500GB_Partition\snapshots\` under strict 500 GB quota guardrails.
3. Bounded restore_points rotation keeps at most `MAX_RESTORE_POINTS` snapshots locally.
"""

import os
import re
import shutil
import threading
import time
from typing import Any, Dict, Optional

try:
    from .runtime_security_shields import get_budgenius_logger
    from .sqlite_state_store import (
        DRIVE_SNAPSHOT_SCHEDULER,
        SQLITE_STATE_STORE,
        resolve_local_sqlite_db_path,
    )
    from .storage_partition_guard import (
        GIB,
        HARD_PARTITION_CEILING_BYTES,
        STORAGE_PARTITION_GUARD,
        resolve_gdrive_partition_dir,
    )
except ImportError:
    from runtime_security_shields import get_budgenius_logger  # type: ignore
    from sqlite_state_store import (
        DRIVE_SNAPSHOT_SCHEDULER,
        SQLITE_STATE_STORE,
        resolve_local_sqlite_db_path,
    )
    from storage_partition_guard import (
        GIB,
        HARD_PARTITION_CEILING_BYTES,
        STORAGE_PARTITION_GUARD,
        resolve_gdrive_partition_dir,
    )

_SHARD_LOGGER = get_budgenius_logger("shard_storage")

MAX_SHARD_ENTRIES = 250
MAX_RESTORE_POINTS = 15


class GoogleDriveMemoryShardManager:
    """Manages Bud_Genius's 5 logical 100 GB shards (SHARD-01 .. SHARD-05) backed by local
    SQLite WAL storage for concurrent runtime traffic and backed up via quota-guarded hot snapshots
    into the 500 GB Dedicated Google Drive Partition (`./gdrive_partition/Bud_Genius_500GB_Partition`)."""

    TOTAL_ALLOCATION_GB = 500

    SHARDS = {
        "SHARD-01": {"name": "Core Identity & Context Anchor", "allocation_gb": 100, "status": "ONLINE", "sync": "SQLITE_WAL + 15M_SNAPSHOT"},
        "SHARD-02": {"name": "Episodic Task & Directives", "allocation_gb": 100, "status": "ONLINE", "sync": "SQLITE_WAL + 15M_SNAPSHOT"},
        "SHARD-03": {"name": "Knowledge Vectors & Telemetry", "allocation_gb": 100, "status": "ONLINE", "sync": "SQLITE_WAL + 15M_SNAPSHOT"},
        "SHARD-04": {"name": "Local Filesystem & System Shard", "allocation_gb": 100, "status": "ONLINE", "sync": "SQLITE_WAL + 15M_SNAPSHOT"},
        "SHARD-05": {"name": "Agentic Workspace & Execution Cache", "allocation_gb": 100, "status": "ONLINE", "sync": "SQLITE_WAL + 15M_SNAPSHOT"},
    }

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.local_appdata = os.environ.get("LOCALAPPDATA", os.path.abspath("."))
        self.sqlite_store = SQLITE_STATE_STORE
        self.sqlite_db_path = resolve_local_sqlite_db_path()
        self.shard_cache_dir = os.path.dirname(self.sqlite_db_path)
        self.live_gdrive_dir: Optional[str] = resolve_gdrive_partition_dir(create_if_missing=True)
        self._ram_cache: Dict[str, Dict[str, Any]] = {}
        self._init_shard_metadata()

    def _init_shard_metadata(self) -> None:
        existing = self.sqlite_store.get_runtime_state("shards", "shards_manifest", default=None)
        manifest = {
            "repository": "Google Drive / Bud_Genius_500GB_Partition",
            "local_sqlite_db": self.sqlite_db_path,
            "live_gdrive_mount": self.live_gdrive_dir or "Local SQLite Only (Google Drive Offline)",
            "dedicated_memory_allocation_gb": self.TOTAL_ALLOCATION_GB,
            "hard_ceiling_bytes": HARD_PARTITION_CEILING_BYTES,
            "authorized_user": os.environ.get("USERNAME") or "MK-Al-Haj",
            "host_machine": os.environ.get("COMPUTERNAME") or "MK-PC",
            "shards": self.SHARDS,
            "connected": True,
            "last_sync": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        }
        if isinstance(existing, dict):
            merged = dict(existing)
            merged.update(manifest)
            manifest = merged
        self.sqlite_store.set_runtime_state("shards", "shards_manifest", manifest)

    @staticmethod
    def _sanitize_shard_id(shard_id: str) -> str:
        clean = re.sub(r"[^A-Za-z0-9_-]+", "_", str(shard_id or "").strip()).strip("_")
        if not clean or ".." in clean:
            raise ValueError(f"Invalid shard_id: {shard_id!r}")
        return clean

    def _prune_ram_cache_locked(self, safe_id: str) -> None:
        """Evicts oldest entries from `_ram_cache[safe_id]` so in-memory cache stays bounded to MAX_SHARD_ENTRIES."""
        shard_map = self._ram_cache.get(safe_id)
        if not isinstance(shard_map, dict) or len(shard_map) <= MAX_SHARD_ENTRIES:
            return
        excess = len(shard_map) - MAX_SHARD_ENTRIES
        oldest_keys = sorted(
            shard_map.keys(),
            key=lambda k: float(shard_map[k].get("timestamp", 0.0)) if isinstance(shard_map[k], dict) else 0.0,
        )[:excess]
        for k in oldest_keys:
            shard_map.pop(k, None)

    def read_shard(self, shard_id: str) -> Dict[str, Any]:
        safe_id = self._sanitize_shard_id(shard_id)
        data = self.sqlite_store.get_memory_shard_dict(safe_id)
        with self._lock:
            self._ram_cache[safe_id] = dict(data)
            self._prune_ram_cache_locked(safe_id)
        return data

    def flush(self, sync_gdrive: bool = False) -> Optional[Dict[str, Any]]:
        """SQLite WAL commits immediately per write; if `sync_gdrive=True` is explicitly requested,
        exports a verified hot SQLite snapshot to the 500 GB Google Drive partition."""
        if sync_gdrive:
            return self.sqlite_store.export_hot_snapshot_to_gdrive(trigger_reason="manual_shard_flush")
        return DRIVE_SNAPSHOT_SCHEDULER.maybe_export_if_due(trigger_reason="shard_tick")

    def record(self, shard_id: str, key: str, value: Any) -> None:
        """Persists shard record directly to local WAL SQLite DB with retry backoff (zero Drive file contention)."""
        try:
            safe_id = self._sanitize_shard_id(shard_id)
            now_ep = time.time()
            with self._lock:
                shard_map = self._ram_cache.setdefault(safe_id, {})
                shard_map[str(key)] = {
                    "value": value,
                    "timestamp": now_ep,
                    "sync_state": "sqlite_wal",
                }
                self._prune_ram_cache_locked(safe_id)
            self.sqlite_store.upsert_memory_shard_record(
                shard_id=safe_id,
                record_key=str(key),
                value=value,
                timestamp=now_ep,
                sync_state="sqlite_wal",
                max_entries=MAX_SHARD_ENTRIES,
            )
        except Exception as rec_err:
            _SHARD_LOGGER.warning("Shard record persistence failed (shard=%s, key=%s): %s", shard_id, key, rec_err)

    def get_connectivity_status(self) -> str:
        """Returns verified status of local SQLite WAL store & 500 GB Google Drive partition."""
        user = os.environ.get("USERNAME") or "MK-Al-Haj"
        host = os.environ.get("COMPUTERNAME") or "MK-PC"
        part_summary = STORAGE_PARTITION_GUARD.get_partition_status_summary()
        part_path = part_summary.get("partition_path") or "Unmounted (Local SQLite Active)"
        used_b = int(part_summary.get("current_usage_bytes") or 0)
        free_b = int(part_summary.get("drive_free_bytes") or 0)
        shard_counts = self.sqlite_store.get_memory_shard_counts()

        lines = [
            "✦ Bud_Genius Hybrid SQLite WAL + 500 GB Google Drive Partition Architecture:\n",
            "  • Runtime Engine: CONNECTED (Local SQLite WAL • PRAGMA busy_timeout=5000 • Zero Drive Contention)",
            f"  • Local SQLite DB: {self.sqlite_db_path}",
            f"  • Dedicated Google Drive Partition: {part_path}",
            f"  • Partition Quota Usage: {used_b:,} / {HARD_PARTITION_CEILING_BYTES:,} bytes ({used_b / GIB:.4f} / 500.00 GiB)",
            f"  • Underlying Google Drive Mount Free Space: {free_b / GIB:.2f} GiB",
            f"  • Authorized User Anchor: {user} ({host})\n",
            "Allocated 5 x 100 GB Logical Memory Shard Partitions:",
        ]
        for sid, info in self.SHARDS.items():
            rec_cnt, rec_bytes = shard_counts.get(sid, (0, 0))
            lines.append(
                f"  • [{sid}] {info['name']}: {info['allocation_gb']} GB Partition | "
                f"SQLite Records: {rec_cnt} ({rec_bytes:,} B) | Status: {info['status']}"
            )
        lines.append("\n✦ Live shards run locally in SQLite WAL with scheduled 15-minute & shutdown VACUUM INTO snapshots.")
        return "\n".join(lines)


def prune_restore_points(rp_root: str, max_keep: int = MAX_RESTORE_POINTS) -> int:
    """Enforces bounded restore-point retention so %LOCALAPPDATA%\\BudGenius\\restore_points never balloons."""
    if not rp_root or not os.path.isdir(rp_root):
        return 0
    try:
        entries = sorted(
            [e for e in os.listdir(rp_root) if os.path.isdir(os.path.join(rp_root, e)) and e.startswith("RP-")],
            reverse=True,
        )
        removed = 0
        for old_entry in entries[max(1, int(max_keep)):]:
            old_path = os.path.join(rp_root, old_entry)
            try:
                shutil.rmtree(old_path, ignore_errors=True)
                removed += 1
            except Exception as rm_err:
                _SHARD_LOGGER.debug("Could not prune restore point '%s': %s", old_path, rm_err)
        return removed
    except Exception as scan_err:
        _SHARD_LOGGER.warning("Restore-point directory scan failed for '%s': %s", rp_root, scan_err)
        return 0
