"""
Verification Suite for Cherry-Picked LifeOS Pure-Gemini & Hard-Rail Integration in Bud_Genius 2.0.
Tests:
  1. Pure-Gemini compliance & Protected Hard-Rail Kernel SHA-256/AST integrity
  2. TELOS Spine: init, timestamped backups, updates.md changelog, SIP-10 sync, sovereignty refusal, gap analysis
  3. Live Doctor scorecard + persistent decline/restore registry
  4. Read-only Conflict & Invariant Scanner
  5. Defensive Estate Threat Model scoring & credential redaction
  6. All 6 Cognitive Frameworks (FirstPrinciples, RedTeam, Council, ExtractWisdom/Alpha, RCA, SystemsThinking)
  7. Reversible Quarantine dry-run, apply move, and protected-kernel hard block
  8. Hybrid Intent Router dispatch for all new slash commands & natural triggers (zero regressions)
  9. Gemini FunctionDeclaration schema compatibility for all 6 new tools
"""

import os
import sys
import tempfile
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from Bud_Genius_Engine import (
    BudGenius,
    GEMINI_PRO_SKILLS_REGISTRY,
    LOCAL_AND_WEB_TOOLS,
    verify_kernel_integrity,
    TELOSManager,
    EstateThreatModelManager,
    manage_telos_profile,
    run_bud_genius_doctor,
    scan_bud_genius_conflicts,
    manage_estate_threat_model,
    execute_cognitive_framework,
    quarantine_remove_asset,
)


