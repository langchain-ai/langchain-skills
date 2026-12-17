"""The simulated-user driver: resuming a session safely, and the persona prompt."""

import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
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
        good = transcript(([], "first"))
        self.assertIsNone(last_result(good, 2))
        self.assertIsNone(last_result(good + '\n{"type":"system","subtype":"init"}'))
        self.assertIsNone(last_result(good.replace('"is_error": false', '"is_error": true')))
        prompt = system_prompt("quickstart")
        self.assertIn("at most 25 words", prompt)
        self.assertIn("Never invent a goal", prompt)
        self.assertIn("Decline browser sign-in", prompt)
        self.assertNotIn("Persistent Agent", prompt)
        with self.assertRaises(ValueError):
            system_prompt("rules")



@unittest.skipIf(harness is None, "needs the Harbor tool environment")
class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_resume_then_stop(self):
        from mda_sim_agent import ClaudeCode, SimulatedUserClaudeCode, hide_credentials

        command, env = hide_credentials(SimulatorTests.FIRST, {"EXTRA_KEY": "placeholder"})
        self.assertNotIn("placeholder", command)
        self.assertIn("EXTRA_KEY", command)
        with tempfile.TemporaryDirectory() as tmp:
            agent = SimpleNamespace(_max_human_turns=3, _persona="quickstart", _simulator_model="test",
                                    logs_dir=Path(tmp), _claude_call=(command, env))
            turns = [([], "Choose?"), ([], "Done.")]
            sandbox = SimpleNamespace(exec=AsyncMock(side_effect=[SimpleNamespace(stdout=transcript(*turns[:i]))
                                                                  for i in (1, 2)]))
            with patch.object(ClaudeCode, "run", new_callable=AsyncMock), \
                 patch.object(ClaudeCode, "exec_as_agent", new_callable=AsyncMock) as resume, \
                 patch("mda_sim_agent.simulate_reply", side_effect=["Default", "<stop>"]):
                instance = object.__new__(SimulatedUserClaudeCode)
                instance.__dict__.update(vars(agent))
                await instance.run("Setup", sandbox, None)
                resume.assert_awaited_once()
                self.assertIn("--resume " + SESSION, resume.await_args.args[1])
            log = json.loads((Path(tmp) / "interaction.json").read_text())
            self.assertEqual(log["stopped"], "simulated user stopped")
            self.assertEqual(len(log["turns"]), 4)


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
