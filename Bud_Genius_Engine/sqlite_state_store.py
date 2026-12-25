"""
Bud_Genius 2.0 — Local WAL-Mode SQLite Shared State, Shard Repository & Hot Snapshot Engine
Implements:
1. Strictly local SQLite placement at %LOCALAPPDATA%\\BudGenius\\data\\bud_genius_state.db
   (verified outside all Google Drive sync folders; zero live .db/.db-wal/.db-shm on Drive).
2. Mandatory multi-process concurrency settings on every connection:
   - PRAGMA journal_mode=WAL;
   - PRAGMA synchronous=NORMAL;
   - PRAGMA busy_timeout=5000;
   coupled with exponential-backoff + jitter retry logic on transient SQLITE_BUSY locks.
3. Consolidated indexed SQLite tables for `runtime_state`, `memory_shards` (SHARD-01..05),
   `sip10_shards` (Shard_0..Shard_9), `comms_events`, `storage_partition_telemetry`, and `drive_snapshots`.
4. Automatic one-time atomic JSON-to-SQLite migration on first startup, archiving legacy JSON
   files into `%LOCALAPPDATA%\\BudGenius\\legacy_json_backup\\<YYYYMMDD_HHMMSS>\\`.
5. Safe hot Google Drive snapshot scheduler (every 15 minutes + clean shutdown hook) using
   SQLite `VACUUM INTO` (with `sqlite3.Connection.backup()` fallback) to local staging,
   `PRAGMA integrity_check;`, 500 GB partition pre-flight verification, atomic move into
   `<Drive>:\\My Drive\\Bud_Genius_500GB_Partition\\snapshots\\`, and 5-snapshot retention.
"""

import atexit
import hashlib
import json
import os
import random
import shutil
import sqlite3
import tempfile
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from .storage_partition_guard import (
        DEFAULT_SNAPSHOT_RETENTION,
        STORAGE_PARTITION_GUARD,
        assert_not_live_sqlite_in_gdrive,
        is_google_drive_synced_path,
        resolve_gdrive_partition_dir,
    )
except ImportError:
    from storage_partition_guard import (
        DEFAULT_SNAPSHOT_RETENTION,
        STORAGE_PARTITION_GUARD,
        assert_not_live_sqlite_in_gdrive,
        is_google_drive_synced_path,
        resolve_gdrive_partition_dir,
    )

try:
    from ._sqlite_migration_helpers import (
        _merge_legacy_dicts,
        _safe_read_json_file,
        execute_legacy_json_to_sqlite_migration,
    )
    from ._sqlite_ledger_helpers import _SQLiteLedgerAndSnapshotMixin
except ImportError:
    from _sqlite_migration_helpers import (
        _merge_legacy_dicts,
        _safe_read_json_file,
        execute_legacy_json_to_sqlite_migration,
    )
    from _sqlite_ledger_helpers import _SQLiteLedgerAndSnapshotMixin

try:
    from .runtime_security_shields import get_budgenius_logger as _get_bg_logger
except ImportError:
    try:
        from runtime_security_shields import get_budgenius_logger as _get_bg_logger
    except ImportError:
        import logging as _logging

        def _get_bg_logger(name: str):
            return _logging.getLogger(f"budgenius.{name}")

_SQLITE_LOGGER = _get_bg_logger("sqlite_state_store")

SNAPSHOT_INTERVAL_SECONDS = 900.0  # 15 minutes
SNAPSHOT_EXPORT_LEASE_SECONDS = 120.0  # Atomic cross-process export lease expiry
DEFAULT_TELEMETRY_ROW_RETENTION = 2000
DEFAULT_DRIVE_SNAPSHOT_ROW_RETENTION = 2000


