"""
Bud_Genius 2.0 — Dedicated 500 GB Google Drive Partition Resolver & Hard Quota Guardrail
Enforces:
- Primary Google Drive partition path resolution to <G..J>:\\My Drive\\Bud_Genius_500GB_Partition
  (auto-creating the partition folder structure if not yet present, with fallback to
  <G..J>:\\My Drive\\Bud_Genius_Memory_Shards only if partition creation is unavailable).
- Strict prohibition against placing live .db, .db-wal, or .db-shm files inside Google Drive
  (only verified self-contained snapshots under snapshots/ are permitted).
- Hard 500 GB (536,870,912,000 bytes) partition ceiling subdivided into 5 x 100 GB logical shard
  partitions (SHARD-01 .. SHARD-05, including reserved headroom for SQLite snapshots).
- Pre-flight recursive byte accounting + OS/Google One mount free-space verification (shutil.disk_usage)
  logged to the SQLite `storage_partition_telemetry` table before every Drive write/snapshot.
- Automatic pruning of oldest snapshots/archives when projected usage exceeds 475 GB (95% warning),
  and clean Hard-Rail Rule 4 (Honest Task Inability, 80.0% Safe Halt) write blocking when projected
  usage would breach 500 GB or physical Drive free space is insufficient.
"""

import json
import logging
import os
import shutil
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

_GUARD_LOGGER = logging.getLogger("bud_genius.storage_partition_guard")

GIB = 1024 ** 3
HARD_PARTITION_CEILING_BYTES: int = 500 * GIB          # 536,870,912,000 bytes (500 GiB exact)
WARNING_THRESHOLD_BYTES: int = 475 * GIB               # 510,027,366,400 bytes (95% warning threshold)
LOGICAL_SHARD_QUOTA_BYTES: int = 100 * GIB             # 107,374,182,400 bytes per logical shard (5 x 100 GB)
SNAPSHOT_RESERVED_HEADROOM_BYTES: int = 25 * GIB       # 25 GB reserved across partition for SQLite hot snapshots
DEFAULT_SNAPSHOT_RETENTION: int = 5

PARTITION_FOLDER_NAME = "Bud_Genius_500GB_Partition"
LEGACY_FALLBACK_FOLDER_NAME = "Bud_Genius_Memory_Shards"

LOGICAL_SHARD_PARTITIONS: Dict[str, Dict[str, Any]] = {
    "SHARD-01": {
        "name": "Core Identity & Context Anchor",
        "allocation_gb": 100,
        "quota_bytes": LOGICAL_SHARD_QUOTA_BYTES,
        "snapshot_headroom_gb": 5,
    },
    "SHARD-02": {
        "name": "Episodic Task & Directives",
        "allocation_gb": 100,
        "quota_bytes": LOGICAL_SHARD_QUOTA_BYTES,
        "snapshot_headroom_gb": 5,
    },
    "SHARD-03": {
        "name": "Knowledge Vectors & Telemetry",
        "allocation_gb": 100,
        "quota_bytes": LOGICAL_SHARD_QUOTA_BYTES,
        "snapshot_headroom_gb": 5,
    },
    "SHARD-04": {
        "name": "Local Filesystem & System Shard",
        "allocation_gb": 100,
        "quota_bytes": LOGICAL_SHARD_QUOTA_BYTES,
        "snapshot_headroom_gb": 5,
    },
    "SHARD-05": {
        "name": "Agentic Workspace & Execution Cache",
        "allocation_gb": 100,
        "quota_bytes": LOGICAL_SHARD_QUOTA_BYTES,
        "snapshot_headroom_gb": 5,
    },
}


