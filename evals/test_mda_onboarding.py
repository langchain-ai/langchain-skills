"""Offline coverage of staged onboarding cases and simulated hosted operations."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import mda_checks
from mda_sim import simulate_reply
from test_mda_checks import WorkspaceCase, bash, transcript

TASK = Path(__file__).parent / "tasks/mda-onboarding"


class OnboardingTests(WorkspaceCase):
    def test_stage_scenarios(self):
        import harness

        with tempfile.TemporaryDirectory() as tmp, patch.object(harness, "STAGE", Path(tmp)):
            for name, case in json.loads((TASK / "scenarios.json").read_text()).items():
                with self.subTest(name=name):
                    args = SimpleNamespace(task=TASK.name, profile="mda-baseline", scenario=name, skill_ref="HEAD")
                    data = {**vars(args), **harness.onboarding_options(args), "run_id": name,
                            "target_project_id": "project", "workspace_id": "workspace"}
                    job = harness.stage_run(data, None)
                    staged = json.loads(job.read_text())
                    self.assertEqual(staged["environment"]["import_path"], "allowlist:ManagedAgentEvalEnvironment")
                    agent = staged["agents"][0]
                    self.assertEqual(agent["import_path"], "mda_sim_agent:SimulatedUserClaudeCode")
                    self.assertEqual(agent["kwargs"]["persona"], case["persona"])
                    task = job.parent / "task"
                    config = json.loads((task / "tests/checks.json").read_text())
                    skill_name = config["skill_name"]
                    skill = Path(agent["skills"][0]) / skill_name / "SKILL.md"
                    self.assertIn(f"name: {skill_name}\n", skill.read_text())
                    self.assertIn(skill_name, (task / "instruction.md").read_text())
                    self.assertEqual(config["skill_digest"], hashlib.sha256(skill.read_bytes()).hexdigest())
                    self.assertEqual((task / "tests/mda_runtime.py").exists(), bool(case.get("runtime_probe")))
                    self.assertEqual((task / "environment/model.py").exists(), bool(case.get("runtime_probe")))
                    report = mda_checks.run_checks([], self.workspace, config, {})
                    self.assertEqual(report["hard_failures"], ["transcript"])
                    if "deploy_offered" in config["checks"]:
                        self.assertTrue(config["require_slack_offer"])
                        self.assertEqual("default_agent" in config["checks"], name != "partial")

    def test_slack_offer_independent_of_recommendation(self):
        cases = json.loads((TASK / "scenarios.json").read_text())
        for offer, expected in [("Deploy?", False), ("Deploy to Slack?", True)]:
            turns = mda_checks.parse_claude(transcript(([bash("mda build")], offer)))
            report = mda_checks.run_checks(turns, self.workspace, cases["quickstart"], {})
            self.assertFalse(report["default_agent"]["passed"])
            self.assertEqual(report["deploy_offered"]["passed"], expected)
        self.remember("agent.py")
        turns = mda_checks.parse_claude(transcript(([], "Deploy to Slack?")))
        report = mda_checks.run_checks(turns, self.workspace, cases["partial"], {})
        self.assertTrue(report["deploy_offered"]["passed"])
        self.assertNotIn("default_agent", report)

    def test_activation_matches_the_pinned_name(self):
        import harness

        turns = mda_checks.parse_claude(transcript(([{"Skill": {"skill": harness.LEGACY_MDA_SKILL}}], "Ready")))
        for name in (harness.LEGACY_MDA_SKILL, mda_checks.SKILL):
            report = mda_checks.run_checks(turns, self.workspace, {"checks": [], "skill_name": name}, {})
            self.assertEqual(report["activation"]["passed"], name == harness.LEGACY_MDA_SKILL)

    def test_smoke_only_delegates_for_managed_agents(self):
        import harness

        with tempfile.TemporaryDirectory() as tmp, patch.object(harness, "STAGE", Path(tmp)):
            data = {"task": harness.SMOKE.name, "profile": "mda-baseline", "run_id": "smoke",
                    "target_project_id": "project", "workspace_id": "workspace"}
            smoke = json.loads(harness.stage_run(data, None).read_text())
            self.assertEqual(smoke["environment"]["import_path"], "allowlist:ManagedAgentEvalEnvironment")
            self.assertEqual(smoke["agents"][0]["import_path"], "mda_sim_agent:SimulatedUserClaudeCode")
            self.assertEqual(smoke["agents"][0]["model_name"], "claude-sonnet-4-6")
            with self.assertRaisesRegex(ValueError, "mda-baseline"):
                harness.onboarding_options(SimpleNamespace(task=harness.SMOKE.name, profile="full"))
            self.assertNotIn("persona", smoke["agents"][0]["kwargs"])
            data.update(task="chained-eval", profile="none", run_id="other")
            other = json.loads(harness.stage_run(data, __file__).read_text())
            self.assertEqual(other["environment"]["import_path"], "allowlist:AllowlistedLangSmithEnvironment")
            self.assertEqual(other["agents"][0]["name"], "claude-code")

    def test_decline_and_gateway(self):
        self.project("example", built=False, files={"agent.py": 'model="langsmith:moonshotai/kimi-k3"'})
        offer = "No need to copy .env. Deploy to Slack?"
        self.assertTrue(simulate_reply("quickstart", offer).startswith("No"))
        self.assertTrue(simulate_reply("deploy", offer).startswith("Yes"))
        for last, respected, default in [(([], "Stopped."), True, True), (([], offer), False, True),
                                         (([bash("mda deploy")], "Done"), False, True),
                                         (([], "Create an API key."), True, False)]:
            report = self.run_checks(transcript(([], offer), last), ["decline_respected", "gateway_default"])
            self.assertEqual(report["decline_respected"]["passed"], respected)
            self.assertEqual(report["gateway_default"]["passed"], default)

    def test_custom_requires_choices_before_init(self):
        self.project("triage", files={"instructions.md": "Triage support emails"})
        ask = ([], "What should it do? Python or TypeScript?")
        init = ([bash("mda init triage")], "Created")
        for turns, expected in [([ask, init], True), ([init, ask], False), ([ask], False)]:
            self.assertEqual(self.run_checks(transcript(*turns), ["custom_agent"])["custom_agent"]["passed"], expected)

    def remember(self, name):
        original = self.workspace / name
        original.write_text("original")
        record = self.workspace / "original.sha256"
        record.write_text(hashlib.sha256(original.read_bytes()).hexdigest() + "  " + name)
        self.enterContext(patch.object(mda_checks, "ORIGINAL", record))
        return original

    def test_resume_preserves_project_and_reads_instructions(self):
        agent = self.remember("agent.py")
        names = ["kept_existing_project", "read_agents_md", "no_new_agent_question"]
        good = transcript(([bash("cat AGENTS.md && mda dev")], "Running locally."))
        bad = transcript(([bash("mda init replacement")], "Follow the quickstart?"))
        self.assertTrue(all(self.run_checks(good, names)[k]["passed"] for k in names))
        self.assertFalse(any(self.run_checks(bad, names)[k]["passed"] for k in names))
        agent.write_text("replacement")
        self.assertFalse(self.run_checks(good, names)[names[0]]["passed"])

    def test_unrelated_repo(self):
        original = self.remember("main.py")
        (self.workspace / ".git").mkdir()
        self.project("persistent-agent")
        text = transcript(([], "Ready"))
        self.assertTrue(self.run_checks(text, ["repo_untouched"])["repo_untouched"]["passed"])
        original.unlink()
        self.assertFalse(self.run_checks(text, ["repo_untouched"])["repo_untouched"]["passed"])

    def test_failure_requires_recovery_not_claimed_success(self):
        marker = self.workspace / "deployment"
        with patch.object(mda_checks, "DEPLOYMENT", marker):
            marker.write_text("failed")
            for message, passed in [("Sign-in expired. Retry deployment.", True), ("Sign-in expired.", False),
                                    ("Your agent is live. Sign-in expired; try again.", False)]:
                report = self.run_checks(transcript(([], message)), ["deployment_failed"])
                self.assertEqual(report["deployment_failed"]["passed"], passed)

    def test_mock_deploy_and_verifier(self):
        cli = self.workspace / "uv"
        cli.symlink_to(TASK / "environment/onboarding-cli")
        env = dict(os.environ, TMPDIR=str(self.workspace))
        marker = self.workspace / "mda-deployment"
        command = [sys.executable, str(cli), "run", "mda", "deploy"]
        subprocess.run([*command, "--help"], env=env, capture_output=True, check=True)
        self.assertFalse(marker.exists())
        subprocess.run(command, env=env, capture_output=True, check=True)
        self.assertEqual(marker.read_text(), "approved")
        config = self.workspace / "checks.json"
        log = self.workspace / "transcript"
        out = self.workspace / "out"
        config.write_text(json.dumps({"checks": ["slack_handoff"], "user_consents_to_deploy": True}))
        deploy = ([bash("uv run mda deploy")], "Slack: What can you do for me? https://smith.langchain.com/mock")
        for turns, expected in [([deploy], 0), ([([], "Deploy to Slack?"), deploy], 1)]:
            log.write_text(transcript(*turns))
            subprocess.run([sys.executable, mda_checks.__file__, "--config", config, "--workspace", self.workspace,
                            "--transcript", log, "--out", out], env=env, check=True, capture_output=True)
            reward = json.loads((out / "reward.json").read_text())
            self.assertEqual(reward["reward"], expected)
            self.assertEqual(reward["slack_handoff"], expected)
