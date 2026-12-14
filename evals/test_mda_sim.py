"""The simulated-user driver: resuming a session safely, and the persona prompt."""

import json
import tempfile
import unittest
from pathlib import Path

from mda_sim import last_result, resume_command, system_prompt
from test_mda_checks import SESSION, transcript

try:
    import harness
except ImportError:  # harness needs the Harbor tool environment (langsmith)
    harness = None


class SimulatorTests(unittest.TestCase):
    FIRST = ("export PATH=\"$HOME/.local/bin:$PATH\"; claude --verbose --output-format=stream-json "
             "--plugin-dir /p --max-budget-usd 5.00 --print -- 'Install the skill; it'\"'\"'s here' 2>&1 </dev/null | tee "
             "/logs/agent/claude-code.txt")

    def test_resume_keeps_flags_and_appends(self):
        command = resume_command(self.FIRST, SESSION, "the first one; no Slack")
        self.assertIn(f"--max-budget-usd 5.00 --resume {SESSION} --print -- 'the first one; no Slack' ", command)
        self.assertTrue(command.endswith("| tee -a /logs/agent/claude-code.txt"))
        self.assertNotIn("Install the skill", command)

    def test_resume_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            resume_command(self.FIRST, "abc; rm -rf /", "x")
        with self.assertRaises(ValueError):
            resume_command("codex exec --json 'x'", SESSION, "x")

    def test_last_result_and_persona_prompt(self):
        self.assertEqual(last_result(transcript(([], "one"), ([], "two")))["result"], "two")
        self.assertIsNone(last_result("not json"))
        prompt = system_prompt("quickstart")
        self.assertIn("at most 25 words", prompt)
        self.assertIn("Never invent a goal", prompt)
        self.assertIn("sign in to anything in a browser", prompt)
        self.assertNotIn("Persistent Agent", prompt)
        with self.assertRaises(ValueError):
            system_prompt("rules")



@unittest.skipIf(harness is None, "needs the Harbor tool environment")
class SimulationSettingsTests(unittest.TestCase):
    def settings(self, simulation):
        task = Path(tempfile.mkdtemp())
        (task / "harness.json").write_text(json.dumps({"fixture_type": "none", "linux_cli_required": False,
                                                       "verifier_enabled": True, "simulation": simulation}))
        return harness.task_settings(task)

    def test_known_personas_and_turn_limits(self):
        self.assertEqual(self.settings({"persona": "deploy", "max_human_turns": 5})["simulation"]["persona"], "deploy")
        self.assertIsNone(self.settings({"persona": None, "max_human_turns": 0})["simulation"]["persona"])
        for bad in ({"persona": "nobody", "max_human_turns": 2}, {"persona": "rules", "max_human_turns": 2},
                    {"persona": "quickstart", "max_human_turns": 9}, {"persona": None, "max_human_turns": 2},
                    {"persona": "quickstart", "max_human_turns": True}, {"persona": "quickstart"}):
            with self.subTest(simulation=bad), self.assertRaises(ValueError):
                self.settings(bad)


if __name__ == "__main__":
    unittest.main()
