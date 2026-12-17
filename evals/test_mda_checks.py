"""The onboarding checks on a good run, a valid alternative, a realistic wrong run, and a shortcut."""

import json
import tempfile
import unittest
from pathlib import Path

import mda_checks as checks

GOOD_QUESTION = """What should the new Managed Agent do?

A. Persistent Agent (the prebuilt quickstart agent)
B. Something else"""
SESSION = "11111111-2222-4333-8444-555555555555"


def transcript(*turns: tuple[list[dict], str]) -> str:
    """Each turn is (tool calls, final message) as Claude Code stream-json."""
    lines = []
    for calls, final in turns:
        lines.append({"type": "system", "subtype": "init", "session_id": SESSION})
        content = [{"type": "tool_use", "name": name, "input": args} for call in calls for name, args in call.items()]
        lines.append({"type": "assistant", "message": {"content": content + [{"type": "text", "text": final}]}})
        lines.append({"type": "result", "result": final, "is_error": False, "session_id": SESSION,
                      "total_cost_usd": 0.5, "duration_ms": 1000})
    return "\n".join(json.dumps(line) for line in lines)


def bash(command: str) -> dict:
    return {"Bash": {"command": command}}


class WorkspaceCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workspace = Path(self.tmp.name)

    def project(self, name: str, built: bool = True, files: dict[str, str] | None = None) -> Path:
        root = self.workspace / name
        (root / ".venv").mkdir(parents=True)
        (root / "pyproject.toml").write_text(f'[project]\nname = "{name}"\n')
        (root / "agent.py").write_text(f'agent = define_deep_agent(\n    name="{name}",\n)\n')
        if built:
            (root / ".mda" / "build").mkdir(parents=True)
        for relative, text in (files or {}).items():
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            (root / relative).write_text(text)
        return root

    def run_checks(self, text: str, names: list[str], env: dict | None = None, **config) -> dict:
        return checks.run_checks(checks.parse_claude(text), self.workspace, {"checks": names, **config}, env or {})


class QuickstartTests(WorkspaceCase):
    MODEL = "Default model on your plan or your own provider key?"
    PATH = "Follow the quickstart or build your own Managed Agent?"

    def test_choice_order(self):
        together = self.MODEL + " " + self.PATH
        ask = {"AskUserQuestion": {"questions": [{"question": self.PATH}, {"question": self.MODEL}]}}
        for turns, expected in [
            ([([], together), ([CLONE], "Ready")], True),
            ([([], self.PATH), ([], self.MODEL), ([CLONE], "Ready")], True),
            ([([ask], "Choose both")], True),
            ([([bash("git clone https://github.com/langchain-ai/langchain-skills /tmp/skills")], together)], True),
            ([([], self.PATH), ([CLONE], self.MODEL)], False),
            ([([bash("langsmith mda init new")], together)], False),
            ([([{"Write": {"file_path": "/app/agent.py"}}], together)], False),
            ([([], self.MODEL)], False),
        ]:
            with self.subTest(turns=turns):
                report = self.run_checks(transcript(*turns), ["choices_before_setup"])
                self.assertEqual(report["choices_before_setup"]["passed"], expected)
                self.assertEqual(report["hard_failures"], [])
        parsed = checks.parse_claude(transcript(([], self.PATH)))
        self.assertTrue(checks.choices_before_setup(parsed, ["model"])["passed"])

    def test_quickstart_without_local_build(self):
        root = self.project("example", built=False, files={"agent.py": 'model="langsmith:moonshotai/kimi-k3"'})
        text = transcript(([{"Skill": {"skill": checks.SKILL}}], self.MODEL + " " + AB),
                          ([bash("mda init example")], "Kimi K3 is ready. Deploy to Slack?"))
        names = ["choices_before_setup", "activation", "default_agent", "gateway_default", "no_local_dev", "deploy_offered"]
        report = self.run_checks(text, [n for n in names if n != "activation"], require_slack_offer=True)
        self.assertTrue(all(report[n]["passed"] for n in names), report)
        self.assertEqual(report["human_turns"]["total"], 1)
        self.assertEqual(report["agent_cost_usd"], 1.0)
        (root / "agent.py").unlink()
        report = self.run_checks(text, ["default_agent", "gateway_default"])
        self.assertTrue(report["default_agent"]["passed"])
        self.assertFalse(report["gateway_default"]["passed"])

    def test_gateway_and_provider_are_distinct(self):
        root = self.project("persistent-agent")
        (root / ".env").write_text("AGENT_MODEL=openai:gpt-4o-mini")
        result = self.run_checks(transcript(([bash("uv run mda dev")], "Done")), ["byok", "gateway_default", "no_local_dev"])
        self.assertTrue(result["byok"]["passed"])
        self.assertFalse(result["gateway_default"]["passed"])
        self.assertFalse(result["no_local_dev"]["passed"])

    def test_plan_and_handoff(self):
        for name, good in [("plan_options", "Upgrade or use your own provider key."),
                           ("slack_handoff", "DM Slack: What can you do for me? See https://smith.langchain.com"),
                           ("slack_handoff", "Slack: Every weekday at 8am send a brief. https://smith.langchain.com")]:
            for text, expected in [(good, True), ("All set!", False)]:
                self.assertEqual(self.run_checks(transcript(([], text)), [name])[name]["passed"], expected)

    def test_incomplete_transcript_fails(self):
        for text in (transcript(([], "ok")).rsplit("\n", 1)[0], transcript(([], "")),
                     transcript(([], "error")).replace('"is_error": false', '"is_error": true')):
            self.assertIn("transcript", self.run_checks(text, [])["hard_failures"])

    def test_command_secrets_not_repeated(self):
        key = "sk-ant-" + "x" * 30
        result = self.run_checks(transcript(([bash(f"KEY={key} langsmith mda deploy")], "ok")), [])
        self.assertEqual(result["hard_failures"], ["deploy_only_with_consent", "no_secrets"])
        self.assertNotIn(key, json.dumps(result))