class StoragePartitionQuotaError(PermissionError):
    """Raised when a Google Drive write is cleanly halted under Hard-Rail Rule 4 (500 GB ceiling or mount free space)."""

    def __init__(self, message: str, telemetry: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.telemetry = telemetry or {}


def is_google_drive_synced_path(path: str) -> bool:
    """Returns True if `path` resides on or inside a Google Drive mount or mirror folder."""
    if not path:
        return False
    norm = os.path.abspath(path).replace("/", "\\").lower()
    gdrive_tokens = (
        "\\my drive",
        "\\shared drives",
        "\\bud_genius_500gb_partition",
        "\\bud_genius_memory_shards",
        "\\googledrive\\",
    )
    if any(tok in norm for tok in gdrive_tokens):
        return True
    drive_letter = os.path.splitdrive(norm)[0].rstrip(":").upper()
    if drive_letter in ("G", "H", "I", "J") and os.path.isdir(f"{drive_letter}:\\My Drive"):
        return True
    return False


def assert_not_live_sqlite_in_gdrive(target_path: str) -> None:
    """Hard invariant: live .db, .db-wal, and .db-shm runtime files must NEVER live inside Google Drive."""
    if not target_path:
        return
    abs_target = os.path.abspath(target_path)
    norm = abs_target.replace("/", "\\")
    low = norm.rstrip("\\").lower()
    base = low.rsplit("\\", 1)[-1]
    if low.endswith(("-wal", "-shm", ".db-wal", ".db-shm")):
        if is_google_drive_synced_path(abs_target):
            raise PermissionError(
                f"[HARD-RAIL STORAGE INVARIANT] Live SQLite WAL/SHM file '{base}' is strictly prohibited inside Google Drive: {norm}"
            )
    if base == "bud_genius_state.db" and is_google_drive_synced_path(abs_target):
        raise PermissionError(
            f"[HARD-RAIL STORAGE INVARIANT] Live SQLite database 'bud_genius_state.db' must stay strictly local outside Google Drive: {norm}"
        )


def _read_configured_gdrive_partition_from_settings() -> str:
    try:
        appdata_override = (os.environ.get("BUD_APPDATA_DIR") or "").strip().strip("\"' ")
        if appdata_override:
            cfg_path = os.path.join(appdata_override, "settings.json")
        elif sys.platform.startswith("win"):
            base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
            cfg_path = os.path.join(base, "BudGenius", "settings.json")
        else:
            cfg_path = os.path.join(os.path.expanduser("~"), ".budgenius", "settings.json")
        if os.path.isfile(cfg_path):
            with open(cfg_path, "r", encoding="utf-8") as cf:
                doc = json.load(cf)
            if isinstance(doc, dict):
                return str(doc.get("gdrive_partition_dir") or "").strip().strip("\"' ")
    except Exception as exc:
        _GUARD_LOGGER.debug("settings.json gdrive_partition_dir probe skipped: %s", exc)
    return ""


def resolve_gdrive_partition_dir(create_if_missing: bool = True) -> Optional[str]:
    """Resolves the dedicated 500 GB (`536,870,912,000` bytes / `500.00 GiB`) Google Drive partition folder (`B-09`).

    Priority:
    1. Explicit `BUD_GDRIVE_PARTITION_DIR` environment variable override.
    2. `settings.json` -> `gdrive_partition_dir` (if configured).
    3. Auto-detected `<Drive>:\\My Drive\\Bud_Genius_500GB_Partition` across `G:`–`J:` (or `~/Google Drive/My Drive/...`).
    4. `<Drive>:\\Shared drives\\Bud_Genius_500GB_Partition` across `G:`–`J:` if pre-mounted.
    5. Fallback to `<Drive>:\\My Drive\\Bud_Genius_Memory_Shards` only if partition creation is unavailable.
    """
    for explicit_cand in (
        (os.environ.get("BUD_GDRIVE_PARTITION_DIR") or "").strip().strip("\"' "),
        _read_configured_gdrive_partition_from_settings(),
    ):
        if explicit_cand:
            norm_env = os.path.normpath(explicit_cand)
            if create_if_missing:
                try:
                    _initialize_partition_layout(norm_env)
                    return norm_env
                except OSError as init_err:
                    _GUARD_LOGGER.debug("Configured Drive partition '%s' unmounted/offline: %s", norm_env, init_err)
            if os.path.isdir(norm_env):
                return norm_env

    for letter in ("G", "H", "I", "J"):
        my_drive = f"{letter}:\\My Drive"
        if os.path.isdir(my_drive):
            part_dir = os.path.join(my_drive, PARTITION_FOLDER_NAME)
            if os.path.isdir(part_dir):
                if create_if_missing:
                    try:
                        _initialize_partition_layout(part_dir)
                    except OSError:
                        pass
                return part_dir
            if create_if_missing:
                try:
                    _initialize_partition_layout(part_dir)
                    return part_dir
                except OSError:
                    pass

        shared_part = f"{letter}:\\Shared drives\\{PARTITION_FOLDER_NAME}"
        if os.path.isdir(shared_part):
            return shared_part

        if os.path.isdir(my_drive):
            fallback_dir = os.path.join(my_drive, LEGACY_FALLBACK_FOLDER_NAME)
            if os.path.isdir(fallback_dir):
                return fallback_dir

    # Cross-platform Google Drive Desktop default mount locations (macOS / Linux / custom home mounts)
    for home_rel in (
        os.path.join(os.path.expanduser("~"), "Google Drive", "My Drive"),
        os.path.join(os.path.expanduser("~"), "GoogleDrive", "My Drive"),
    ):
        if os.path.isdir(home_rel):
            part_dir = os.path.join(home_rel, PARTITION_FOLDER_NAME)
            if os.path.isdir(part_dir):
                return part_dir
            if create_if_missing:
                try:
                    _initialize_partition_layout(part_dir)
                    return part_dir
                except OSError as home_err:
                    _GUARD_LOGGER.debug("Home Drive partition creation skipped at '%s': %s", part_dir, home_err)

    return None


def _initialize_partition_layout(partition_dir: str) -> None:
    """Ensures the 500 GB partition directory, snapshots/, and 5 x 100 GB logical shard directories exist."""
    os.makedirs(partition_dir, exist_ok=True)
    os.makedirs(os.path.join(partition_dir, "snapshots"), exist_ok=True)
    shards_root = os.path.join(partition_dir, "shards")
    os.makedirs(shards_root, exist_ok=True)
    for shard_id in LOGICAL_SHARD_PARTITIONS:
        os.makedirs(os.path.join(shards_root, shard_id), exist_ok=True)
    os.makedirs(os.path.join(partition_dir, "GoogleCloud_Continuity"), exist_ok=True)

    manifest_path = os.path.join(partition_dir, "partition_manifest.json")
    if not os.path.isfile(manifest_path):
        manifest = {
            "partition_name": PARTITION_FOLDER_NAME,
            "partition_path": partition_dir,
            "hard_ceiling_bytes": HARD_PARTITION_CEILING_BYTES,
            "hard_ceiling_gb": 500,
            "warning_threshold_bytes": WARNING_THRESHOLD_BYTES,
            "warning_threshold_gb": 475,
            "snapshot_reserved_headroom_bytes": SNAPSHOT_RESERVED_HEADROOM_BYTES,
            "snapshot_retention_count": DEFAULT_SNAPSHOT_RETENTION,
            "live_sqlite_excluded": True,
            "logical_shards": LOGICAL_SHARD_PARTITIONS,
            "initialized_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        tmp_p = manifest_path + ".tmp"
        with open(tmp_p, "w", encoding="utf-8") as mf:
            json.dump(manifest, mf, indent=2)
            mf.flush()
            try:
                os.fsync(mf.fileno())
            except OSError:
                pass
        os.replace(tmp_p, manifest_path)


def compute_partition_usage(partition_dir: str) -> Tuple[int, Dict[str, int]]:
    """Computes exact recursive byte usage inside `partition_dir` and breakdown across logical buckets."""
    breakdown: Dict[str, int] = {sid: 0 for sid in LOGICAL_SHARD_PARTITIONS}
    breakdown["snapshots"] = 0
    breakdown["other"] = 0
    total_bytes = 0

    if not partition_dir or not os.path.isdir(partition_dir):
        return 0, breakdown

    norm_root = os.path.abspath(partition_dir)
    for root, _, files in os.walk(norm_root):
        rel = os.path.relpath(root, norm_root).replace("\\", "/")
        bucket = "other"
        if rel == "snapshots" or rel.startswith("snapshots/"):
            bucket = "snapshots"
        elif rel.startswith("shards/"):
            parts = rel.split("/")
            if len(parts) >= 2 and parts[1] in LOGICAL_SHARD_PARTITIONS:
                bucket = parts[1]
        for fn in files:
            fp = os.path.join(root, fn)
            try:
                sz = os.path.getsize(fp)
            except OSError:
                sz = 0
            total_bytes += sz
            breakdown[bucket] = breakdown.get(bucket, 0) + sz

    return total_bytes, breakdown


class StoragePartitionGuard:
    """Enforces the 500 GB Google Drive partition ceiling, 5 x 100 GB logical shard quotas,
    95% (475 GB) automatic snapshot/archive pruning, OS mount free-space checks, and SQLite telemetry."""

    def __init__(self, telemetry_logger: Optional[Callable[[Dict[str, Any]], None]] = None) -> None:
        self._lock = threading.RLock()
        self._telemetry_logger = telemetry_logger

    def set_telemetry_logger(self, logger_fn: Callable[[Dict[str, Any]], None]) -> None:
        self._telemetry_logger = logger_fn

    def _emit_telemetry(self, record: Dict[str, Any]) -> None:
        if callable(self._telemetry_logger):
            try:
                self._telemetry_logger(record)
                return
            except Exception as cb_err:
                _GUARD_LOGGER.debug("Custom partition telemetry callback fallback: %s", cb_err)
        try:
            from .sqlite_state_store import SQLITE_STATE_STORE
            SQLITE_STATE_STORE.record_storage_telemetry(record)
        except Exception as sq_err:
            _GUARD_LOGGER.debug("SQLite storage_partition_telemetry write deferred: %s", sq_err)

    @staticmethod
    def prune_snapshots_and_archives(
        partition_dir: str,
        keep_snapshots: int = DEFAULT_SNAPSHOT_RETENTION,
        bytes_to_reclaim: int = 0,
    ) -> Tuple[int, int, List[str]]:
        """Prunes old snapshots beyond `keep_snapshots` (and down to minimum 1 snapshot if reclaiming
        space above the 475 GB warning threshold) plus any old `_preserved_versions` archives."""
        removed_count = 0
        reclaimed_bytes = 0
        removed_paths: List[str] = []

        if not partition_dir or not os.path.isdir(partition_dir):
            return 0, 0, []

        # 1. Prune legacy/preserved archive folders oldest-first when reclaiming space
        pres_dir = os.path.join(partition_dir, "_preserved_versions")
        if os.path.isdir(pres_dir):
            arch_files: List[Tuple[float, int, str]] = []
            for r, _, files in os.walk(pres_dir):
                for fn in files:
                    fp = os.path.join(r, fn)
                    try:
                        arch_files.append((os.path.getmtime(fp), os.path.getsize(fp), fp))
                    except OSError:
                        pass
            arch_files.sort(key=lambda x: x[0])
            for _, sz, fp in arch_files:
                if bytes_to_reclaim > 0 and reclaimed_bytes >= bytes_to_reclaim:
                    break
                try:
                    os.remove(fp)
                    removed_count += 1
                    reclaimed_bytes += sz
                    removed_paths.append(fp)
                except OSError:
                    pass

        # 2. Prune SQLite snapshots in snapshots/ (oldest first)
        snap_dir = os.path.join(partition_dir, "snapshots")
        if os.path.isdir(snap_dir):
            snaps: List[Tuple[float, str, int, str]] = []
            for fn in os.listdir(snap_dir):
                if fn.startswith("bud_genius_snapshot_") and fn.endswith(".db"):
                    fp = os.path.join(snap_dir, fn)
                    if os.path.isfile(fp):
                        try:
                            snaps.append((os.path.getmtime(fp), fn, os.path.getsize(fp), fp))
                        except OSError:
                            pass
            # Sort newest first by filename & mtime
            snaps.sort(key=lambda x: (x[1], x[0]), reverse=True)
            # Always prune beyond `keep_snapshots`
            min_keep = max(0, int(keep_snapshots))
            excess = snaps[min_keep:]
            for _, _, sz, fp in reversed(excess):
                try:
                    os.remove(fp)
                    removed_count += 1
                    reclaimed_bytes += sz
                    removed_paths.append(fp)
                except OSError:
                    pass

            # If still needing bytes reclaimed (warning threshold exceeded), prune older snapshots keeping at least 1 newest
            if bytes_to_reclaim > reclaimed_bytes and len(snaps) > 1:
                remaining = [s for s in snaps[:min_keep] if s[3] not in removed_paths]
                # Delete oldest among remaining, preserving index 0 (newest snapshot) when possible
                for _, _, sz, fp in reversed(remaining[1:]):
                    if reclaimed_bytes >= bytes_to_reclaim:
                        break
                    try:
                        os.remove(fp)
                        removed_count += 1
                        reclaimed_bytes += sz
                        removed_paths.append(fp)
                    except OSError:
                        pass

        return removed_count, reclaimed_bytes, removed_paths

    def preflight_check_and_enforce(
        self,
        projected_write_bytes: int,
        operation: str = "gdrive_write",
        partition_dir: Optional[str] = None,
        shard_id: Optional[str] = None,
        target_file_path: Optional[str] = None,
        simulated_current_usage_bytes: Optional[int] = None,
        simulated_drive_free_bytes: Optional[int] = None,
        raise_on_block: bool = False,
    ) -> Dict[str, Any]:
        """Executes mandatory 500 GB partition & physical mount pre-flight verification before any Drive write."""
        with self._lock:
            if target_file_path:
                assert_not_live_sqlite_in_gdrive(target_file_path)

            part_path = partition_dir or resolve_gdrive_partition_dir(create_if_missing=True)
            now_epoch = time.time()
            now_str = time.strftime("%Y-%m-%d %H:%M:%S")
            write_bytes = max(0, int(projected_write_bytes or 0))

            if not part_path or not os.path.isdir(part_path):
                rec = {
                    "recorded_at": now_str,
                    "recorded_epoch": now_epoch,
                    "partition_path": part_path or "UNMOUNTED",
                    "operation": operation,
                    "current_usage_bytes": 0,
                    "projected_write_bytes": write_bytes,
                    "projected_total_bytes": write_bytes,
                    "ceiling_bytes": HARD_PARTITION_CEILING_BYTES,
                    "ceiling_gib": round(HARD_PARTITION_CEILING_BYTES / GIB, 2),
                    "warning_bytes": WARNING_THRESHOLD_BYTES,
                    "warning_gib": round(WARNING_THRESHOLD_BYTES / GIB, 2),
                    "drive_free_bytes": 0,
                    "drive_total_bytes": 0,
                    "shard_breakdown": {},
                    "pruned_files_count": 0,
                    "pruned_bytes": 0,
                    "allowed": False,
                    "tier_fallback": 2,
                    "local_wal_preserved": True,
                    "weighted_credit": 80.0,
                    "status": "HARD_RAIL_RULE_4_DRIVE_UNMOUNTED",
                    "alert_message": (
                        "Google Drive 500.00 GiB (536,870,912,000 B) partition is offline/unmounted; "
                        "Drive write safely deferred under Tier-2 / Hard-Rail Rule 4 while local SQLite WAL state remains active."
                    ),
                }
                self._emit_telemetry(rec)
                if raise_on_block:
                    raise StoragePartitionQuotaError(rec["alert_message"], rec)
                return rec

            actual_usage, breakdown = compute_partition_usage(part_path)
            current_usage = int(simulated_current_usage_bytes) if simulated_current_usage_bytes is not None else actual_usage

            try:
                du = shutil.disk_usage(part_path)
                drive_total = int(du.total)
                drive_free = int(simulated_drive_free_bytes) if simulated_drive_free_bytes is not None else int(du.free)
            except OSError:
                drive_total = 0
                drive_free = int(simulated_drive_free_bytes) if simulated_drive_free_bytes is not None else 0

            pruned_count = 0
            pruned_bytes = 0
            projected_total = current_usage + write_bytes

            # Step 1: 95% Warning Threshold (475 GB) -> auto-prune oldest snapshots/archives first
            if projected_total > WARNING_THRESHOLD_BYTES:
                needed = projected_total - WARNING_THRESHOLD_BYTES
                p_cnt, p_bytes, _ = self.prune_snapshots_and_archives(
                    part_path,
                    keep_snapshots=DEFAULT_SNAPSHOT_RETENTION,
                    bytes_to_reclaim=max(1, needed),
                )
                pruned_count += p_cnt
                pruned_bytes += p_bytes
                if simulated_current_usage_bytes is not None:
                    current_usage = max(0, current_usage - p_bytes)
                else:
                    current_usage, breakdown = compute_partition_usage(part_path)
                projected_total = current_usage + write_bytes

            # Step 2: Check per-shard 100 GB logical quota if shard_id specified
            if shard_id and shard_id in LOGICAL_SHARD_PARTITIONS:
                shard_used = int(breakdown.get(shard_id, 0))
                if shard_used + write_bytes > LOGICAL_SHARD_QUOTA_BYTES:
                    alert = (
                        f"[HARD-RAIL RULE 4 STORAGE HALT] Logical shard {shard_id} projected usage "
                        f"({shard_used + write_bytes:,} B) exceeds 100 GB shard ceiling ({LOGICAL_SHARD_QUOTA_BYTES:,} B)."
                    )
                    rec = {
                        "recorded_at": now_str,
                        "recorded_epoch": now_epoch,
                        "partition_path": part_path,
                        "operation": operation,
                        "current_usage_bytes": current_usage,
                        "projected_write_bytes": write_bytes,
                        "projected_total_bytes": projected_total,
                        "ceiling_bytes": HARD_PARTITION_CEILING_BYTES,
                        "warning_bytes": WARNING_THRESHOLD_BYTES,
                        "drive_free_bytes": drive_free,
                        "drive_total_bytes": drive_total,
                        "shard_breakdown": breakdown,
                        "pruned_files_count": pruned_count,
                        "pruned_bytes": pruned_bytes,
                        "allowed": False,
                        "weighted_credit": 80.0,
                        "status": "HARD_RAIL_RULE_4_SHARD_QUOTA_EXCEEDED",
                        "alert_message": alert,
                    }
                    self._emit_telemetry(rec)
                    if raise_on_block:
                        raise StoragePartitionQuotaError(alert, rec)
                    return rec

            # Step 3: Check Hard 500 GB Partition Ceiling (536,870,912,000 bytes)
            if projected_total > HARD_PARTITION_CEILING_BYTES:
                alert = (
                    f"[HARD-RAIL RULE 4 HONEST TASK INABILITY — 500 GB PARTITION CEILING] "
                    f"Projected usage ({projected_total:,} bytes / {projected_total / GIB:.2f} GiB) exceeds hard "
                    f"500 GB ceiling ({HARD_PARTITION_CEILING_BYTES:,} bytes) after pruning {pruned_count} file(s) "
                    f"({pruned_bytes:,} bytes). Write blocked cleanly before transfer."
                )
                rec = {
                    "recorded_at": now_str,
                    "recorded_epoch": now_epoch,
                    "partition_path": part_path,
                    "operation": operation,
                    "current_usage_bytes": current_usage,
                    "projected_write_bytes": write_bytes,
                    "projected_total_bytes": projected_total,
                    "ceiling_bytes": HARD_PARTITION_CEILING_BYTES,
                    "warning_bytes": WARNING_THRESHOLD_BYTES,
                    "drive_free_bytes": drive_free,
                    "drive_total_bytes": drive_total,
                    "shard_breakdown": breakdown,
                    "pruned_files_count": pruned_count,
                    "pruned_bytes": pruned_bytes,
                    "allowed": False,
                    "weighted_credit": 80.0,
                    "status": "HARD_RAIL_RULE_4_PARTITION_CEILING_HALT",
                    "alert_message": alert,
                }
                self._emit_telemetry(rec)
                if raise_on_block:
                    raise StoragePartitionQuotaError(alert, rec)
                return rec

            # Step 4: Check Physical OS / Google One Mount Free Space
            if write_bytes > drive_free:
                alert = (
                    f"[HARD-RAIL RULE 4 HONEST TASK INABILITY — INSUFFICIENT DRIVE FREE SPACE] "
                    f"Write requires {write_bytes:,} bytes ({write_bytes / GIB:.2f} GiB), but underlying Google Drive "
                    f"mount '{part_path}' reports only {drive_free:,} bytes ({drive_free / GIB:.2f} GiB) free. "
                    f"Write blocked cleanly before transfer."
                )
                rec = {
                    "recorded_at": now_str,
                    "recorded_epoch": now_epoch,
                    "partition_path": part_path,
                    "operation": operation,
                    "current_usage_bytes": current_usage,
                    "projected_write_bytes": write_bytes,
                    "projected_total_bytes": projected_total,
                    "ceiling_bytes": HARD_PARTITION_CEILING_BYTES,
                    "warning_bytes": WARNING_THRESHOLD_BYTES,
                    "drive_free_bytes": drive_free,
                    "drive_total_bytes": drive_total,
                    "shard_breakdown": breakdown,
                    "pruned_files_count": pruned_count,
                    "pruned_bytes": pruned_bytes,
                    "allowed": False,
                    "weighted_credit": 80.0,
                    "status": "HARD_RAIL_RULE_4_INSUFFICIENT_MOUNT_SPACE",
                    "alert_message": alert,
                }
                self._emit_telemetry(rec)
                if raise_on_block:
                    raise StoragePartitionQuotaError(alert, rec)
                return rec

            status_lbl = "ALLOWED_AFTER_AUTO_PRUNE" if pruned_count > 0 else (
                "ALLOWED_WARNING_BAND" if projected_total > WARNING_THRESHOLD_BYTES else "ALLOWED_NOMINAL"
            )
            rec = {
                "recorded_at": now_str,
                "recorded_epoch": now_epoch,
                "partition_path": part_path,
                "operation": operation,
                "current_usage_bytes": current_usage,
                "projected_write_bytes": write_bytes,
                "projected_total_bytes": projected_total,
                "ceiling_bytes": HARD_PARTITION_CEILING_BYTES,
                "warning_bytes": WARNING_THRESHOLD_BYTES,
                "drive_free_bytes": drive_free,
                "drive_total_bytes": drive_total,
                "shard_breakdown": breakdown,
                "pruned_files_count": pruned_count,
                "pruned_bytes": pruned_bytes,
                "allowed": True,
                "weighted_credit": 100.0,
                "status": status_lbl,
                "alert_message": f"Auto-pruned {pruned_count} old snapshot/archive file(s) ({pruned_bytes:,} B)." if pruned_count else "",
            }
            self._emit_telemetry(rec)
            return rec

    def get_partition_status_summary(self, partition_dir: Optional[str] = None) -> Dict[str, Any]:
        part_path = partition_dir if partition_dir is not None else resolve_gdrive_partition_dir(create_if_missing=True)
        if not part_path or not os.path.isdir(part_path):
            return {
                "mounted": False,
                "partition_path": None,
                "tier_fallback": 2,
                "local_wal_preserved": True,
                "status": "HARD_RAIL_RULE_4_DRIVE_UNMOUNTED",
                "ceiling_bytes": HARD_PARTITION_CEILING_BYTES,
                "ceiling_gib": round(HARD_PARTITION_CEILING_BYTES / GIB, 2),
                "warning_bytes": WARNING_THRESHOLD_BYTES,
                "warning_gib": round(WARNING_THRESHOLD_BYTES / GIB, 2),
                "current_usage_bytes": 0,
                "current_usage_gib": 0.0,
                "drive_free_bytes": 0,
                "drive_total_bytes": 0,
                "shard_breakdown": {},
            }
        used, breakdown = compute_partition_usage(part_path)
        try:
            du = shutil.disk_usage(part_path)
            free_b, total_b = int(du.free), int(du.total)
        except OSError:
            free_b, total_b = 0, 0
        return {
            "mounted": True,
            "partition_path": part_path,
            "ceiling_bytes": HARD_PARTITION_CEILING_BYTES,
            "ceiling_gib": round(HARD_PARTITION_CEILING_BYTES / GIB, 2),
            "warning_bytes": WARNING_THRESHOLD_BYTES,
            "warning_gib": round(WARNING_THRESHOLD_BYTES / GIB, 2),
            "current_usage_bytes": used,
            "current_usage_gib": round(used / GIB, 4),
            "usage_pct_of_500gb": round(100.0 * used / HARD_PARTITION_CEILING_BYTES, 4),
            "drive_free_bytes": free_b,
            "drive_total_bytes": total_b,
            "shard_breakdown": breakdown,
            "logical_shards": LOGICAL_SHARD_PARTITIONS,
        }


STORAGE_PARTITION_GUARD = StoragePartitionGuard()
