"""Check the published Managed Agents instructions without running a coding agent."""

import re
import unittest
from pathlib import Path

from scripts.lint_skills import parse_frontmatter


ROOT = Path(__file__).resolve().parents[2]
SKILLS = ROOT / "skills"
NAME = "langchain-managed-agents"
RETIRED_NAMES = ("managed-deep-agents", "langchain-managed-deep-agents")


class ManagedAgentSkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.skill = (SKILLS / NAME / "SKILL.md").read_text(encoding="utf-8")

    def section(self, heading: str) -> str:
        match = re.search(rf"^### {re.escape(heading)}\s*$", self.skill, re.MULTILINE)
        self.assertIsNotNone(match, f"Missing onboarding section: {heading}")
        body = re.split(r"^#{1,3} ", self.skill[match.end():], maxsplit=1, flags=re.MULTILINE)[0]
        return " ".join(body.lower().split())

    def test_published_names_resolve_to_the_active_skill(self) -> None:
        self.assertEqual(parse_frontmatter(self.skill)["name"], NAME)
        stubs = [ROOT / "config/skills/managed-deep-agents", *(SKILLS / ".legacy" / name for name in RETIRED_NAMES)]
        for stub in stubs:
            with self.subTest(stub=stub):
                self.assertIn(f"--skill {NAME} ", (stub / "SKILL.md").read_text())

    def test_ask_before_setup_and_skip_known_choices(self) -> None:
        start = self.section("Starting a new agent")
        self.assertRegex(start, r"before running setup commands or writing files, ask [^.]+together")
        self.assertRegex(start, r"skip [^.]+already answered")
        questions, wait, _ = start.partition("wait for these choices")
        self.assertTrue(wait, "Wait for these choices before setup")
        self.assertRegex(questions, r"quickstart[^?]+or build your own[^?]*\?")
        self.assertRegex(questions, r"default model[^?]+or bring your own[^?]+key\?")
        self.assertIn("quickstart link alone doesn't select the example", start)
        self.assertIn("never ask for an api key in chat", start)
        self.assertIn("leave existing files alone", start)

    def test_resume_without_replacing_the_project(self) -> None:
        existing = self.section("Modifying an existing project")
        self.assertIn("match the project's existing layout", existing)
        self.assertIn("resume an existing or partial project", existing)
        self.assertIn("`agents.md`", existing)
        export = self.section("Working from a Studio export")
        self.assertIn("don't scaffold a replacement", export)

    def test_handoff_requires_consent_and_protects_secrets(self) -> None:
        handoff = self.section("Verify and hand off")
        self.assertIn("deploy only when explicitly requested", handoff)
        self.assertIn("keep secrets out of code and commits", handoff)
        self.assertIn("keep `.env` files out of version control", handoff)
        self.assertRegex(handoff, r"if deployment fails,[^.]+how to retry")