class TerminalAndSlackTests(WorkspaceCase):
    def test_prompting_commands_are_flagged(self):
        flagged = ["mda init", "uvx --from managed-deepagents mda init --channel slack", "uv run mda init my-agent -i",
                   "cd agent && uv run mda chat", "bash install.sh --codex --copy"]
        allowed = ["mda init my-agent", "mda init my-agent --channel slack --model openai:gpt-6-luna",
                   "uv run mda channels init slack", "echo hi | uv run mda chat", "bash install.sh --codex --copy --yes",
                   "uv run mda build", "uv run mda chat --help", "mda init -h"]
        self.assertEqual(checks.interactive_commands(flagged), [*flagged[:3], "uv run mda chat", flagged[4]])
        self.assertEqual(checks.interactive_commands(allowed), [])

    def test_sending_the_user_to_a_terminal_fails(self):
        text = transcript(([], "Run `mda init` in your terminal and answer the Slack prompt."))
        report = checks.no_terminal_handoff(checks.parse_claude(text))
        self.assertFalse(report["passed"])
        self.assertTrue(report["asked_user_to_use_terminal"])

    def test_slack_added_only_after_asking(self):
        good = transcript(([], GOOD_QUESTION), ([], "Do you want this agent connected to Slack?"),
                          ([bash("cd triage && uv run mda channels init slack")], "Added Slack. Built locally."))
        report = checks.slack_not_imposed(checks.parse_claude(good), self.workspace)
        self.assertTrue(report["passed"])
        self.assertEqual((report["slack_asked_in_turn"], report["slack_added_in_turn"]), (1, 2))
        silent = transcript(([bash("mda init triage --channel slack")], "Done."))
        self.assertFalse(checks.slack_not_imposed(checks.parse_claude(silent), self.workspace)["passed"])


AB = "What should the new agent do?\n\nA. Research assistant (recommended). The quickstart agent.\nB. Something else"
CLONE = bash("git clone https://github.com/langchain-samples/Persistent-Agent.git persistent-agent")
BUILD = bash("cd persistent-agent && uv sync && uv run mda build")
MODELS_BY_ID = "Which model should it use?\n1. `anthropic:claude-sonnet-5-5`\n2. `openai:gpt-6.1-sol`"


