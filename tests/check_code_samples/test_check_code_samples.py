"""Tests for scripts/check_code_samples.py, checked against the standard library."""

import importlib.util
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "check_code_samples", ROOT / "scripts/check_code_samples.py"
)
check = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = check
SPEC.loader.exec_module(check)


def samples(markdown: str, name: str = "SKILL.md") -> list:
    tmp = Path(tempfile.mkdtemp()) / "skills" / "demo-skill"
    tmp.mkdir(parents=True)
    path = tmp / name
    path.write_text(textwrap.dedent(markdown))
    return check.extract(path)


def problems(code: str) -> list[tuple[int, str]]:
    sample = check.Sample(Path("SKILL.md"), 1, "python", textwrap.dedent(code))
    return check.check_python(sample)


class ExtractTest(unittest.TestCase):
    def test_finds_python_and_typescript_fences_with_their_lines(self):
        found = samples(
            """\
            # Title

            ```python
            import json
            ```

            ```bash
            echo hi
            ```

            ```typescript
            import { a } from "b";
            ```
            """
        )
        self.assertEqual([(s.lang, s.line, s.code) for s in found], [
            ("python", 4, "import json"),
            ("typescript", 12, 'import { a } from "b";'),
        ])
        self.assertEqual(found[0].skill, "demo-skill")

    def test_skip_marker_on_the_line_before_the_fence(self):
        found = samples(
            """\
            <!-- code-sample: skip shown as what not to do -->

            ```python
            from langchain.chains import LLMChain
            ```

            ```python
            import json
            ```
            """
        )
        self.assertEqual([s.skip_reason for s in found], ["shown as what not to do", None])

    def test_fences_nested_in_list_items_are_dedented(self):
        found = samples("1. Step\n\n   ```py\n   import os\n   x = 1\n   ```\n")
        self.assertEqual(found[0].code, "import os\nx = 1")


class PythonTest(unittest.TestCase):
    def test_valid_sample_with_placeholders_passes(self):
        self.assertEqual(problems("""\
            import json
            from pathlib import Path

            data = json.dumps(payload, indent=2, sort_keys=True)
            Path(path).read_text(encoding="utf-8")
            """), [])

    def test_fragment_with_top_level_return_and_await_parses(self):
        self.assertEqual(problems("result = await run()\nreturn result\n"), [])

    def test_syntax_error(self):
        self.assertEqual(problems("def broken(:\n")[0][0], 1)

    def test_missing_module_and_name(self):
        found = problems("""\
            import json
            import not_a_real_module_xyz
            from json import dumps, not_a_name
            """)
        self.assertEqual([line for line, _ in found], [2, 3])
        self.assertIn("not_a_real_module_xyz", found[0][1])
        self.assertIn("not_a_name", found[1][1])

    def test_submodule_imported_by_name(self):
        self.assertEqual(problems("from email import message\nimport os.path\nos.path.join('a')\n"), [])

    def test_missing_attribute_on_module_and_class(self):
        found = problems("""\
            import json as j
            from pathlib import Path

            j.dumps({})
            j.not_there({})
            Path.not_there
            Path(p).instance_attrs_are_not_checked
            """)
        self.assertEqual([line for line, _ in found], [5, 6])

    def test_unknown_keyword_argument(self):
        found = problems("""\
            import textwrap
            from pathlib import Path

            textwrap.indent(text, "  ", predicat=None)
            Path(p).read_text(encodin="utf-8")
            """)
        self.assertEqual([line for line, _ in found], [4, 5])
        self.assertIn("'predicat'", found[0][1])
        self.assertIn("'encodin'", found[1][1])

    def test_callables_taking_kwargs_and_rebound_names_are_not_checked(self):
        self.assertEqual(problems("""\
            import json
            from string import Template

            Template("x").substitute(anything=1)
            dumps = make_dumps()
            dumps(made_up=1)
            """), [])


class PydanticFieldNamesTest(unittest.TestCase):
    def test_field_names_are_accepted_besides_aliases(self):
        import inspect
        import types

        class Model:
            # What a pydantic model with an aliased field looks like to the checker.
            __signature__ = inspect.Signature(
                [inspect.Parameter("model", inspect.Parameter.KEYWORD_ONLY)]
            )
            model_fields = {"model_name": object()}

            def __init__(self, **data):
                pass

        module = types.ModuleType("fake_models")
        module.Model = Model
        sys.modules["fake_models"] = module
        self.addCleanup(sys.modules.pop, "fake_models")
        found = problems("""\
            from fake_models import Model

            Model(model_name="x")
            Model(model="x")
            Model(modle="x")
            """)
        self.assertEqual([line for line, _ in found], [5])


class TypeScriptImportsTest(unittest.TestCase):
    def test_relative_and_path_imports_are_skipped(self):
        code = textwrap.dedent("""\
            import { graph } from "./agent";
            import { tool } from "/src/tools";
            import {
              createAgent,
            } from "langchain";
            import "dotenv/config";
            """)
        self.assertEqual(
            [line for line, _ in check.ts_imports(code)],
            [3, 6],
        )


class ReportTest(unittest.TestCase):
    def test_names_each_failing_skill(self):
        sample = check.Sample(ROOT / "skills/demo-skill/SKILL.md", 10, "python", "")
        text = check.report([(sample, 2, "boom")])
        self.assertIn("Failing skills: `demo-skill`", text)
        self.assertIn("skills/demo-skill/SKILL.md:11`: boom", text)
        self.assertEqual(check.report([]), "")


if __name__ == "__main__":
    unittest.main()
