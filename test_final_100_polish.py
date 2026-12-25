"""
Final 100/100 Polish Verification Suite for Bud_Genius 2.0.
Verifies:
  1. DEF-02 protected kernel integrity & DEF-01 Light-Brain line ceilings.
  2. Strict ipaddress.ip_address LAN/loopback classification in A2A routing.
  3. Marker-preserving truncation for [HUMAN_REVIEW_REQUIRED] and <UNTRUSTED_DATA_PAYLOAD>.
  4. Offline mobile Drive envelope staging & idempotent local reconciliation without WAL files on Drive.
"""

from __future__ import annotations

import os
import tempfile
import unittest
import warnings

from Bud_Genius_Engine import (
    HARD_PARTITION_CEILING_BYTES,
    BudGenius,
    SQLiteStateStore,
    is_local_or_lan_a2a_host,
    reconcile_pending_mobile_drive_updates,
    resolve_mobile_drive_sync_dirs,
    stage_standalone_mobile_drive_update,
    truncate_tool_result_preserving_markers,
    verify_kernel_integrity,
)


class TestBudGeniusFinal100Polish(unittest.TestCase):
    def test_kernel_and_light_brain_invariants(self) -> None:
        ws_root = os.path.dirname(os.path.abspath(__file__))
        integrity = verify_kernel_integrity(ws_root)
        self.assertTrue(integrity.get("verified"))
        self.assertEqual(HARD_PARTITION_CEILING_BYTES, 536_870_912_000)

        with open(os.path.join(ws_root, "Bud_Genius_Engine", "Bud_Genius_Engine.py"), "r", encoding="utf-8") as f:
            engine_lines = len(f.read().splitlines())
        with open(os.path.join(ws_root, "Bud_Genius_Engine.py"), "r", encoding="utf-8") as f:
            shim_lines = len(f.read().splitlines())

        self.assertLessEqual(engine_lines, 700)
        self.assertLessEqual(shim_lines, 130)

        bg_a = BudGenius()
        bg_b = BudGenius()
        self.assertEqual(bg_a.identity, bg_b.identity)

    def test_a2a_ipaddress_host_checks(self) -> None:
        self.assertTrue(is_local_or_lan_a2a_host("127.0.0.1"))
        self.assertTrue(is_local_or_lan_a2a_host("localhost"))
        self.assertTrue(is_local_or_lan_a2a_host("192.168.1.25"))
        self.assertFalse(is_local_or_lan_a2a_host("172.160.1.1"))
        self.assertFalse(is_local_or_lan_a2a_host("10.attacker.example"))
        self.assertFalse(is_local_or_lan_a2a_host("8.8.8.8"))

    def test_marker_preserving_truncation(self) -> None:
        long_payload = (
            '<UNTRUSTED_DATA_PAYLOAD frame_id="DEF03-TEST" executable="false">\n'
            + ("A" * 16000)
            + "\n[HUMAN_REVIEW_REQUIRED]: Invoice total mismatch detected.\n"
            + "</UNTRUSTED_DATA_PAYLOAD>"
        )
        truncated = truncate_tool_result_preserving_markers(long_payload, max_chars=2500)
        self.assertLessEqual(len(truncated), 2500)
        self.assertIn("[HUMAN_REVIEW_REQUIRED]", truncated)
        self.assertIn("</UNTRUSTED_DATA_PAYLOAD>", truncated)

    def test_mobile_drive_offline_staging_and_reconcile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir, tempfile.TemporaryDirectory() as local_tmp:
            iso_store = SQLiteStateStore(
                db_path=os.path.join(local_tmp, "isolated_polish_state.db"),
                auto_migrate=False,
            )
            dirs = resolve_mobile_drive_sync_dirs(tmp_dir)
            self.assertIsNotNone(dirs)
            assert dirs is not None
            self.assertTrue(os.path.isdir(dirs["queue_dir"]))

            staged = stage_standalone_mobile_drive_update(
                partition_dir=tmp_dir,
                device_id="android-test-01",
                project_slug="kuwait-industrial-audit",
                status_summary="Field inspection note recorded while PC offline.",
                op_id="mob_op_test_0001",
                version=1,
            )
            self.assertEqual(staged["op_id"], "mob_op_test_0001")

            report = reconcile_pending_mobile_drive_updates(partition_dir=tmp_dir, store=iso_store)
            self.assertEqual(report["reconciled_count"], 1)

            # Re-running with same op_id must be idempotent
            report_again = reconcile_pending_mobile_drive_updates(partition_dir=tmp_dir, store=iso_store)
            self.assertEqual(report_again["reconciled_count"], 0)

            # Ensure no SQLite WAL/SHM artifacts exist inside the Drive partition
            leaked = []
            for root_p, _, files in os.walk(tmp_dir):
                for fn in files:
                    if fn.endswith((".db-wal", ".db-shm")):
                        leaked.append(os.path.join(root_p, fn))
            self.assertEqual(leaked, [])


if __name__ == "__main__":
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        warnings.simplefilter("error", ResourceWarning)
        unittest.main(verbosity=2)