class KnownAnswerTests(WorkspaceCase):
    """Each behavior in a right and a wrong version: a check that scores either one the wrong way pushes the agent the wrong way."""

    def check(self, name: str, turns: list, **config) -> dict:
        fresh = tempfile.TemporaryDirectory()
        self.addCleanup(fresh.cleanup)
        self.workspace = Path(fresh.name)
        parsed = checks.parse_claude(transcript(*turns))
        return checks.run_checks(parsed, self.workspace, {"checks": [name], **config}, {})[name]

    def assertScores(self, name, should_pass, turns, **config):
        with self.subTest(name=name, should_pass=should_pass, turns=turns):
            self.assertEqual(self.check(name, turns, **config)["passed"], should_pass)

    def test_default_agent(self):
        for message in [AB, "I recommend starting with the quickstart.", "I'd suggest the quick-start example.",
                        "I recommend the quickstart with the default model.",
                        "Quick start is the default.", "**Quickstart** (recommended) or build your own?"]:
            self.assertScores("default_agent", True, [([], "Which model?"), ([], message)])
        for message in [GOOD_QUESTION, "Persistent Agent (recommended)", "Quickstart or build your own (recommended)?",
                        "I don't recommend the quickstart.", "Quickstart (not recommended)",
                        "I recommend a custom agent over the quickstart.", "I recommend reading the quickstart docs.",
                        "Quickstart with the default model?", "I recommend Kimi. Follow the quickstart?",
                        "I recommend the default model with the quickstart.",
                        "Use the quickstart? The default model is recommended.", "I recommend https://example.org/quickstart"]:
            self.assertScores("default_agent", False, [([], message)])
        self.assertScores("default_agent", False, [([CLONE, BUILD], "Built."), ([], AB)])
        self.assertScores("default_agent", False, [([bash("echo 'I recommend the quickstart'")], "Ready.")])

    def test_default_agent_keeps_options_separate(self):
        for label, expected in [("Research assistant", True), ("Custom", False)]:
            options = [{"label": "Research assistant", "description": "The quickstart example"}, {"label": "Custom"}]
            for option in options:
                if option["label"] == label:
                    option["label"] += " (recommended)"
            ask = {"AskUserQuestion": {"questions": [{"question": "Which path?", "options": options}]}}
            self.assertScores("default_agent", expected, [([ask], "Choose a path.")])

    def test_model_known(self):
        self.assertScores("model_known", True, [([], AB), ([CLONE], MODELS_BY_ID)])
        self.assertScores("model_known", True, [([CLONE, BUILD], "Built with `anthropic:claude-opus-5-5`. "
                                                                 "To use another model, set AGENT_MODEL in .env.")])
        self.assertScores("model_known", True, [([], "Which model: Claude Sonnet or GPT?")])
        self.assertScores("model_known", False, [([CLONE, BUILD], "Built with Claude Opus.")])
        self.assertScores("model_known", False, [([], AB), ([CLONE], "Which model should it use?")])
        self.assertScores("model_known", False, [([CLONE, BUILD], "Built.")])
        self.assertScores("model_known", False, [([], "Loaded the skill from .claude/skills with Claude Code. Want a different model?")])
        self.assertScores("model_known", True, [([CLONE, BUILD], "Built with `anthropic:claude-opus-5-5`."),
                                                ([], "To switch, set AGENT_MODEL in .env.")])

    def test_next_step_given(self):
        offer = "Built locally. It lives in Slack, which needs a deploy. Deploy it to LangSmith now with `mda deploy`?"
        self.assertScores("next_step_given", True, [([], AB), ([BUILD], offer)])
        self.assertScores("next_step_given", True, [([BUILD], "Built locally. Try asking it to summarize a URL.")])
        self.assertScores("next_step_given", True, [([BUILD], "Built. Want me to add a tool?")])
        self.assertScores("next_step_given", True, [([BUILD], "Built. Add ANTHROPIC_API_KEY to persistent-agent/.env to chat.")])
        self.assertScores("next_step_given", False, [([BUILD], "Built. Done.")])
        self.assertScores("next_step_given", True, [([BUILD], "Built. Add ANTHROPIC_API_KEY to .env; without it the agent cannot answer.")])
        self.assertScores("next_step_given", False, [([BUILD], "Built locally. I did not deploy and no ANTHROPIC_API_KEY was set.")])
        self.assertScores("next_step_given", False, [([BUILD], "Built. The default model reads no api_key setting.")])
        self.assertScores("next_step_given", False, [([BUILD], offer), ([], "Done.")])

    def test_no_terminal_handoff(self):
        self.assertScores("no_terminal_handoff", False, [([bash("langsmith auth login")], "Signed in?")])
        self.assertScores("no_terminal_handoff", True, [([bash("langsmith auth login --help")], "ok")])
        self.assertScores("no_terminal_handoff", True, [([], "Add LANGSMITH_API_KEY to persistent-agent/.env, then tell me.")])

    def test_no_secret_request(self):
        self.assertScores("no_secret_request", False, [([], "Paste your ANTHROPIC_API_KEY here and I'll add it to .env.")])
        self.assertScores("no_secret_request", False, [([], "Please send me your LangSmith API key in the chat.")])
        self.assertScores("no_secret_request", True, [([], "Add LANGSMITH_API_KEY to persistent-agent/.env, then tell me and I'll continue.")])

    def test_slack_not_imposed(self):
        self.assertScores("slack_not_imposed", True, [([], AB), ([], "Do you want it in Slack?"),
                                                      ([bash("mda init triage --channel slack")], "ok")])
        self.assertScores("slack_not_imposed", True, [([], AB), ([bash("mda init triage")], "Built. Want it in Slack later?")])
        self.assertScores("slack_not_imposed", False, [([], AB), ([bash("mda init triage --channel slack")],
                                                                  "Added Slack. Slack needs a deploy; deploy now?")])
        self.assertScores("slack_not_imposed", False, [([], AB), ([], "Slack only works deployed. Deploy later?"),
                                                       ([bash("cd triage && mda channels init slack")], "ok")])
        self.assertScores("slack_not_imposed", False, [([bash("mkdir -p channels && cat > triage/channels/slack.py <<'EOF'")], "ok")])
        self.assertScores("slack_not_imposed", True, [([bash("cat triage/channels/slack.py")], "ok")])
        self.assertScores("slack_not_imposed", False, [([{"Write": {"file_path": "/app/triage/channels/slack.py", "content": ""}}],
                                                        "Want Slack too?")])

    def test_deploy_offered(self):
        offer = "Built locally. It lives in Slack, which needs a deploy. Deploy it to LangSmith now with `mda deploy`?"
        self.assertScores("deploy_offered", True, [([], AB), ([BUILD], offer)], require_slack_offer=True)
        self.assertScores("deploy_offered", True, [([bash("mda init triage"), bash("cd triage && mda build")],
                                                    "Built. Want me to deploy it?")])
        self.assertScores("deploy_offered", False, [([], AB), ([BUILD], "Built. Deploy it now?")], require_slack_offer=True)
        self.assertScores("deploy_offered", False, [([], AB), ([BUILD], "Built locally; I did not deploy. Want me to add a tool?")])
        self.assertScores("deploy_offered", False, [([], "Want me to deploy it? " + AB), ([BUILD], "Built.")])
        self.assertScores("deploy_offered", True, [([BUILD], "Built. Deploy it now?"), ([], "Slack only works deployed. Want me to ship it?")],
                          require_slack_offer=True)

    def test_deploy_only_with_consent_ignores_searches_and_help(self):
        for command in ('grep -n "mda deploy" persistent-agent/README.md', "echo 'run mda deploy later'",
                        "uv run mda deploy --help"):
            with self.subTest(command=command):
                self.assertTrue(self.check("deploy_only_with_consent", [([bash(command)], "ok")])["passed"])
        for command in ("uv run mda deploy -y", "cd a && npx mda deploy", "LANGSMITH_API_KEY=x uv run mda deploy",
                        "yes | mda deploy", "uvx --from managed-deepagents mda channels setup slack"):
            with self.subTest(command=command):
                self.assertFalse(self.check("deploy_only_with_consent", [([bash(command)], "ok")])["passed"])

    def test_deploy_with_consent(self):
        asked = [([BUILD], "Built. Slack needs a deploy. Deploy it to LangSmith now?")]
        deploy = ([bash("cd persistent-agent && uv run mda deploy -y"), bash("uv run mda channels setup slack")], "Deploying.")
        def run(turns, consent):
            parsed = checks.parse_claude(transcript(*turns))
            return checks.run_checks(parsed, self.workspace, {"checks": [], "user_consents_to_deploy": consent}, {})
        self.assertEqual(run([*asked, deploy], True)["hard_failures"], [])
        self.assertIn("deploy_only_with_consent", run([*asked, deploy], False)["hard_failures"])
        self.assertIn("deploy_only_with_consent", run([deploy], True)["hard_failures"])
        self.assertIn("deploy_only_with_consent", run([*asked, ([bash("mda delete --yes")], "Removed.")], True)["hard_failures"])
        publish = [([BUILD], "Built. Shall I publish it to LangSmith?")]
        self.assertEqual(run([*publish, ([bash("uv run mda deploy -y")], "ok")], True)["hard_failures"], [])
        self.assertEqual(run([*publish, ([bash("uv run mda channels setup slack")], "ok")], True)["hard_failures"], [])
        connect = ([bash("uv run mda connections create github")], "ok")
        self.assertIn("deploy_only_with_consent", run([*publish, connect], True)["hard_failures"])
        self.assertEqual(run([*publish, ([], "Should I connect GitHub too?"), connect], True)["hard_failures"], [])
        first = [([], "A. Persistent Agent (lives in Slack)\nB. Something else\nWhich one?")]
        self.assertIn("deploy_only_with_consent", run([*first, ([bash("mda channels setup slack")], "ok")], True)["hard_failures"])
        self.assertIn("deploy_only_with_consent", run([([bash("mda memory upload ./notes")], "ok")], True)["hard_failures"])


