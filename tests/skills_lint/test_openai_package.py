"""The OpenAI directory ZIP connects one MCP server and carries the plugin."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts import build_openai_package


class OpenAIPackageTests(unittest.TestCase):
    def build(self, **kwargs: str) -> zipfile.ZipFile:
        output = Path(tempfile.mkdtemp()) / "plugin.zip"
        build_openai_package.build(output, **kwargs)
        archive = zipfile.ZipFile(output)
        self.addCleanup(archive.close)
        return archive

    def test_package_keeps_only_the_docs_server(self) -> None:
        archive = self.build()
        servers = json.loads(archive.read("mcp.json"))["mcpServers"]
        self.assertEqual(list(servers), ["langchain-docs"])
        self.assertEqual(servers["langchain-docs"]["extensions"]["com.openai"]["auth"], {"type": "none"})

    def test_package_has_the_manifest_skills_and_icon(self) -> None:
        names = set(self.build().namelist())
        self.assertIn("plugin.json", names)
        self.assertIn("assets/icon.png", names)
        self.assertTrue(any(name.startswith("skills/") and name.endswith("/SKILL.md") for name in names))
        self.assertFalse(any(name.startswith(".") for name in names))

    def test_manifest_has_the_review_test_case_counts(self) -> None:
        manifest = json.loads(self.build().read("plugin.json"))
        cases = manifest["extensions"]["com.openai"]["review"]["test_cases"]
        self.assertEqual((len(cases["positive"]), len(cases["negative"])), (5, 3))

    def test_unknown_server_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "no server named"):
            self.build(server="missing")


if __name__ == "__main__":
    unittest.main()
