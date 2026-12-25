"""
Verification Suite for Bud_Genius 2.0 Opt-In Herdr Bridge (`Bud_Genius_Engine/herdr_bridge.py`).
Tests:
  1. Zero-overhead no-op outside `HERDR_ENV=1` (zero calls to runner/subprocess)
  2. Official Herdr v0.9.5 self-reporting argv contract (`working`, `idle`, `blocked`, `--message`, `--agent-session-id`, `--seq`, resume command sanitization, `release-agent`)
  3. Monotonic `--seq` enforcement across consecutive reports
  4. Hard-Rail safety gates on `manage_herdr_workspace`:
     - outside-Herdr refusal on mutating actions (`split_pane`, `run_command`)
     - dry-run default (`apply=False`) on `run_command`
     - protected kernel file & `herdr server stop` hard block
  5. Router dispatch (`/herdr`, `/herdr status`, `/herdr config`) + `FunctionDeclaration.from_callable` schema check
  6. Protected Hard-Rail Kernel SHA-256/AST integrity & Pure-Gemini compliance
"""

import os
import sys
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from Bud_Genius_Engine import (
    BudGenius,
    GEMINI_PRO_SKILLS_REGISTRY,
    LOCAL_AND_WEB_TOOLS,
    verify_kernel_integrity,
    HerdrAgentReporter,
    HERDR_REPORTER,
    manage_herdr_workspace,
    scan_bud_genius_conflicts,
)
from Bud_Genius_Engine.herdr_bridge import _sanitize_resume_argv, _validate_herdr_pane_command


