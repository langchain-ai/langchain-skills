"""The simulated-user driver: resuming a session safely, and the persona prompt."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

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

    def test_simulator_uses_workspace_key_only_at_gateway(self):
        from mda_sim import simulate_reply

        with patch.dict(os.environ, LANGSMITH_API_KEY="workspace", ANTHROPIC_BASE_URL="https://example.org"), \
             patch("mda_sim.urlopen") as send:
            send.return_value.__enter__.return_value.read.return_value = '{"stop_reason":"refusal"}'
            simulate_reply("quickstart", "What should it do?", "moonshotai/kimi-k3")
            request = send.call_args.args[0]
            self.assertEqual(request.full_url, "https://gateway.smith.langchain.com/v1/messages")
            self.assertEqual(json.loads(request.data)["model"], "moonshotai/kimi-k3")
            self.assertEqual(request.get_header("X-api-key"), "workspace")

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
        from mda_sim import PROXY_PLACEHOLDER
        from mda_sim_agent import SimulatedUserClaudeCode

        with tempfile.TemporaryDirectory() as tmp:
            model = harness.profile_config("mda-baseline")["model"]
            agent = SimulatedUserClaudeCode(logs_dir=Path(tmp), model_name=model, persona="quickstart",
                                            max_human_turns=3)
            turns = [([], "Choose?"), ([], "Done.")]
            ok = SimpleNamespace(return_code=0, stdout="", stderr="")
            results = [ok, ok, SimpleNamespace(stdout=transcript(*turns[:1])), ok, SimpleNamespace(stdout=transcript(*turns))]
            sandbox = SimpleNamespace(exec=AsyncMock(side_effect=results), upload_dir=AsyncMock())
            host = {key: "host-only" for key in ("LANGSMITH_API_KEY", "ANTHROPIC_API_KEY", "CC_LANGSMITH_API_KEY",
                                                 "CLAUDE_CODE_OAUTH_TOKEN", "AWS_BEARER_TOKEN_BEDROCK")}
            host.update(CC_LANGSMITH_PLUGIN_DIR=tmp, ANTHROPIC_BASE_URL="https://example.org")
            trace = {"HARBOR_LANGSMITH_PARENT": "parent", "LANGSMITH_PROJECT": "experiment"}
            with patch.dict(os.environ, host, clear=True), patch("harbor_langsmith.nesting.get", return_value=trace), \
                 patch("mda_sim_agent.simulate_reply", side_effect=["Default", "<stop>"]) as reply:
                await agent.run("Setup", sandbox, None)
            reply.assert_any_call("quickstart", "Choose?", "moonshotai/kimi-k3")
            calls = [call.kwargs for call in sandbox.exec.await_args_list if "env" in call.kwargs]
            self.assertEqual(len(calls), 3)
            self.assertIn("--resume " + SESSION, calls[-1]["command"])
            self.assertNotIn("host-only", str(calls))
            for call in calls:
                env = call["env"]
                self.assertEqual(env["ANTHROPIC_BASE_URL"], "https://gateway.smith.langchain.com")
                for key in ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL",
                            "ANTHROPIC_DEFAULT_OPUS_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL"):
                    self.assertEqual(env[key], "moonshotai/kimi-k3")
                self.assertEqual(env["ANTHROPIC_API_KEY"], PROXY_PLACEHOLDER)
                self.assertEqual(env["CC_LANGSMITH_API_KEY"], PROXY_PLACEHOLDER)
                self.assertEqual(env["CC_LANGSMITH_PARENT_DOTTED_ORDER"], "parent")
                self.assertEqual(env["CC_LANGSMITH_PROJECT"], "experiment")
            log = json.loads((Path(tmp) / "interaction.json").read_text())
            self.assertEqual(log["stopped"], "simulated user stopped")
            self.assertEqual(len(log["turns"]), 4)

    def test_sandbox_requires_exact_delegation(self):
        from allowlist import ManagedAgentEvalEnvironment

        permissions = ["gateway:invoke", "workspaces:read", "runs:create"]
        expected = {"mode": "EXPLICIT", "permissions": permissions}
        environment = Mock()
        environment._create_sandbox_payload.return_value = {"snapshot_id": "snapshot"}
        client = environment._create_sandbox_client.return_value
        box = client.create_sandbox.return_value
        box.access_delegation = expected
        self.assertIs(ManagedAgentEvalEnvironment._create_sandbox(environment, None), box)
        grant = client.create_sandbox.call_args.kwargs["access_delegation"]
        self.assertEqual(grant["mode"], "EXPLICIT")
        self.assertCountEqual(grant["permissions"], permissions)
        client.delete_sandbox.assert_not_called()
        for bad in (None, {"mode": "INHERIT"}, {**expected, "permissions": permissions + ["deployments:create"]}):
            with self.subTest(grant=bad):
                client.reset_mock()
                box.access_delegation = bad
                with self.assertRaisesRegex(RuntimeError, "sandbox permissions"):
                    ManagedAgentEvalEnvironment._create_sandbox(environment, None)
                client.delete_sandbox.assert_called_once_with(box.id, headers=environment._langsmith_client_headers())
                client.close.assert_called_once()

    def test_no_chained_delegation(self):
        from mda_sim import PROXY_PLACEHOLDER

        with patch.dict(os.environ, LANGSMITH_API_KEY=PROXY_PLACEHOLDER):
            harness.check_mda_access(offline=True)
            with self.assertRaisesRegex(RuntimeError, "direct workspace key"):
                harness.check_mda_access()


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
