"""The OpenAI directory ZIP connects the LangSmith MCP and carries the plugin."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts import build_openai_package


class OpenAIPackageTests(unittest.TestCase):
    def build(self) -> zipfile.ZipFile:
        output = Path(tempfile.mkdtemp()) / "plugin.zip"
        build_openai_package.build(output)
        archive = zipfile.ZipFile(output)
        self.addCleanup(archive.close)
        return archive

    def test_package_connects_the_langsmith_core_toolset_with_oauth(self) -> None:
        servers = json.loads(self.build().read("mcp.json"))["mcpServers"]
        self.assertEqual(list(servers), ["langsmith"])
        self.assertEqual(servers["langsmith"]["url"], "https://api.smith.langchain.com/mcp?toolset=core")
        auth = servers["langsmith"]["extensions"]["com.openai"]["auth"]
        self.assertEqual(auth["type"], "oauth")
        self.assertEqual(auth["client"], {"mode": "dcr"})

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

if __name__ == "__main__":
    unittest.main()