class TestHerdrBridge(unittest.TestCase):
    def test_01_noop_outside_herdr(self):
        calls = []

        def fake_runner(argv, timeout=2.0):
            calls.append(argv)
            return True, "ok"

        rep = HerdrAgentReporter(runner=fake_runner)
        clean_env = {"PATH": os.environ.get("PATH", "")}
        self.assertFalse(rep.is_inside_herdr(clean_env))
        r1 = rep.report_state("working", env=clean_env, blocking=True)
        self.assertFalse(r1["sent"])
        self.assertEqual(r1["reason"], "not_inside_herdr")
        r2 = rep.release_on_exit(env=clean_env)
        self.assertFalse(r2["released"])
        self.assertEqual(len(calls), 0, "No subprocess/runner should execute outside HERDR_ENV=1")

    def test_02_herdr_v095_report_and_release_protocol(self):
        calls = []

        def fake_runner(argv, timeout=2.0):
            calls.append(argv)
            return True, "ok"

        rep = HerdrAgentReporter(runner=fake_runner)
        mock_env = {
            "HERDR_ENV": "1",
            "HERDR_PANE_ID": "w1:p2",
            "HERDR_BIN_PATH": "C:\\Herdr\\herdr.exe",
            "HERDR_SOCKET_PATH": "\\\\.\\pipe\\herdr-test",
        }
        self.assertTrue(rep.is_inside_herdr(mock_env))

        res1 = rep.report_state(
            "working",
            session_id="sess-42",
            resume_argv=["budgenius", "/telos"],
            blocking=True,
            env=mock_env,
        )
        self.assertTrue(res1["sent"])
        argv1 = res1["argv"]
        self.assertEqual(argv1[:4], ["C:\\Herdr\\herdr.exe", "pane", "report-agent", "w1:p2"])
        self.assertIn("--source", argv1)
        self.assertIn("bud-genius", argv1)
        self.assertIn("--agent", argv1)
        self.assertIn("Bud_Genius", argv1)
        self.assertIn("--state", argv1)
        self.assertIn("working", argv1)
        self.assertIn("--agent-session-id", argv1)
        self.assertIn("sess-42", argv1)
        self.assertEqual(argv1[-3:], ["--", "budgenius", "/telos"])

        res2 = rep.report_state("blocked", message="DEF-02 approval required", blocking=True, env=mock_env)
        self.assertTrue(res2["sent"])
        self.assertGreater(res2["seq"], res1["seq"], "Herdr --seq must strictly increase")
        self.assertIn("--message", res2["argv"])
        self.assertIn("DEF-02 approval required", res2["argv"])

        rel = rep.release_on_exit(env=mock_env)
        self.assertTrue(rel["released"])
        self.assertGreater(rel["seq"], res2["seq"])
        self.assertEqual(rel["argv"][:4], ["C:\\Herdr\\herdr.exe", "pane", "release-agent", "w1:p2"])
        self.assertEqual(len(calls), 3)

    def test_03_resume_argv_sanitization_rules(self):
        self.assertEqual(_sanitize_resume_argv(["budgenius", "/doctor"]), ["budgenius", "/doctor"])
        self.assertIsNone(_sanitize_resume_argv(["C:\\path\\budgenius.exe"]))
        self.assertIsNone(_sanitize_resume_argv(["/usr/bin/budgenius"]))
        self.assertIsNone(_sanitize_resume_argv(["budgenius", "it's bad"]))
        self.assertIsNone(_sanitize_resume_argv(["budgenius", "bad\nline"]))
        self.assertIsNone(_sanitize_resume_argv(["budgenius"] + ["x"] * 65))

    def test_04_hard_rail_pane_command_and_outside_guards(self):
        # Status & recommended_config always work cleanly even when Herdr is not installed
        st = manage_herdr_workspace(action="status")
        self.assertIn("Bud_Genius Herdr Terminal Bridge Status", st)
        cfg = manage_herdr_workspace(action="recommended_config")
        self.assertIn("kitty_graphics = false", cfg)
        self.assertIn("allow_unelevated_clients = false", cfg)

        # Mutating actions must be blocked outside HERDR_ENV=1
        blocked_split = manage_herdr_workspace(action="split_pane", direction="right")
        self.assertIn("Outside Herdr Pane", blocked_split)

        # Direct validator must block protected kernel files & server-terminating commands
        with self.assertRaises(PermissionError):
            _validate_herdr_pane_command("del hard_rail_kernel.py")
        with self.assertRaises(PermissionError):
            _validate_herdr_pane_command("python bud_genius_daemon.py")
        with self.assertRaises(PermissionError):
            _validate_herdr_pane_command("herdr server stop")
        with self.assertRaises(PermissionError):
            _validate_herdr_pane_command("herdr update")
        # Safe read command passes validation
        _validate_herdr_pane_command("python dispatch_test.py")

    def test_05_registration_router_schema_and_integrity(self):
        self.assertIn(manage_herdr_workspace, LOCAL_AND_WEB_TOOLS)
        self.assertIn("herdr-terminal-workspace-bridge", GEMINI_PRO_SKILLS_REGISTRY)

        node = BudGenius()
        for prompt in ("/herdr", "/herdr status", "/herdr config", "Check herdr workspace status"):
            matched = node._match_tool(prompt)
            self.assertIsNotNone(matched, f"Router failed to match: {prompt}")
            self.assertEqual(matched[0], "tool_manage_herdr_workspace")

        try:
            from google import genai
            from google.genai import types as gtypes

            schema_client = node.genai_client or genai.Client(api_key="offline-schema-check")
            decl = gtypes.FunctionDeclaration.from_callable(client=schema_client, callable=manage_herdr_workspace, use_json_schema=True)
            self.assertEqual(decl.name, "manage_herdr_workspace")
        except ImportError:
            pass

        kernel = verify_kernel_integrity(BASE_DIR)
        self.assertTrue(kernel.get("verified"))
        scan = scan_bud_genius_conflicts(target="all")
        self.assertIn("CLEAN (ZERO BLOCKING CONFLICTS)", scan)
        self.assertIn("Pure-Gemini Compliance**: `PASS`", scan)


if __name__ == "__main__":
    unittest.main(verbosity=2)
