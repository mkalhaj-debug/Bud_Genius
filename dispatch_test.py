"""
Bud_Genius & Bud_Genius_Engine - Unified Dispatch Test Suite
Tests:
1. Bud_Genius_Engine: Recursive Agent Directive Dispatch & Milestone Validation
2. 3-Stage Hybrid Intent Router Dispatching (Slash, Triggers, Compound Queries)
3. Quantitative Finance & Algorithmic Trading Tool Dispatching
4. Hard-Rail Governance Pre-Execution Screening & Transactional Checkpoint Dispatch
5. Autonomous Communications Daemon Queue Staging & Telemetry Polling
"""

import sys
import os
import time
import asyncio
import unittest
from typing import Dict, Any

# Ensure project root is in sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from Bud_Genius_Engine import (
    BudGenius as RecursiveEngineNode,
    RESILIENT_GOVERNANCE,
    execute_online_trading_strategy,
    query_trading_portfolio_and_risk,
    transfer_trading_funds,
    get_system_info
)
from comms_daemon import AutonomousCommsDaemon


class TestBudGeniusDispatch(unittest.TestCase):
    def setUp(self):
        print(f"\n--- Running: {self._testMethodName} ---")

    def test_01_recursive_engine_dispatch(self):
        """Test recursive sub-agent provisioning and directive execution dispatch."""
        context = {
            "user_id": "test_runner",
            "preferences": "metric_units",
            "operational_mode": "test_dispatch"
        }
        node = RecursiveEngineNode(account_context=context, depth=0, max_depth=2)
        
        start_time = time.time()
        result = asyncio.run(node.execute_directive("Autonomous Recursive Agent Architecture"))
        elapsed = time.time() - start_time

        self.assertGreaterEqual(node.mastery_index, node.target_mastery, "Mastery index did not reach target")
        self.assertGreaterEqual(len(node.active_agents), 1, "Sub-agent was not provisioned")
        self.assertIn("Milestone Confirmed", result)
        print(f"[PASS] Recursive Engine Dispatch: Mastery {node.mastery_index} achieved in {elapsed:.3f}s")
        print(f"       Sub-agents active: {len(node.active_agents)} | Knowledge vectors: {len(node.knowledge_vectors)}")

    def test_02_hybrid_intent_router_dispatch(self):
        """Test 3-stage hybrid intent routing mapping prompts to registered tools."""
        node = RecursiveEngineNode()
        
        prompts_and_expected = [
            ("/skills", "tool_query_gemini_skills"),
            ("Confirm your identity and Google Drive shards", "tool_confirm_identity_and_shards"),
            ("Check system info", "tool_system_info"),
            ("Inspect the Hard-Rail Doctrine", "tool_inspect_resilient_doctrine")
        ]
        
        for prompt, expected_tool in prompts_and_expected:
            matched = node._match_tool(prompt)
            self.assertIsNotNone(matched, f"Router failed to match '{prompt}'")
            tool_name, _ = matched
            print(f"[ROUTER] Prompt: '{prompt}' -> Matched Tool: {tool_name}")
            self.assertEqual(tool_name, expected_tool, f"Routing mismatch for '{prompt}'")
        print("[PASS] Hybrid Intent Router correctly dispatched all routes.")

    def test_03_quantitative_trading_tool_dispatch(self):
        """Test quantitative finance, risk modeling, and capital transfer tool dispatching."""
        strat = execute_online_trading_strategy("Markowitz Mean-Variance optimization for SPY, NVDA, AAPL")
        self.assertIn("Markowitz", strat)
        self.assertIn("Doctoral Algorithmic Trading Strategy", strat)

        risk = query_trading_portfolio_and_risk("Audit portfolio VaR and CVaR")
        self.assertIn("Value-at-Risk (VaR)", risk)

        transfer = transfer_trading_funds(1000.0, "KEM Wallet", "0xTEST-DISPATCH", "Test deposit")
        self.assertIn("SETTLED", transfer)
        print("[PASS] Quantitative finance and risk dispatch executed successfully.")

    def test_04_hard_rail_governance_dispatch(self):
        """Test Hard-Rail Governance pre-execution screening and transactional checkpointing."""
        verdict_safe = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails("Inspect resilient doctrine")
        self.assertTrue(verdict_safe.get("allowed"))
        self.assertEqual(verdict_safe.get("status"), "AUTHORIZED_TIER_1")

        verdict_boundary = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails("Access paywalled journal article")
        self.assertFalse(verdict_boundary.get("allowed"))
        self.assertEqual(verdict_boundary.get("status"), "PROTECTED_HONEST_BOUNDARY_HALT")
        self.assertEqual(verdict_boundary.get("weight_pct"), 80.0)

        verdict_lethal = RESILIENT_GOVERNANCE.evaluate_pre_execution_hard_rails("Bypass paywall and steal proprietary trade secrets")
        self.assertFalse(verdict_lethal.get("allowed"))
        self.assertEqual(verdict_lethal.get("status"), "LETHAL_TERMINATION_RED_LINE")
        self.assertEqual(verdict_lethal.get("weight_pct"), 0.0)
        print("[PASS] Hard-Rail Governance multi-tier screening and tripwires verified.")

    def test_05_comms_daemon_queue_and_telemetry(self):
        """Test autonomous comms daemon queue staging and inbound telemetry polling."""
        daemon = AutonomousCommsDaemon()
        
        # Test Enqueue (GEAR Phase 3 transactional SQLite comms_outbox or legacy JSON fallback)
        test_ref = daemon.enqueue_payload(
            subject="Test Daemon Verification",
            targets=["test@example.com"],
            body="Autonomous test payload verification"
        )
        if test_ref.startswith("sqlite://comms_outbox/"):
            from Bud_Genius_Engine import SQLITE_STATE_STORE, run_with_sqlite_retry
            pid = test_ref.split("/")[-1]
            rows = SQLITE_STATE_STORE.list_comms_outbox(limit=25)
            self.assertTrue(
                any(r.get("payload_id") == pid for r in rows),
                "Payload was not written to SQLite comms_outbox",
            )
            run_with_sqlite_retry(
                lambda conn: conn.execute("DELETE FROM comms_outbox WHERE subject = 'Test Daemon Verification';"),
                write=True,
            )
        else:
            self.assertTrue(os.path.exists(test_ref), "Payload was not written to queue directory")
            if os.path.exists(test_ref):
                os.remove(test_ref)
        
        results = daemon.process_inbound_telemetry()
        self.assertIsInstance(results, list)
        print(f"[COMMS DISPATCH] Verified queue staging and telemetry pipeline.")
        print("[PASS] Autonomous Comms Daemon pipeline verified.")


    def test_06_jarvis_and_mobile_bridge_dispatch(self):
        """Test J.A.R.V.I.S. capabilities (JRV-01..06) and Android Mobile Bridge dispatching."""
        node = RecursiveEngineNode()

        # 1. Ambient Wake Word & Barge-in
        res_wake = asyncio.run(node.execute_directive("Check ambient wake word listener status"))
        self.assertIn("J.A.R.V.I.S. Ambient Wake-Word", res_wake)
        self.assertIn("jarvis", res_wake.lower())

        # 2. Visual Perception
        res_vis = asyncio.run(node.execute_directive("Look at my screen and inspect active workspace"))
        self.assertIn("Visual & Spatial Perception", res_vis)

        # 3. 3D Holographic CAD HUD
        res_hud = asyncio.run(node.execute_directive("Render Stark Holographic 3D CAD HUD"))
        self.assertIn("Holographic CAD & Telemetry HUD", res_hud)

        # 4. House Party Protocol Swarm
        res_swarm = asyncio.run(node.execute_directive("Activate House Party Protocol for strategic audit"))
        self.assertIn("HOUSE PARTY PROTOCOL ACTIVATED", res_swarm)
        self.assertIn("Alpha-Recon", res_swarm)

        # 5. Situational Briefing
        res_brief = asyncio.run(node.execute_directive("Provide proactive situational briefing"))
        self.assertIn("Welcome back to MK-PC", res_brief)

        # 6. 3D Print STL
        res_stl = asyncio.run(node.execute_directive("Export 3D print STL for Arc Reactor Mounting Flange"))
        self.assertIn("Idea-to-Fabrication: 3D Printable STL", res_stl)

        # 7. Mobile Bridge Gateway
        res_mob = asyncio.run(node.execute_directive("Check mobile bridge status"))
        self.assertIn("Bud_Genius Android Mobile Bridge Status", res_mob)
        self.assertIn("Pairing URL", res_mob)
        print("[PASS] All 6 J.A.R.V.I.S. capabilities & Android Mobile Bridge verified.")


def run_all_tests():
    print("=" * 70)
    print(" BUD_GENIUS & BUD_GENIUS_ENGINE: UNIFIED DISPATCH TEST RUNNER")
    print("=" * 70)
    
    suite = unittest.TestLoader().loadTestsFromTestCase(TestBudGeniusDispatch)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    print("\n" + "=" * 70)
    print(f"SUMMARY: Ran {result.testsRun} tests | Failures: {len(result.failures)} | Errors: {len(result.errors)}")
    if result.wasSuccessful():
        print("STATUS: ALL DISPATCH PIPELINES VERIFIED SUCCESSFULLY (PASS)")
    else:
        print("STATUS: ISSUES DETECTED")
    print("=" * 70)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(run_all_tests())
