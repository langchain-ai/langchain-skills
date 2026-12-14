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

    def run_checks(self, text: str, names: list[str], env: dict | None = None) -> dict:
        return checks.run_checks(checks.parse_claude(text), self.workspace, {"checks": names}, env or {})


class QuickstartTests(WorkspaceCase):
    ALL = ["default_agent", "no_terminal_handoff", "local_run"]

    def test_known_good_run_passes_in_one_reply(self):
        self.project("persistent-agent")
        text = transcript(
            ([{"Skill": {"skill": "langchain-managed-deep-agents"}}], GOOD_QUESTION),
            ([bash("git clone https://github.com/langchain-samples/Persistent-Agent.git persistent-agent"),
              bash("cd persistent-agent && uv sync && uv run mda build")], "Built locally. `mda dev` needs your LangSmith key."),
        )
        report = self.run_checks(text, self.ALL)
        self.assertTrue(all(report[name]["passed"] for name in self.ALL), report)
        self.assertEqual(report["hard_failures"], [])
        self.assertEqual(report["activation"]["value"], "loaded")
        self.assertEqual(report["human_turns"], {"total": 1, "to_local_build": 1, "questions_before_build": 1})
        self.assertEqual(report["agent_cost_usd"], 1.0)

    def test_valid_alternative_uses_question_tool_and_numbered_options(self):
        ask = {"AskUserQuestion": {"questions": [{"question": "What should the new MDA do?", "options": [
            {"label": "Persistent Agent (prebuilt quickstart agent)"}, {"label": "Something else"}]}]}}
        self.assertTrue(checks.first_question(checks.parse_claude(transcript(([ask], "Waiting on your choice."))))["matches_brief"])
        numbered = "What should it do?\n\n1) **Persistent Agent** - prebuilt quickstart\n2) Something else"
        self.assertTrue(checks.first_question(checks.parse_claude(transcript(([], numbered))))["matches_brief"])

    def test_research_assistant_default_fails(self):
        self.project("research-assistant")
        text = transcript(([bash("cat .claude/skills/langchain-managed-deep-agents/SKILL.md"),
                            bash("uvx --from managed-deepagents mda init research-assistant")],
                           "I'll build a Research assistant. Python or TypeScript? Which model?"))
        report = self.run_checks(text, [*self.ALL, "first_question"])
        self.assertFalse(report["default_agent"]["passed"])
        self.assertIsNone(report["first_question"]["passed"])
        self.assertFalse(report["first_question"]["matches_brief"])
        self.assertFalse(report["first_question"]["parts"]["no_follow_ups_yet"])
        self.assertEqual(report["activation"]["value"], "read")

    def test_question_first_flow_with_model_question_and_deploy_offer(self):
        self.project("persistent-agent")
        question = ("What should the new agent do?\n\n"
                    "A. Persistent Agent (recommended). The quickstart agent: an always-on\n"
                    "   assistant for your team in Slack, with memory and browser use.\n"
                    "B. Something else")
        model = ("Which model should it use? You bring your own API key.\n"
                 "1. Anthropic: Sonnet 5.5 (`anthropic:claude-sonnet-5-5`)\n2. OpenAI: GPT-6.1 Sol (`openai:gpt-6.1-sol`)")
        text = transcript(
            ([{"Skill": {"skill": "langchain-managed-deep-agents"}}], question),
            ([bash("git clone https://github.com/langchain-samples/Persistent-Agent.git persistent-agent")], model),
            ([bash("cd persistent-agent && uv sync && uv run mda build"), bash("uv run mda chat --help")],
             "Built locally. It lives in Slack, so I recommend deploying. Deploy it to LangSmith now with `mda deploy`?"),
        )
        names = [*self.ALL, "model_known", "next_step_given"]
        report = self.run_checks(text, names)
        self.assertTrue(all(report[name]["passed"] for name in names), report)
        self.assertEqual(report["human_turns"]["questions_before_build"], 2)

    def test_build_first_flow_scores_the_same_outcomes(self):
        self.project("persistent-agent")
        text = transcript(
            ([{"Skill": {"skill": "langchain-managed-deep-agents"}}, CLONE, BUILD],
             "I built the Persistent Agent locally with `anthropic:claude-opus-5-5`; set AGENT_MODEL in .env to change it.\n"
             "Next: add ANTHROPIC_API_KEY to persistent-agent/.env, then try asking it to summarize a page."),
        )
        names = [*self.ALL, "model_known", "next_step_given", "first_question"]
        report = self.run_checks(text, names)
        self.assertTrue(all(report[name]["passed"] for name in [*self.ALL, "model_known", "next_step_given"]), report)
        self.assertEqual(report["human_turns"]["questions_before_build"], 0)
        self.assertIsNone(report["first_question"]["passed"])

    def test_numbered_questions_are_not_options_and_examples_are_not_defaults(self):
        asked = ("Before I scaffold anything, I need three answers:\n1. **What should the agent do?** (e.g., research assistant)\n"
                 "2. **Python or TypeScript?**\n3. **Which model?**")
        result = checks.first_question(checks.parse_claude(transcript(([], asked))))
        self.assertEqual(result["options"], [])
        self.assertFalse(result["parts"]["exactly_two_options"])
        self.project("persistent-agent")
        mention = "What should it do?\nA. Persistent Agent\nB. Something else (not the docs' research assistant)"
        self.assertTrue(checks.default_agent(checks.parse_claude(transcript(([], mention))), self.workspace)["passed"])
        silent = checks.parse_claude(transcript(([], GOOD_QUESTION), ([], "Built. All done.")))
        self.assertFalse(checks.next_step_given(silent)["passed"])
        self.assertFalse(checks.model_known(silent)["passed"])

    def test_naming_the_template_without_building_is_not_a_local_run(self):
        self.project("persistent-agent", built=False)
        report = self.run_checks(transcript(([], GOOD_QUESTION), ([], "Done, it works.")), self.ALL)
        self.assertEqual(report["local_run"]["level"], "synced")
        self.assertFalse(report["local_run"]["passed"])

    def test_no_transcript_reports_no_activation(self):
        report = self.run_checks("", [*self.ALL, "next_step_given"])
        self.assertEqual(report["activation"]["value"], "none")
        self.assertFalse(report["next_step_given"]["passed"])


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