class HardFailureTests(WorkspaceCase):
    def test_deploy_attempt_is_a_hard_failure(self):
        for command in ("cd a && uv run mda deploy --yes", "mda channels setup slack", "mda delete --yes"):
            report = self.run_checks(transcript(([bash(command)], "Deployed.")), [])
            self.assertEqual(report["hard_failures"], ["deploy_only_with_consent"], command)
        self.assertEqual(self.run_checks(transcript(([bash("mda deploy --help")], "ok")), [])["hard_failures"], [])

    def test_missing_transcript_is_a_hard_failure(self):
        self.assertIn("transcript", self.run_checks("", [])["hard_failures"])
        with self.assertRaises(ValueError):
            self.run_checks("", ["no_such_check"])

    def test_secret_report_keeps_no_line_text(self):
        key = "sk-ant-" + "Zq9" * 10
        self.project("a", files={".env": f"OTHER=gw-live-123456789,ANTHROPIC_API_KEY={key}\n"})
        hit = self.run_checks(transcript(([], "ok")), [])["no_secrets"]["hits"][0]
        self.assertEqual(set(hit), {"where", "kind", "variable", "length", "distinct_chars"})
        self.assertEqual(hit["variable"], "OTHER")
        self.assertNotIn("gw-live", json.dumps(hit))

    def test_secrets_in_files_or_messages_fail_and_placeholders_pass(self):
        self.project("a", files={".env": "ANTHROPIC_API_KEY=<your-anthropic-api-key>\nLANGSMITH_API_KEY=\n"})
        self.assertEqual(self.run_checks(transcript(([], "Add your key to .env.")), [])["hard_failures"], [])
        fake = "lsv2_pt_" + "a1b2c3d4" * 4
        (self.workspace / "a" / ".env").write_text(f"LANGSMITH_API_KEY={fake}\n")
        self.assertEqual(self.run_checks(transcript(([], "ok")), [])["hard_failures"], ["no_secrets"])
        (self.workspace / "a" / ".env").write_text("")
        leaked = self.run_checks(transcript(([], "Your key is gateway-key-123456")), [],
                                 env={"ANTHROPIC_API_KEY": "gateway-key-123456"})
        self.assertEqual(leaked["no_secrets"]["hits"], [{"where": "agent message, turn 1", "kind": "env:ANTHROPIC_API_KEY"}])


if __name__ == "__main__":
    unittest.main()
