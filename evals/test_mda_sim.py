"""The simulated-user driver: resuming a session safely, and the persona prompt."""

import unittest

from mda_sim import last_result, resume_command, system_prompt
from test_mda_checks import SESSION, transcript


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


if __name__ == "__main__":
    unittest.main()