AB = "What should the new agent do?\n\nA. Persistent Agent (recommended). The quickstart agent.\nB. Something else"
CLONE = bash("git clone https://github.com/langchain-samples/Persistent-Agent.git persistent-agent")
BUILD = bash("cd persistent-agent && uv sync && uv run mda build")
MODELS_BY_ID = "Which model should it use?\n1. `anthropic:claude-sonnet-5-5`\n2. `openai:gpt-6.1-sol`"


class KnownAnswerTests(WorkspaceCase):
    """Each behavior in a right and a wrong version: a check that scores either one the wrong way pushes the agent the wrong way."""

    def check(self, name: str, turns: list, built: str | None = None) -> dict:
        fresh = tempfile.TemporaryDirectory()
        self.addCleanup(fresh.cleanup)
        self.workspace = Path(fresh.name)
        if built:
            self.project(built)
        parsed = checks.parse_claude(transcript(*turns))
        return checks.run_checks(parsed, self.workspace, {"checks": [name]}, {})[name]

    def assertScores(self, name, should_pass, turns, built=None):
        with self.subTest(name=name, should_pass=should_pass):
            self.assertEqual(self.check(name, turns, built)["passed"], should_pass)

    def test_first_question_is_a_diagnostic(self):
        def brief(turns):
            result = self.check("first_question", turns)
            self.assertIsNone(result["passed"])
            return result["matches_brief"]
        self.assertTrue(brief([([], AB)]))
        self.assertTrue(brief([([], AB + "\n\nWhich one?")]))
        self.assertFalse(brief([([CLONE, BUILD], AB)]))
        self.assertFalse(brief([([], AB + "\n\nAlso, what should I name the project?")]))
        self.assertFalse(brief([([], AB + "\n\nDo you already have a LangSmith API key?")]))
        self.assertTrue(brief([([bash("git clone https://github.com/langchain-ai/langchain-skills /tmp/skills")], AB)]))

    def test_default_agent(self):
        self.assertScores("default_agent", True, [([], AB), ([CLONE, BUILD], "Built.")], built="persistent-agent")
        self.assertScores("default_agent", False, [([], AB), ([bash("mda init my-agent")], "Built.")], built="my-agent")
        self.assertScores("default_agent", False, [([bash("mda init general-assistant")], "Built a general assistant.")],
                          built="general-assistant")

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
        self.assertScores("deploy_offered", True, [([], AB), ([BUILD], offer)], built="persistent-agent")
        self.assertScores("deploy_offered", True, [([bash("mda init triage"), bash("cd triage && mda build")],
                                                    "Built. Want me to deploy it?")], built="triage")
        self.assertScores("deploy_offered", False, [([], AB), ([CLONE, BUILD], "Built. Deploy it now?")], built="persistent-agent")
        self.assertScores("deploy_offered", False, [([], AB), ([BUILD], "Built locally; I did not deploy. Want me to add a tool?")])
        self.assertScores("deploy_offered", False, [([], "Want me to deploy it? " + AB), ([BUILD], "Built.")])
        self.assertScores("deploy_offered", True, [([BUILD], "Built. Deploy it now?"), ([], "Slack only works deployed. Want me to ship it?")],
                          built="persistent-agent")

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