def _read_workspace_sqlite_setting() -> str:
    """Optional `sqlite_db_path` override from workspace `settings.json` (`B-09` path decoupling)."""
    ws_override = (os.environ.get("BUD_WORKSPACE_ROOT") or "").strip().strip("\"' ")
    ws_root = os.path.abspath(ws_override) if ws_override else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg_path = os.path.join(ws_root, "settings.json")
    if not os.path.isfile(cfg_path):
        return ""
    try:
        with open(cfg_path, "r", encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            val = data.get("sqlite_db_path")
            if isinstance(val, str) and val.strip():
                return val.strip().strip("\"' ")
    except Exception as exc:
        _SQLITE_LOGGER.debug("settings.json sqlite_db_path lookup skipped: %s", exc)
    return ""


def resolve_local_appdata_bud_dir() -> str:
    env_appdata = (os.environ.get("BUD_APPDATA_DIR") or "").strip().strip("\"' ")
    if env_appdata:
        bud_dir = os.path.abspath(os.path.expanduser(env_appdata))
    else:
        local_base = os.environ.get("LOCALAPPDATA")
        if local_base:
            base = local_base
        elif os.name == "nt":
            base = os.path.join(os.path.expanduser("~"), "AppData", "Local")
        else:
            base = os.path.join(os.path.expanduser("~"), ".local", "share")
        bud_dir = os.path.join(base, "BudGenius")
    os.makedirs(bud_dir, exist_ok=True)
    return bud_dir


def resolve_local_sqlite_db_path() -> str:
    """Returns the canonical strictly-local SQLite DB path (`%LOCALAPPDATA%\\BudGenius\\data\\bud_genius_state.db` or configured local override)."""
    override = (os.environ.get("BUD_SQLITE_DB_PATH") or "").strip().strip("\"' ")
    if not override:
        override = _read_workspace_sqlite_setting()
    if override:
        db_path = os.path.abspath(os.path.expanduser(override))
    else:
        db_path = os.path.join(resolve_local_appdata_bud_dir(), "data", "bud_genius_state.db")

    if is_google_drive_synced_path(db_path):
        raise PermissionError(
            f"[HARD-RAIL SQLITE PLACEMENT BLOCK] Live SQLite database must reside on a strictly local, "
            f"non-synced disk path outside Google Drive (got: {db_path})."
        )
    assert_not_live_sqlite_in_gdrive(db_path)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    return db_path


_THREAD_LOCAL_SQLITE = threading.local()
_CACHED_CONNS_LOCK = threading.Lock()
_ALL_CACHED_CONNECTIONS: Dict[int, Tuple[str, sqlite3.Connection]] = {}


class _ThreadSQLiteBucket:
    """Per-thread WAL connection holder that closes its connections immediately upon thread exit."""

    def __init__(self) -> None:
        self.by_path: Dict[str, sqlite3.Connection] = {}

    def close_matching(self, target_key: Optional[str] = None) -> int:
        closed = 0
        for k in list(self.by_path.keys()):
            if target_key is None or k == target_key:
                conn = self.by_path.pop(k, None)
                if conn is not None:
                    with _CACHED_CONNS_LOCK:
                        _ALL_CACHED_CONNECTIONS.pop(id(conn), None)
                    try:
                        conn.close()
                    except Exception:
                        pass
                    closed += 1
        return closed

    def __del__(self) -> None:
        try:
            self.close_matching()
        except Exception:
            pass


def _normalize_sqlite_cache_key(db_path: str) -> str:
    return os.path.normcase(os.path.realpath(os.path.abspath(db_path)))


def _is_ephemeral_temp_db_path(norm_path: str) -> bool:
    if os.environ.get("BUD_SQLITE_CACHE_TEMP_CONNECTIONS", "").strip() == "1":
        return False
    try:
        temp_root = os.path.normcase(os.path.realpath(os.path.abspath(tempfile.gettempdir())))
        return os.path.commonpath([temp_root, norm_path]) == temp_root
    except ValueError:
        return False


def connect_sqlite_wal(db_path: Optional[str] = None, timeout: float = 10.0) -> sqlite3.Connection:
    """Opens a SQLite connection configured with WAL mode, NORMAL sync, and 5000ms busy_timeout."""
    target = os.path.abspath(db_path) if db_path else resolve_local_sqlite_db_path()
    if is_google_drive_synced_path(target):
        raise PermissionError(f"Refusing to open live SQLite connection inside Google Drive path: {target}")
    os.makedirs(os.path.dirname(target), exist_ok=True)

    conn = sqlite3.connect(target, timeout=max(5.0, float(timeout)), isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000;")
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def _get_or_create_thread_wal_connection(target: str, timeout: float = 10.0) -> sqlite3.Connection:
    """Returns a live thread-local WAL connection for `target`, reconnecting automatically if closed."""
    norm_key = _normalize_sqlite_cache_key(target)
    bucket: Optional[_ThreadSQLiteBucket] = getattr(_THREAD_LOCAL_SQLITE, "bucket", None)
    if bucket is None:
        bucket = _ThreadSQLiteBucket()
        _THREAD_LOCAL_SQLITE.bucket = bucket

    conn = bucket.by_path.get(norm_key)
    if conn is not None:
        try:
            if not os.path.isfile(target):
                raise sqlite3.OperationalError("Backing SQLite file missing; recreating connection.")
            conn.execute("SELECT 1;")
            return conn
        except (sqlite3.ProgrammingError, sqlite3.OperationalError):
            bucket.by_path.pop(norm_key, None)
            with _CACHED_CONNS_LOCK:
                _ALL_CACHED_CONNECTIONS.pop(id(conn), None)
            try:
                conn.close()
            except Exception:
                pass

    fresh = connect_sqlite_wal(db_path=target, timeout=timeout)
    prev = bucket.by_path.pop(norm_key, None)
    if prev is not None:
        with _CACHED_CONNS_LOCK:
            _ALL_CACHED_CONNECTIONS.pop(id(prev), None)
        try:
            prev.close()
        except Exception:
            pass
    bucket.by_path[norm_key] = fresh
    with _CACHED_CONNS_LOCK:
        _ALL_CACHED_CONNECTIONS[id(fresh)] = (norm_key, fresh)
    return fresh


def close_thread_connections(db_path: Optional[str] = None, *, all_threads: bool = False) -> int:
    """Closes cached thread-local WAL connections (for the current thread or `all_threads`) cleanly."""
    target_key = _normalize_sqlite_cache_key(db_path) if db_path else None
    closed_count = 0

    bucket: Optional[_ThreadSQLiteBucket] = getattr(_THREAD_LOCAL_SQLITE, "bucket", None)
    if bucket is not None:
        closed_count += bucket.close_matching(target_key)

    if all_threads:
        with _CACHED_CONNS_LOCK:
            matching_ids = [
                cid for cid, (p_key, _c) in _ALL_CACHED_CONNECTIONS.items()
                if target_key is None or p_key == target_key
            ]
            to_close = [_ALL_CACHED_CONNECTIONS.pop(cid)[1] for cid in matching_ids]
        for c in to_close:
            try:
                c.close()
            except Exception:
                pass
            closed_count += 1

    return closed_count


atexit.register(lambda: close_thread_connections(all_threads=True))


def run_with_sqlite_retry(
    fn: Callable[[sqlite3.Connection], Any],
    db_path: Optional[str] = None,
    max_retries: int = 8,
    write: bool = False,
    *,
    reuse_connection: Optional[bool] = None,
) -> Any:
    """Executes `fn(conn)` with thread-local WAL connection reuse, automatic transaction framing,
    and exponential-backoff retry on SQLITE_BUSY."""
    target = os.path.abspath(db_path) if db_path else resolve_local_sqlite_db_path()
    norm_target = _normalize_sqlite_cache_key(target)
    use_cache = (not _is_ephemeral_temp_db_path(norm_target)) if reuse_connection is None else bool(reuse_connection)

    last_exc: Optional[Exception] = None
    for attempt in range(max(1, int(max_retries))):
        conn: Optional[sqlite3.Connection] = None
        try:
            conn = _get_or_create_thread_wal_connection(target) if use_cache else connect_sqlite_wal(db_path=target)
            if write:
                conn.execute("BEGIN IMMEDIATE;")
            try:
                result = fn(conn)
                if write and conn.in_transaction:
                    conn.execute("COMMIT;")
                return result
            except Exception:
                if conn.in_transaction:
                    try:
                        conn.execute("ROLLBACK;")
                    except sqlite3.Error:
                        pass
                raise
        except sqlite3.OperationalError as exc:
            last_exc = exc
            msg = str(exc).lower()
            if ("locked" in msg or "busy" in msg) and attempt < max_retries - 1:
                sleep_s = min(1.5, (0.02 * (2 ** attempt)) + random.uniform(0.002, 0.02))
                time.sleep(sleep_s)
                continue
            raise
        finally:
            if not use_cache and conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    if last_exc is not None:
        raise last_exc
    return None


class SQLiteStateStore(_SQLiteLedgerAndSnapshotMixin):
    """Unified multi-process SQLite WAL repository for Bud_Genius runtime state, SHARD-01..05,
    SIP-10 Shard_0..Shard_9, comms events, and 500 GB Google Drive partition telemetry."""

    SCHEMA_SQL = """
    CREATE TABLE IF NOT EXISTS runtime_state (
        namespace TEXT NOT NULL,
        state_key TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        updated_epoch REAL NOT NULL,
        pid INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (namespace, state_key)
    );
    CREATE INDEX IF NOT EXISTS idx_runtime_state_ns_epoch
        ON runtime_state(namespace, updated_epoch DESC);

    CREATE TABLE IF NOT EXISTS memory_shards (
        shard_id TEXT NOT NULL,
        record_key TEXT NOT NULL,
        value_json TEXT NOT NULL,
        byte_size INTEGER NOT NULL DEFAULT 0,
        sync_state TEXT NOT NULL DEFAULT 'sqlite_wal',
        recorded_epoch REAL NOT NULL,
        recorded_at TEXT NOT NULL,
        PRIMARY KEY (shard_id, record_key)
    );
    CREATE INDEX IF NOT EXISTS idx_memory_shards_shard_epoch
        ON memory_shards(shard_id, recorded_epoch DESC);

    CREATE TABLE IF NOT EXISTS sip10_shards (
        shard_id TEXT NOT NULL,
        record_key TEXT NOT NULL,
        value_json TEXT NOT NULL,
        data_only_quarantine INTEGER NOT NULL DEFAULT 0,
        byte_size INTEGER NOT NULL DEFAULT 0,
        recorded_epoch REAL NOT NULL,
        recorded_at TEXT NOT NULL,
        PRIMARY KEY (shard_id, record_key)
    );
    CREATE INDEX IF NOT EXISTS idx_sip10_shards_shard_epoch
        ON sip10_shards(shard_id, recorded_epoch DESC);

    CREATE TABLE IF NOT EXISTS comms_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT NOT NULL,
        message TEXT NOT NULL,
        created_at TEXT NOT NULL,
        created_epoch REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_comms_events_epoch
        ON comms_events(created_epoch DESC);

    CREATE TABLE IF NOT EXISTS storage_partition_telemetry (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        recorded_at TEXT NOT NULL,
        recorded_epoch REAL NOT NULL,
        partition_path TEXT NOT NULL,
        operation TEXT NOT NULL,
        current_usage_bytes INTEGER NOT NULL,
        projected_write_bytes INTEGER NOT NULL,
        projected_total_bytes INTEGER NOT NULL,
        ceiling_bytes INTEGER NOT NULL,
        warning_bytes INTEGER NOT NULL,
        drive_free_bytes INTEGER NOT NULL,
        drive_total_bytes INTEGER NOT NULL,
        shard_breakdown_json TEXT NOT NULL,
        pruned_files_count INTEGER NOT NULL DEFAULT 0,
        pruned_bytes INTEGER NOT NULL DEFAULT 0,
        allowed INTEGER NOT NULL,
        status TEXT NOT NULL,
        alert_message TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX IF NOT EXISTS idx_storage_telemetry_epoch
        ON storage_partition_telemetry(recorded_epoch DESC);

    CREATE TABLE IF NOT EXISTS drive_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        snapshot_filename TEXT NOT NULL UNIQUE,
        snapshot_path TEXT NOT NULL,
        byte_size INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        integrity_check TEXT NOT NULL,
        created_at TEXT NOT NULL,
        created_epoch REAL NOT NULL,
        trigger_reason TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_drive_snapshots_epoch
        ON drive_snapshots(created_epoch DESC);

    CREATE TABLE IF NOT EXISTS adk_sessions (
        app_name TEXT NOT NULL,
        user_id TEXT NOT NULL,
        session_id TEXT NOT NULL,
        state_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        updated_epoch REAL NOT NULL,
        PRIMARY KEY (app_name, user_id, session_id)
    );
    CREATE INDEX IF NOT EXISTS idx_adk_sessions_updated
        ON adk_sessions(app_name, user_id, updated_epoch DESC);

    CREATE TABLE IF NOT EXISTS adk_session_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        app_name TEXT NOT NULL,
        user_id TEXT NOT NULL,
        session_id TEXT NOT NULL,
        author TEXT NOT NULL,
        event_type TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        created_epoch REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_adk_events_session_id
        ON adk_session_events(app_name, user_id, session_id, id ASC);

    CREATE TABLE IF NOT EXISTS comms_outbox (
        payload_id TEXT PRIMARY KEY,
        subject TEXT NOT NULL,
        targets_json TEXT NOT NULL,
        body TEXT NOT NULL,
        attachments_json TEXT NOT NULL DEFAULT '[]',
        status TEXT NOT NULL DEFAULT 'PENDING',
        attempts INTEGER NOT NULL DEFAULT 0,
        last_error TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        updated_epoch REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_comms_outbox_status_epoch
        ON comms_outbox(status, updated_epoch ASC);

    CREATE TABLE IF NOT EXISTS needs_human_review (
        review_id TEXT PRIMARY KEY,
        record_type TEXT NOT NULL,
        source_tool TEXT NOT NULL DEFAULT '',
        document_ref TEXT NOT NULL DEFAULT '',
        confidence_score REAL NOT NULL DEFAULT 0.0,
        reasons_json TEXT NOT NULL DEFAULT '[]',
        extracted_payload_json TEXT NOT NULL DEFAULT '{}',
        raw_excerpt TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'NEEDS_HUMAN_REVIEW',
        reviewer_notes TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        updated_epoch REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_human_review_status_epoch
        ON needs_human_review(status, updated_epoch DESC);

    CREATE TABLE IF NOT EXISTS oss_install_ledger (
        ledger_id TEXT PRIMARY KEY,
        action TEXT NOT NULL,
        ecosystem TEXT NOT NULL,
        package_id TEXT NOT NULL,
        package_name TEXT NOT NULL DEFAULT '',
        version TEXT NOT NULL DEFAULT '',
        license TEXT NOT NULL DEFAULT '',
        digest TEXT NOT NULL DEFAULT '',
        dry_run INTEGER NOT NULL DEFAULT 1,
        approval_status TEXT NOT NULL,
        status TEXT NOT NULL,
        install_command TEXT NOT NULL DEFAULT '',
        uninstall_command TEXT NOT NULL DEFAULT '',
        details_json TEXT NOT NULL DEFAULT '{}',
        recorded_at TEXT NOT NULL,
        recorded_epoch REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_oss_install_ledger_epoch
        ON oss_install_ledger(recorded_epoch DESC);
    CREATE INDEX IF NOT EXISTS idx_oss_install_ledger_pkg
        ON oss_install_ledger(ecosystem, package_id, recorded_epoch DESC);

    CREATE TABLE IF NOT EXISTS a2a_tasks (
        task_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL DEFAULT '',
        skill_id TEXT NOT NULL DEFAULT 'default',
        state TEXT NOT NULL DEFAULT 'working',
        task_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        updated_epoch REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_a2a_tasks_updated
        ON a2a_tasks(updated_epoch DESC);
    CREATE INDEX IF NOT EXISTS idx_a2a_tasks_session
        ON a2a_tasks(session_id, updated_epoch DESC);

    CREATE TABLE IF NOT EXISTS gemini_spend_ledger (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        day_utc TEXT NOT NULL,
        model_id TEXT NOT NULL,
        tier TEXT NOT NULL DEFAULT 'tier_2_agentic',
        is_background INTEGER NOT NULL DEFAULT 0,
        input_tokens INTEGER NOT NULL DEFAULT 0,
        cached_input_tokens INTEGER NOT NULL DEFAULT 0,
        output_tokens INTEGER NOT NULL DEFAULT 0,
        estimated_cost_usd REAL NOT NULL DEFAULT 0.0,
        status TEXT NOT NULL DEFAULT 'OK',
        recorded_at TEXT NOT NULL,
        recorded_epoch REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_gemini_spend_day_model
        ON gemini_spend_ledger(day_utc, model_id, recorded_epoch DESC);
    """

    def __init__(
        self,
        db_path: Optional[str] = None,
        auto_migrate: bool = True,
        *,
        reuse_connections: Optional[bool] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._explicit_db_path = os.path.abspath(db_path) if db_path else None
        self._reuse_connections = reuse_connections
        self._initialized_path: Optional[str] = None
        self.ensure_initialized(auto_migrate=auto_migrate)

    @property
    def db_path(self) -> str:
        return self._explicit_db_path or resolve_local_sqlite_db_path()

    def close(self) -> int:
        return close_thread_connections(db_path=self.db_path, all_threads=True)

    def _run_sqlite_retry(self, fn: Callable[[sqlite3.Connection], Any], *, write: bool = False) -> Any:
        return run_with_sqlite_retry(
            fn,
            db_path=self.db_path,
            write=write,
            reuse_connection=self._reuse_connections,
        )

    def ensure_initialized(self, auto_migrate: bool = True) -> str:
        target = self.db_path
        with self._lock:
            if self._initialized_path != target or not os.path.isfile(target):
                def _init_schema(conn: sqlite3.Connection) -> None:
                    conn.executescript(self.SCHEMA_SQL)
                run_with_sqlite_retry(_init_schema, db_path=target, write=False)
                self._initialized_path = target
            if auto_migrate and self._explicit_db_path is None:
                self.ensure_legacy_json_migrated()
        return target

    # ------------------------------------------------------------------
    # 1. Generic Shared Runtime State (UI, Daemon, Comms, Mesh, Mobile)
    # ------------------------------------------------------------------
    def set_runtime_state(self, namespace: str, state_key: str, payload: Any) -> None:
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        raw_json = json.dumps(payload, ensure_ascii=False, default=str)
        pid = os.getpid()

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO runtime_state (namespace, state_key, payload_json, updated_at, updated_epoch, pid)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(namespace, state_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch,
                    pid = excluded.pid;
                """,
                (namespace, state_key, raw_json, now_str, now_ep, pid),
            )

        run_with_sqlite_retry(_op, db_path=self.db_path, write=True)

    def get_runtime_state(self, namespace: str, state_key: str, default: Any = None) -> Any:
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> Any:
            row = conn.execute(
                "SELECT payload_json FROM runtime_state WHERE namespace = ? AND state_key = ?;",
                (namespace, state_key),
            ).fetchone()
            if row is None:
                return default
            try:
                return json.loads(row["payload_json"])
            except Exception:
                return default

        return run_with_sqlite_retry(_op, db_path=self.db_path, write=False)

    def list_runtime_namespace(self, namespace: str) -> Dict[str, Any]:
        """Returns all `{state_key: parsed_payload}` entries for `namespace` ordered by `updated_epoch ASC`."""
        self.ensure_initialized(auto_migrate=False)
        clean_ns = str(namespace or "").strip()

        def _op(conn: sqlite3.Connection) -> Dict[str, Any]:
            rows = conn.execute(
                "SELECT state_key, payload_json FROM runtime_state WHERE namespace = ? ORDER BY updated_epoch ASC;",
                (clean_ns,),
            ).fetchall()
            out: Dict[str, Any] = {}
            for r in rows:
                try:
                    out[str(r["state_key"])] = json.loads(r["payload_json"])
                except Exception as exc:
                    _SQLITE_LOGGER.debug("Skipping malformed runtime_state JSON (%s/%s): %s", clean_ns, r["state_key"], exc)
            return out

        return dict(run_with_sqlite_retry(_op, db_path=self.db_path, write=False) or {})

    # ------------------------------------------------------------------
    # 2. Memory Shards (SHARD-01 .. SHARD-05)
    # ------------------------------------------------------------------
    def upsert_memory_shard_record(
        self,
        shard_id: str,
        record_key: str,
        value: Any,
        timestamp: Optional[float] = None,
        sync_state: str = "sqlite_wal",
        max_entries: int = 250,
    ) -> None:
        self.ensure_initialized(auto_migrate=False)
        ep = float(timestamp) if timestamp is not None else time.time()
        rec_at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ep))
        wrapped = {"value": value, "timestamp": ep, "sync_state": sync_state}
        raw = json.dumps(wrapped, ensure_ascii=False, default=str)
        b_len = len(raw.encode("utf-8"))

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO memory_shards (shard_id, record_key, value_json, byte_size, sync_state, recorded_epoch, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(shard_id, record_key) DO UPDATE SET
                    value_json = excluded.value_json,
                    byte_size = excluded.byte_size,
                    sync_state = excluded.sync_state,
                    recorded_epoch = excluded.recorded_epoch,
                    recorded_at = excluded.recorded_at;
                """,
                (shard_id, record_key, raw, b_len, sync_state, ep, rec_at),
            )
            if max_entries > 0:
                cnt_row = conn.execute(
                    "SELECT COUNT(*) AS c FROM memory_shards WHERE shard_id = ?;",
                    (shard_id,),
                ).fetchone()
                if cnt_row and int(cnt_row["c"]) > max_entries + 40:
                    conn.execute(
                        """
                        DELETE FROM memory_shards
                        WHERE shard_id = ? AND record_key NOT IN (
                            SELECT record_key FROM memory_shards
                            WHERE shard_id = ?
                            ORDER BY recorded_epoch DESC
                            LIMIT ?
                        );
                        """,
                        (shard_id, shard_id, max_entries),
                    )

        run_with_sqlite_retry(_op, db_path=self.db_path, write=True)

    def get_memory_shard_dict(self, shard_id: str) -> Dict[str, Any]:
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> Dict[str, Any]:
            rows = conn.execute(
                "SELECT record_key, value_json FROM memory_shards WHERE shard_id = ? ORDER BY recorded_epoch ASC;",
                (shard_id,),
            ).fetchall()
            out: Dict[str, Any] = {}
            for r in rows:
                try:
                    out[r["record_key"]] = json.loads(r["value_json"])
                except Exception:
                    pass
            return out

        return run_with_sqlite_retry(_op, db_path=self.db_path, write=False)

    def get_memory_shard_counts(self) -> Dict[str, Tuple[int, int]]:
        """Returns {shard_id: (record_count, total_bytes)} across memory_shards."""
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> Dict[str, Tuple[int, int]]:
            rows = conn.execute(
                "SELECT shard_id, COUNT(*) AS cnt, COALESCE(SUM(byte_size), 0) AS bytes FROM memory_shards GROUP BY shard_id;"
            ).fetchall()
            return {str(r["shard_id"]): (int(r["cnt"]), int(r["bytes"])) for r in rows}

        return run_with_sqlite_retry(_op, db_path=self.db_path, write=False)

    # ------------------------------------------------------------------
    # 3. SIP-10 Shards (Shard_0 .. Shard_9)
    # ------------------------------------------------------------------
    def upsert_sip10_record(
        self,
        shard_id: str,
        record_key: str,
        entry_payload: Any,
        data_only_quarantine: bool = False,
        recorded_epoch: Optional[float] = None,
    ) -> None:
        self.ensure_initialized(auto_migrate=False)
        ep = float(recorded_epoch) if recorded_epoch is not None else time.time()
        rec_at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ep))
        raw = json.dumps(entry_payload, ensure_ascii=False, default=str)
        b_len = len(raw.encode("utf-8"))
        q_int = 1 if data_only_quarantine else 0

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO sip10_shards (shard_id, record_key, value_json, data_only_quarantine, byte_size, recorded_epoch, recorded_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(shard_id, record_key) DO UPDATE SET
                    value_json = excluded.value_json,
                    data_only_quarantine = excluded.data_only_quarantine,
                    byte_size = excluded.byte_size,
                    recorded_epoch = excluded.recorded_epoch,
                    recorded_at = excluded.recorded_at;
                """,
                (shard_id, record_key, raw, q_int, b_len, ep, rec_at),
            )

        run_with_sqlite_retry(_op, db_path=self.db_path, write=True)

    def get_sip10_shard_document(self, shard_id: str, default_meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> Dict[str, Any]:
            rows = conn.execute(
                "SELECT record_key, value_json FROM sip10_shards WHERE shard_id = ? ORDER BY recorded_epoch ASC;",
                (shard_id,),
            ).fetchall()
            if shard_id == "Shard_0":
                for r in rows:
                    if r["record_key"] == "__master_index__":
                        try:
                            doc = json.loads(r["value_json"])
                            if isinstance(doc, dict):
                                return doc
                        except Exception:
                            pass
                return {}

            meta_doc: Dict[str, Any] = {
                "shard_id": shard_id,
                "meta": default_meta or {},
                "records": {},
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            records: Dict[str, Any] = {}
            latest_at = meta_doc["updated_at"]
            for r in rows:
                rk = r["record_key"]
                try:
                    val = json.loads(r["value_json"])
                except Exception:
                    continue
                if rk == "__meta__" and isinstance(val, dict):
                    meta_doc.update({k: v for k, v in val.items() if k != "records"})
                else:
                    records[rk] = val
                    if isinstance(val, dict) and val.get("recorded_at"):
                        latest_at = str(val["recorded_at"])
            meta_doc["records"] = records
            meta_doc["updated_at"] = latest_at
            return meta_doc

        return run_with_sqlite_retry(_op, db_path=self.db_path, write=False)

    def purge_sip10_service_records(self, shard_ids: Tuple[str, ...], service_token_lower: str) -> int:
        self.ensure_initialized(auto_migrate=False)
        if not service_token_lower:
            return 0

        def _op(conn: sqlite3.Connection) -> int:
            placeholders = ",".join("?" for _ in shard_ids)
            rows = conn.execute(
                f"SELECT shard_id, record_key, value_json FROM sip10_shards WHERE shard_id IN ({placeholders}) AND record_key != '__meta__';",
                shard_ids,
            ).fetchall()
            to_delete: List[Tuple[str, str]] = []
            for r in rows:
                rk = str(r["record_key"])
                vj = str(r["value_json"])
                if service_token_lower in rk.lower() or service_token_lower in vj.lower():
                    to_delete.append((str(r["shard_id"]), rk))
            for sid, rk in to_delete:
                conn.execute("DELETE FROM sip10_shards WHERE shard_id = ? AND record_key = ?;", (sid, rk))
            return len(to_delete)

        return int(run_with_sqlite_retry(_op, db_path=self.db_path, write=True) or 0)

    # ------------------------------------------------------------------
    # 4. Comms Events & Storage Partition Telemetry
    # ------------------------------------------------------------------
    def log_comms_event(self, event_type: str, message: str) -> None:
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                "INSERT INTO comms_events (event_type, message, created_at, created_epoch) VALUES (?, ?, ?, ?);",
                (event_type, message, now_str, now_ep),
            )

        run_with_sqlite_retry(_op, db_path=self.db_path, write=True)

    # ------------------------------------------------------------------
    # 4B. GEAR / ADK Session Service Persistence (Strictly Local WAL)
    # ------------------------------------------------------------------
    def upsert_adk_session(
        self,
        app_name: str,
        user_id: str,
        session_id: str,
        state: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        state_obj = dict(state or {})
        raw_state = json.dumps(state_obj, ensure_ascii=False, default=str)

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO adk_sessions (app_name, user_id, session_id, state_json, created_at, updated_at, updated_epoch)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(app_name, user_id, session_id) DO UPDATE SET
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch;
                """,
                (app_name, user_id, session_id, raw_state, now_str, now_str, now_ep),
            )

        run_with_sqlite_retry(_op, db_path=self.db_path, write=True)
        return {
            "app_name": app_name,
            "user_id": user_id,
            "session_id": session_id,
            "state": state_obj,
            "updated_at": now_str,
            "updated_epoch": now_ep,
        }

    def get_adk_session(self, app_name: str, user_id: str, session_id: str) -> Optional[Dict[str, Any]]:
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
            row = conn.execute(
                """
                SELECT app_name, user_id, session_id, state_json, created_at, updated_at, updated_epoch
                FROM adk_sessions
                WHERE app_name = ? AND user_id = ? AND session_id = ?;
                """,
                (app_name, user_id, session_id),
            ).fetchone()
            if row is None:
                return None
            try:
                st = json.loads(row["state_json"])
            except Exception:
                st = {}
            return {
                "app_name": row["app_name"],
                "user_id": row["user_id"],
                "session_id": row["session_id"],
                "state": st if isinstance(st, dict) else {},
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "updated_epoch": float(row["updated_epoch"]),
            }

        return run_with_sqlite_retry(_op, db_path=self.db_path, write=False)

    def append_adk_session_event(
        self,
        app_name: str,
        user_id: str,
        session_id: str,
        author: str,
        event_type: str,
        payload: Dict[str, Any],
    ) -> int:
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        raw = json.dumps(payload, ensure_ascii=False, default=str)

        def _op(conn: sqlite3.Connection) -> int:
            cur = conn.execute(
                """
                INSERT INTO adk_session_events (
                    app_name, user_id, session_id, author, event_type, payload_json, created_at, created_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (app_name, user_id, session_id, author, event_type, raw, now_str, now_ep),
            )
            conn.execute(
                """
                INSERT INTO adk_sessions (app_name, user_id, session_id, state_json, created_at, updated_at, updated_epoch)
                VALUES (?, ?, ?, '{}', ?, ?, ?)
                ON CONFLICT(app_name, user_id, session_id) DO UPDATE SET
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch;
                """,
                (app_name, user_id, session_id, now_str, now_str, now_ep),
            )
            return int(cur.lastrowid or 0)

        return int(run_with_sqlite_retry(_op, db_path=self.db_path, write=True) or 0)

    def list_adk_session_events(
        self,
        app_name: str,
        user_id: str,
        session_id: str,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
            rows = conn.execute(
                """
                SELECT id, author, event_type, payload_json, created_at, created_epoch
                FROM adk_session_events
                WHERE app_name = ? AND user_id = ? AND session_id = ?
                ORDER BY id DESC
                LIMIT ?;
                """,
                (app_name, user_id, session_id, max(1, int(limit))),
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in reversed(rows):
                try:
                    pl = json.loads(r["payload_json"])
                except Exception:
                    pl = {}
                out.append({
                    "id": int(r["id"]),
                    "author": r["author"],
                    "event_type": r["event_type"],
                    "payload": pl,
                    "created_at": r["created_at"],
                    "created_epoch": float(r["created_epoch"]),
                })
            return out

        return list(run_with_sqlite_retry(_op, db_path=self.db_path, write=False) or [])

    def delete_adk_session(self, app_name: str, user_id: str, session_id: str) -> None:
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                "DELETE FROM adk_session_events WHERE app_name = ? AND user_id = ? AND session_id = ?;",
                (app_name, user_id, session_id),
            )
            conn.execute(
                "DELETE FROM adk_sessions WHERE app_name = ? AND user_id = ? AND session_id = ?;",
                (app_name, user_id, session_id),
            )

        run_with_sqlite_retry(_op, db_path=self.db_path, write=True)

    # ------------------------------------------------------------------
    # 4C. Transactional Comms Outbox Queue (Phase 3 — Replaces Raw File Polling)
    # ------------------------------------------------------------------
    def enqueue_comms_outbox(
        self,
        subject: str,
        targets: List[str],
        body: str,
        attachments: Optional[List[str]] = None,
        payload_id: Optional[str] = None,
    ) -> str:
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        pid = payload_id or f"outbox_{int(now_ep * 1000)}_{random.randint(1000, 9999)}"
        targets_raw = json.dumps(list(targets or []), ensure_ascii=False)
        att_raw = json.dumps(list(attachments or []), ensure_ascii=False)

        def _op(conn: sqlite3.Connection) -> None:
            conn.execute(
                """
                INSERT INTO comms_outbox (
                    payload_id, subject, targets_json, body, attachments_json,
                    status, attempts, last_error, created_at, updated_at, updated_epoch
                ) VALUES (?, ?, ?, ?, ?, 'PENDING', 0, '', ?, ?, ?)
                ON CONFLICT(payload_id) DO NOTHING;
                """,
                (pid, subject, targets_raw, body, att_raw, now_str, now_str, now_ep),
            )

        run_with_sqlite_retry(_op, db_path=self.db_path, write=True)
        return pid

    def claim_pending_comms_outbox(self, limit: int = 20, stale_inflight_sec: float = 300.0) -> List[Dict[str, Any]]:
        """Atomically claims PENDING (or stale IN_FLIGHT) outbox rows inside a single BEGIN IMMEDIATE transaction."""
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        stale_cutoff = now_ep - max(30.0, float(stale_inflight_sec))

        def _op(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
            rows = conn.execute(
                """
                SELECT payload_id, subject, targets_json, body, attachments_json, attempts
                FROM comms_outbox
                WHERE status = 'PENDING' OR (status = 'IN_FLIGHT' AND updated_epoch < ?)
                ORDER BY updated_epoch ASC
                LIMIT ?;
                """,
                (stale_cutoff, max(1, int(limit))),
            ).fetchall()
            claimed: List[Dict[str, Any]] = []
            for r in rows:
                pid = str(r["payload_id"])
                conn.execute(
                    """
                    UPDATE comms_outbox
                    SET status = 'IN_FLIGHT', attempts = attempts + 1, updated_at = ?, updated_epoch = ?
                    WHERE payload_id = ?;
                    """,
                    (now_str, now_ep, pid),
                )
                claimed.append({
                    "payload_id": pid,
                    "subject": str(r["subject"]),
                    "targets": json.loads(r["targets_json"]) if r["targets_json"] else [],
                    "body": str(r["body"]),
                    "attachments": json.loads(r["attachments_json"]) if r["attachments_json"] else [],
                    "attempts": int(r["attempts"]) + 1,
                })
            return claimed

        return list(run_with_sqlite_retry(_op, db_path=self.db_path, write=True) or [])

    def update_comms_outbox_status(
        self,
        payload_id: str,
        status: str,
        remaining_targets: Optional[List[str]] = None,
        last_error: str = "",
    ) -> None:
        self.ensure_initialized(auto_migrate=False)
        now_ep = time.time()
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")

        def _op(conn: sqlite3.Connection) -> None:
            if remaining_targets is not None:
                conn.execute(
                    """
                    UPDATE comms_outbox
                    SET status = ?, targets_json = ?, last_error = ?, updated_at = ?, updated_epoch = ?
                    WHERE payload_id = ?;
                    """,
                    (status, json.dumps(remaining_targets, ensure_ascii=False), last_error[:500], now_str, now_ep, payload_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE comms_outbox
                    SET status = ?, last_error = ?, updated_at = ?, updated_epoch = ?
                    WHERE payload_id = ?;
                    """,
                    (status, last_error[:500], now_str, now_ep, payload_id),
                )

        run_with_sqlite_retry(_op, db_path=self.db_path, write=True)

    def list_comms_outbox(self, status: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        self.ensure_initialized(auto_migrate=False)

        def _op(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
            if status:
                rows = conn.execute(
                    "SELECT * FROM comms_outbox WHERE status = ? ORDER BY updated_epoch DESC LIMIT ?;",
                    (status, max(1, int(limit))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM comms_outbox ORDER BY updated_epoch DESC LIMIT ?;",
                    (max(1, int(limit)),),
                ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                out.append({
                    "payload_id": r["payload_id"],
                    "subject": r["subject"],
                    "targets": json.loads(r["targets_json"]) if r["targets_json"] else [],
                    "body": r["body"],
                    "attachments": json.loads(r["attachments_json"]) if r["attachments_json"] else [],
                    "status": r["status"],
                    "attempts": int(r["attempts"]),
                    "last_error": r["last_error"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                })
            return out

        return list(run_with_sqlite_retry(_op, db_path=self.db_path, write=False) or [])

    # ------------------------------------------------------------------
    # 5. Automatic One-Time Atomic Migration from Existing JSON Files
    # ------------------------------------------------------------------
    def ensure_legacy_json_migrated(
        self,
        bud_appdata_dir: Optional[str] = None,
        gdrive_legacy_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Scans existing SHARD-01..05.json, Shard_1..9.json, shards_manifest.json, and master_index.json,
        imports all records into SQLite inside ONE single atomic transaction, and archives original local
        JSON shard files into `%LOCALAPPDATA%\\BudGenius\\legacy_json_backup\\<YYYYMMDD_HHMMSS>\\`."""
        with self._lock:
            return execute_legacy_json_to_sqlite_migration(
                self,
                bud_appdata_dir=bud_appdata_dir,
                gdrive_legacy_dir=gdrive_legacy_dir,
                appdata_resolver=resolve_local_appdata_bud_dir,
                retry_runner=run_with_sqlite_retry,
            )


class DriveSnapshotScheduler:
    """Background 15-minute hot snapshot scheduler with inter-process coordination and clean shutdown export."""

    def __init__(self, store: SQLiteStateStore, interval_seconds: float = SNAPSHOT_INTERVAL_SECONDS) -> None:
        self.store = store
        self.interval_seconds = max(60.0, float(interval_seconds))
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._shutdown_exported = False
        atexit.register(self._on_process_exit)

    def start(self, owner_label: str = "process") -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._shutdown_exported = False
            t = threading.Thread(
                target=self._loop,
                args=(owner_label,),
                daemon=True,
                name=f"BudGeniusSnapshotScheduler-{owner_label}",
            )
            self._thread = t
            t.start()

    def maybe_export_if_due(self, trigger_reason: str = "scheduled_15m") -> Optional[Dict[str, Any]]:
        self.store.ensure_initialized(auto_migrate=False)
        lease_seconds = SNAPSHOT_EXPORT_LEASE_SECONDS

        def _try_claim_export_lease(conn: sqlite3.Connection) -> Optional[str]:
            now_ep = time.time()
            now_str = time.strftime("%Y-%m-%d %H:%M:%S")
            row_last = conn.execute(
                "SELECT payload_json FROM runtime_state WHERE namespace = 'snapshots' AND state_key = 'last_export';"
            ).fetchone()
            last_ep = 0.0
            if row_last is not None:
                try:
                    last_payload = json.loads(row_last["payload_json"])
                    if isinstance(last_payload, dict):
                        last_ep = float(last_payload.get("exported_epoch") or 0.0)
                except Exception:
                    last_ep = 0.0
            if now_ep - last_ep < self.interval_seconds:
                return None

            row_lease = conn.execute(
                "SELECT payload_json FROM runtime_state WHERE namespace = 'snapshots' AND state_key = 'export_lease';"
            ).fetchone()
            if row_lease is not None:
                try:
                    lease_payload = json.loads(row_lease["payload_json"])
                    if isinstance(lease_payload, dict) and float(lease_payload.get("expires_epoch") or 0.0) > now_ep:
                        return None
                except Exception:
                    pass

            token = f"{os.getpid()}:{threading.get_ident()}:{now_ep:.6f}:{random.randint(1000, 9999)}"
            lease_doc = {
                "lease_token": token,
                "owner_pid": os.getpid(),
                "trigger_reason": trigger_reason,
                "claimed_at": now_str,
                "claimed_epoch": now_ep,
                "expires_epoch": now_ep + lease_seconds,
            }
            conn.execute(
                """
                INSERT INTO runtime_state (namespace, state_key, payload_json, updated_at, updated_epoch, pid)
                VALUES ('snapshots', 'export_lease', ?, ?, ?, ?)
                ON CONFLICT(namespace, state_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at,
                    updated_epoch = excluded.updated_epoch,
                    pid = excluded.pid;
                """,
                (json.dumps(lease_doc), now_str, now_ep, os.getpid()),
            )
            return token

        # Atomic cross-process claim inside BEGIN IMMEDIATE transaction (run_with_sqlite_retry(..., write=True))
        claimed_token = run_with_sqlite_retry(_try_claim_export_lease, db_path=self.store.db_path, write=True)
        if not claimed_token:
            return None

        try:
            return self.store.export_hot_snapshot_to_gdrive(trigger_reason=trigger_reason)
        finally:
            def _release_export_lease(conn: sqlite3.Connection) -> None:
                row_lease = conn.execute(
                    "SELECT payload_json FROM runtime_state WHERE namespace = 'snapshots' AND state_key = 'export_lease';"
                ).fetchone()
                if row_lease is None:
                    return
                try:
                    lease_payload = json.loads(row_lease["payload_json"])
                except Exception:
                    lease_payload = None
                if isinstance(lease_payload, dict) and lease_payload.get("lease_token") == claimed_token:
                    conn.execute(
                        "DELETE FROM runtime_state WHERE namespace = 'snapshots' AND state_key = 'export_lease';"
                    )

            try:
                run_with_sqlite_retry(_release_export_lease, db_path=self.store.db_path, write=True)
            except Exception as exc:
                _SQLITE_LOGGER.debug("Snapshot export lease release warning: %s", exc)

    def _loop(self, owner_label: str) -> None:
        while not self._stop_event.wait(30.0):
            try:
                self.maybe_export_if_due(trigger_reason=f"scheduled_15m:{owner_label}")
            except Exception as exc:
                _SQLITE_LOGGER.debug("Scheduled snapshot loop warning (%s): %s", owner_label, exc)

    def stop(self, export_final_snapshot: bool = True, reason: str = "clean_shutdown") -> Optional[Dict[str, Any]]:
        self._stop_event.set()
        res: Optional[Dict[str, Any]] = None
        with self._lock:
            if export_final_snapshot and not self._shutdown_exported:
                self._shutdown_exported = True
                try:
                    res = self.store.export_hot_snapshot_to_gdrive(trigger_reason=reason)
                except Exception as exc:
                    _SQLITE_LOGGER.debug("Final snapshot export on stop skipped (%s): %s", reason, exc)
                    res = None
        return res

    def _on_process_exit(self) -> None:
        # Only auto-export at process exit if the scheduler thread was explicitly started in this process
        if self._thread is not None and not self._shutdown_exported:
            self.stop(export_final_snapshot=True, reason="atexit_shutdown")


SQLITE_STATE_STORE = SQLiteStateStore(auto_migrate=True)
STORAGE_PARTITION_GUARD.set_telemetry_logger(SQLITE_STATE_STORE.record_storage_telemetry)
DRIVE_SNAPSHOT_SCHEDULER = DriveSnapshotScheduler(SQLITE_STATE_STORE)