class TestLifeOSCherryPick(unittest.TestCase):
    def test_01_kernel_integrity_and_registry_registration(self):
        kernel = verify_kernel_integrity(BASE_DIR)
        self.assertTrue(kernel.get("verified"), f"Protected kernel integrity failed: {kernel}")

        expected_tools = {
            manage_telos_profile,
            run_bud_genius_doctor,
            scan_bud_genius_conflicts,
            manage_estate_threat_model,
            execute_cognitive_framework,
            quarantine_remove_asset,
        }
        for fn in expected_tools:
            self.assertIn(fn, LOCAL_AND_WEB_TOOLS, f"Missing tool in LOCAL_AND_WEB_TOOLS: {fn.__name__}")

        for slug in (
            "telos-personal-context-spine",
            "bud-genius-doctor-and-conflict-scanner",
            "estate-defensive-threat-model",
            "first-principles-reasoning-engine",
            "adversarial-redteam-and-council",
            "extract-wisdom-and-alpha",
            "blameless-rca-and-systems-thinking",
        ):
            self.assertIn(slug, GEMINI_PRO_SKILLS_REGISTRY)

    def test_02_telos_backups_changelog_and_sovereignty_gate(self):
        # Sovereignty gate must refuse writing TELOS inside workspace or .agents/skills
        with self.assertRaises(PermissionError):
            TELOSManager(data_dir=os.path.join(BASE_DIR, "forbidden_telos"))
        with self.assertRaises(PermissionError):
            TELOSManager(data_dir=os.path.join(BASE_DIR, ".agents", "skills", "telos_leak"))

        with tempfile.TemporaryDirectory() as tmp:
            mgr = TELOSManager(data_dir=os.path.join(tmp, "TELOS"))
            r1 = mgr.add_section_item("goals", "Ship Bud_Genius 2.0 TELOS integration")
            self.assertEqual(r1["section"], "goals")
            self.assertTrue(os.path.isfile(r1["backup"]))
            r2 = mgr.update_dimension("infrastructure", current_pct=85, ideal_pct=100, current_summary="Pure-Gemini MK-PC")
            self.assertEqual(r2["state"]["current_pct"], 85)
            r3 = mgr.add_risk("Accidental key leak [SEC-05_REDACTED_GOOGLE_API_KEY]", domain="security", likelihood=3, impact=5)
            self.assertEqual(r3["risk"]["score"], 15)
            self.assertEqual(r3["risk"]["level"], "CRITICAL")
            self.assertNotIn("AIzaSyDummySecretValue", r3["risk"]["scenario"])
            gap = mgr.gap_analysis()
            self.assertGreater(gap["overall_alignment_pct"], 0)
            self.assertTrue(os.path.isfile(mgr.markdown_path))
            self.assertTrue(os.path.isfile(mgr.changelog_path))

    def test_03_doctor_and_conflict_scanner(self):
        doc_out = run_bud_genius_doctor(action="audit")
        self.assertIn("Bud_Genius 2.0 Live Doctor Scorecard", doc_out)
        self.assertIn("pure_gemini_gate", doc_out)
        self.assertIn("hard_rail_kernel", doc_out)

        # Decline & restore roundtrip on a synthetic optional key
        dec_out = run_bud_genius_doctor(action="decline", capability="test_optional_cap")
        self.assertIn("DECLINED", dec_out)
        res_out = run_bud_genius_doctor(action="restore", capability="test_optional_cap")
        self.assertIn("Restored", res_out)

        scan_out = scan_bud_genius_conflicts(target="all")
        self.assertIn("CLEAN (ZERO BLOCKING CONFLICTS)", scan_out)
        self.assertIn("Pure-Gemini Compliance**: `PASS`", scan_out)

    def test_04_threat_model_scoring_and_redaction(self):
        with self.assertRaises(PermissionError):
            EstateThreatModelManager(security_dir=os.path.join(BASE_DIR, "security_leak"))

        with tempfile.TemporaryDirectory() as tmp:
            tm = EstateThreatModelManager(security_dir=os.path.join(tmp, "SECURITY"))
            added = tm.add_risk("Leaked key [SEC-05_REDACTED_API_SECRET_TOKEN] in log", scope="credentials", likelihood=4, impact=5)
            self.assertEqual(added["score"], 20)
            self.assertEqual(added["level"], "CRITICAL")
            self.assertNotIn("sk-1234567890", added["scenario"])

        audit_out = manage_estate_threat_model(action="audit")
        self.assertIn("Sensitive Data Map", audit_out)
        self.assertIn("Agent Prompt-Injection Surfaces", audit_out)
        self.assertIn("Scored Risk Register", audit_out)

    def test_05_cognitive_frameworks_and_quarantine(self):
        for fw in ("first_principles", "red_team", "council", "extract_wisdom", "extract_alpha", "root_cause_analysis", "systems_thinking"):
            out = execute_cognitive_framework(framework=fw, subject="Local-first personal AI memory architecture", depth="quick")
            self.assertIsInstance(out, str)
            self.assertGreater(len(out), 40)

        # Quarantine must block protected kernel files
        kernel_file = os.path.join(BASE_DIR, "Bud_Genius_Engine", "hard_rail_kernel.py")
        blocked = quarantine_remove_asset(kernel_file, apply=False)
        self.assertIn("HARD-RAIL", blocked.upper())

        # Quarantine dry-run and apply on a disposable temp file
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "disposable.txt")
            with open(sample, "w", encoding="utf-8") as f:
                f.write("reversible test")
            preview = quarantine_remove_asset(sample, apply=False)
            self.assertIn("DRY RUN", preview)
            self.assertTrue(os.path.isfile(sample))
            moved = quarantine_remove_asset(sample, apply=True)
            self.assertIn("Asset Moved to Reversible Quarantine", moved)
            self.assertFalse(os.path.exists(sample))

    def test_06_hybrid_intent_router_and_schema_validation(self):
        node = BudGenius()
        routes = [
            ("/telos gap", "tool_manage_telos_profile"),
            ("/doctor", "tool_run_bud_genius_doctor"),
            ("/scan-conflicts", "tool_scan_bud_genius_conflicts"),
            ("/threatmodel", "tool_manage_estate_threat_model"),
            ("/firstprinciples Battery pack architecture", "tool_cognitive_framework"),
            ("/redteam Proposed caching layer", "tool_cognitive_framework"),
            ("/council Local vs cloud inference", "tool_cognitive_framework"),
            ("/ew Sample insights", "tool_cognitive_framework"),
            ("/ea Sample alpha", "tool_cognitive_framework"),
            ("/rca Recurring timeout on startup", "tool_cognitive_framework"),
            ("/systemsthinking Growing backlog feedback loop", "tool_cognitive_framework"),
            ("Run bud_genius doctor", "tool_run_bud_genius_doctor"),
            ("Show my telos gap", "tool_manage_telos_profile"),
            ("Threat model the estate", "tool_manage_estate_threat_model"),
        ]
        for prompt, expected in routes:
            matched = node._match_tool(prompt)
            self.assertIsNotNone(matched, f"Router failed to match: {prompt}")
            self.assertEqual(matched[0], expected, f"Mismatch for '{prompt}': got {matched[0]}")

        # Validate google.genai FunctionDeclaration compatibility if SDK is present
        try:
            from google import genai
            from google.genai import types as gtypes

            schema_client = node.genai_client or genai.Client(api_key="offline-schema-check")
            for fn in (
                manage_telos_profile,
                run_bud_genius_doctor,
                scan_bud_genius_conflicts,
                manage_estate_threat_model,
                execute_cognitive_framework,
                quarantine_remove_asset,
            ):
                decl = gtypes.FunctionDeclaration.from_callable(client=schema_client, callable=fn, use_json_schema=True)
                self.assertEqual(decl.name, fn.__name__)
        except ImportError:
            pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
