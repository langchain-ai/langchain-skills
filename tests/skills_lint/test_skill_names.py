"""Published skill names must keep installing after renames and removals."""

import re
import unittest
from unittest.mock import patch

from scripts import check_skill_names


BASE = "a" * 40


class SkillNameTests(unittest.TestCase):
    def check(self, before: set[str], after: set[str]) -> None:
        with (
            patch.object(check_skill_names, "base_names", return_value=before),
            patch.object(check_skill_names, "head_names", return_value=after),
        ):
            check_skill_names.check(BASE)

    def test_deleted_skill_fails(self) -> None:
        with self.assertRaisesRegex(ValueError, "old-skill"):
            self.check({"old-skill", "kept"}, {"kept"})

    def test_old_path_stubs_have_installable_frontmatter(self) -> None:
        stubs = list((check_skill_names.ROOT / "config/skills").glob("*/SKILL.md"))
        self.assertTrue(stubs)
        for stub in stubs:
            with self.subTest(stub=stub.parent.name):
                frontmatter = re.match(r"---\n(.*?)\n---\n", stub.read_text(), re.DOTALL)
                self.assertIsNotNone(frontmatter)
                self.assertIn(f"name: {stub.parent.name}\n", frontmatter[1])
                self.assertRegex(frontmatter[1], r"(?m)^description: \S")

    def test_skill_moved_to_legacy_stub_passes(self) -> None:
        self.check({"old-skill"}, {"old-skill", "new-skill"})

    def test_reads_skills_and_legacy_stubs(self) -> None:
        self.assertEqual(
            check_skill_names.skill_names(
                [
                    "skills/active/SKILL.md",
                    "skills/.legacy/retired/SKILL.md",
                    "skills/active/references/notes.md",
                    "skills/README.md",
                ]
            ),
            {"active", "retired"},
        )


if __name__ == "__main__":
    unittest.main()
