# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Check the Python and TypeScript code samples in the skills against installed libraries.

Skills show code that agents copy. When a library renames a module, drops an export, or renames
a keyword argument, the sample keeps looking right but no longer runs. This script catches that
without running the samples (they need models, API keys and network):

Python (```python / ```py fences), against the packages installed in the running interpreter:
  - the block parses (a block with top-level `return` or `await` is parsed as a function body)
  - every absolute import runs, and every `from x import y` name exists
  - attribute chains on imported modules and classes exist (`ls.tracing_context`)
  - keyword arguments passed to imported callables exist in their signatures
    (`Client().evaluate(num_repetitions=3)`), unless the callable takes **kwargs

TypeScript / JavaScript (```ts, typescript, tsx, js, javascript, mjs fences):
  - every package import type-checks with `tsc` against the latest npm releases of the packages
    in scripts/code_samples/package.json, so a missing module or export fails (imports of local
    paths such as `./agent` are skipped)

Names a sample uses without defining (placeholders like `target` or `graph`) are not checked.

To skip a sample that is meant to be wrong (a "don't do this" example) or that cannot be checked,
put this comment on the line before its opening fence, with a reason:

    <!-- code-sample: skip legacy pattern, shown as what not to do -->

Usage:
    uv run --no-project --python 3.12 \
        --with-requirements scripts/code_samples/requirements.txt \
        scripts/check_code_samples.py [paths...] [--report report.md]

Exits 1 if any sample fails.
"""

from __future__ import annotations

import argparse
import ast
import importlib
import importlib.metadata
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import types
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATHS = [ROOT / "skills", ROOT / "config" / "skills"]
NPM_PROJECT = ROOT / "scripts" / "code_samples"
REQUIREMENTS = NPM_PROJECT / "requirements.txt"

PYTHON_LANGS = {"python", "py"}
TS_LANGS = {"ts", "typescript", "tsx", "js", "javascript", "mjs"}
FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)")
SKIP = re.compile(r"^\s*<!--\s*code-sample:\s*skip\b\s*(.*?)\s*-->\s*$")
# An import declaration, possibly spanning lines: `import x from "y"`, `import { a,\n b } from "y"`,
# `import "y"`, `import type { T } from "y"`, `export { a } from "y"`.
TS_IMPORT = re.compile(
    r"^\s*(?:import|export)\s+(?:type\s+)?(?:[^'\";]*?\sfrom\s+)?['\"]([^'\"]+)['\"]\s*;?",
    re.MULTILINE | re.DOTALL,
)


@dataclass(frozen=True)
class _Instance:
    """An instance of an imported class, as in `Client()`; its attributes are not checked."""

    cls: type


@dataclass
class Sample:
    path: Path
    line: int  # line of the first code line, 1-based
    lang: str
    code: str
    skip_reason: str | None = None

    @property
    def location(self) -> str:
        return f"{os.path.relpath(self.path, ROOT)}:{self.line}"

    @property
    def skill(self) -> str:
        parts = self.path.resolve().parts
        if "skills" in parts:
            rest = [p for p in parts[len(parts) - parts[::-1].index("skills") :] if p != ".legacy"]
            if len(rest) > 1:
                return rest[0]
        return self.path.stem


def extract(path: Path) -> list[Sample]:
    """Return the Python and TypeScript fenced code blocks in a Markdown file."""
    samples: list[Sample] = []
    lines = path.read_text().splitlines()
    i = 0
    while i < len(lines):
        opening = FENCE.match(lines[i])
        if not opening:
            i += 1
            continue
        indent, marker, lang = opening.group(1), opening.group(2), opening.group(3).lower()
        body: list[str] = []
        j = i + 1
        while j < len(lines):
            closing = FENCE.match(lines[j])
            if closing and closing.group(2).startswith(marker) and not closing.group(3):
                break
            body.append(lines[j])
            j += 1
        if lang in PYTHON_LANGS or lang in TS_LANGS:
            skip = None
            k = i - 1
            while k >= 0 and not lines[k].strip():
                k -= 1
            if k >= 0 and (m := SKIP.match(lines[k])):
                skip = m.group(1) or "no reason given"
            code = textwrap.dedent("\n".join(l[len(indent) :] if l.startswith(indent) else l for l in body))
            samples.append(Sample(path, i + 2, lang, code, skip))
        i = j + 1
    return samples


# --- Python -------------------------------------------------------------------------------------


def parse_python(code: str) -> tuple[ast.Module | None, int, str | None]:
    """Parse a block, falling back to a function body for fragments that `return` or `await`.

    Returns the tree, the line offset added by wrapping, and a syntax error message if neither
    parse works.
    """
    try:
        return ast.parse(code), 0, None
    except SyntaxError as first:
        wrapped = "async def __sample__():\n" + textwrap.indent(code, "    ") + "\n    pass\n"
        try:
            return ast.parse(wrapped), 1, None
        except SyntaxError:
            return None, 0, f"syntax error at line {first.lineno}: {first.msg}"


def check_python(sample: Sample) -> list[tuple[int, str]]:
    """Return (line in block, message) for each problem in a Python sample."""
    tree, offset, error = parse_python(sample.code)
    if tree is None:
        return [(1, error or "syntax error")]
    problems: list[tuple[int, str]] = []
    bound: dict[str, object] = {}

    def add(node: ast.AST, message: str) -> None:
        problems.append((max(node.lineno - offset, 1), message))  # type: ignore[attr-defined]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                try:
                    module = importlib.import_module(alias.name)
                except Exception as exc:  # noqa: BLE001 - any import failure is the finding
                    add(node, import_failure(alias.name, exc))
                    continue
                if alias.asname:
                    bound[alias.asname] = module
                else:
                    top = alias.name.split(".")[0]
                    bound[top] = sys.modules[top]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module == "__future__":
                continue
            try:
                module = importlib.import_module(node.module)
            except Exception as exc:  # noqa: BLE001
                add(node, import_failure(node.module, exc))
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                if hasattr(module, alias.name):
                    bound[alias.asname or alias.name] = getattr(module, alias.name)
                    continue
                try:  # a submodule that its package does not import eagerly
                    bound[alias.asname or alias.name] = importlib.import_module(
                        f"{node.module}.{alias.name}"
                    )
                except Exception:  # noqa: BLE001
                    add(node, f"cannot import name {alias.name!r} from {node.module!r}")

    # Names the sample rebinds no longer refer to the import.
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound.pop(node.id, None)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.pop(node.name, None)

    reported: set[tuple[int, str]] = set()

    def resolve(expr: ast.expr) -> object | None:
        """Resolve a name, attribute chain or `Class()` call rooted at an import."""
        if isinstance(expr, ast.Name):
            return bound.get(expr.id)
        if isinstance(expr, ast.Call):
            target = resolve(expr.func)
            return _Instance(target) if inspect.isclass(target) else None
        if isinstance(expr, ast.Attribute):
            owner = resolve(expr.value)
            if owner is None:
                return None
            if isinstance(owner, _Instance):  # instance attributes may be set in __init__
                return getattr(owner.cls, expr.attr, None)
            if not (isinstance(owner, types.ModuleType) or inspect.isclass(owner)):
                return None
            if hasattr(owner, expr.attr):
                return getattr(owner, expr.attr)
            if isinstance(owner, types.ModuleType):
                try:
                    return importlib.import_module(f"{owner.__name__}.{expr.attr}")
                except Exception:  # noqa: BLE001
                    pass
            name = owner.__name__
            key = (expr.lineno, f"{name}.{expr.attr}")
            if key not in reported:
                reported.add(key)
                add(expr, f"{name!r} has no attribute {expr.attr!r}")
            return None
        return None

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load):
            resolve(node)
        if not isinstance(node, ast.Call):
            continue
        func = resolve(node.func)
        if func is None or isinstance(func, _Instance) or not callable(func):
            continue
        try:
            signature = inspect.signature(func)
        except (TypeError, ValueError):
            continue
        params = signature.parameters
        if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
            continue
        accepted = {
            n for n, p in params.items() if p.kind is not inspect.Parameter.POSITIONAL_ONLY
        }
        # Pydantic models list field aliases in their signature, but with populate_by_name
        # they also take the field names (`ChatModel(model_name=...)`).
        fields = getattr(func, "model_fields", None) if inspect.isclass(func) else None
        if isinstance(fields, dict):
            accepted |= set(fields)
        for keyword in node.keywords:
            if keyword.arg is not None and keyword.arg not in accepted:
                add(keyword, f"{qualname(func)}() has no keyword argument {keyword.arg!r}")
    return sorted(set(problems))


def import_failure(module: str, exc: Exception) -> str:
    if isinstance(exc, ModuleNotFoundError) and exc.name and module.startswith(exc.name):
        return (
            f"no module named {exc.name!r}; add its package to "
            f"{os.path.relpath(REQUIREMENTS, ROOT)} if the sample is right"
        )
    return f"importing {module!r} failed: {type(exc).__name__}: {exc}"


def qualname(obj: object) -> str:
    module = getattr(obj, "__module__", "") or ""
    name = getattr(obj, "__qualname__", None) or getattr(obj, "__name__", repr(obj))
    return f"{module}.{name}" if module else name


def python_versions() -> str:
    names = [
        re.split(r"[\s<>=!\[;]", line.strip(), maxsplit=1)[0]
        for line in REQUIREMENTS.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    versions = []
    for name in names:
        try:
            versions.append(f"{name} {importlib.metadata.version(name)}")
        except importlib.metadata.PackageNotFoundError:
            versions.append(f"{name} (not installed)")
    return ", ".join(versions)


# --- TypeScript ---------------------------------------------------------------------------------


def ts_imports(code: str) -> list[tuple[int, str]]:
    """Return (line in block, statement) for each package import declaration in a block.

    Relative and absolute path imports (`./agent`, `/src/x`) point at the reader's own files, so
    they are skipped, like relative imports in Python samples.
    """
    return [
        (code.count("\n", 0, m.start()) + 1, m.group(0).strip())
        for m in TS_IMPORT.finditer(code)
        if not m.group(1).startswith((".", "/"))
    ]


def check_typescript(samples: list[Sample]) -> dict[int, list[tuple[int, str]]]:
    """Type-check the imports of every sample in one tsc run.

    Returns problems keyed by the sample's index in `samples`.
    """
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("npm is required to check TypeScript samples")
    problems: dict[int, list[tuple[int, str]]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copy(NPM_PROJECT / "package.json", work / "package.json")
        (work / "tsconfig.json").write_text(
            json.dumps(
                {
                    "compilerOptions": {
                        "target": "es2022",
                        "module": "nodenext",
                        "moduleResolution": "nodenext",
                        "strict": True,
                        "noEmit": True,
                        "skipLibCheck": True,
                        "allowJs": True,
                        "checkJs": True,
                        "jsx": "react-jsx",
                    },
                    "include": ["samples"],
                }
            )
        )
        subprocess.run(
            [npm, "install", "--no-audit", "--no-fund", "--loglevel=error"],
            cwd=work,
            check=True,
        )
        (work / "samples").mkdir()
        # Generated line -> (sample index, line in block)
        line_map: dict[str, dict[int, tuple[int, int]]] = {}
        for index, sample in enumerate(samples):
            ext = {"js": "mjs", "javascript": "mjs", "mjs": "mjs", "tsx": "tsx"}.get(
                sample.lang, "mts"
            )
            name = f"samples/sample_{index}.{ext}"
            lines: list[str] = []
            mapping: dict[int, tuple[int, int]] = {}
            for block_line, statement in ts_imports(sample.code):
                for n, text in enumerate(statement.splitlines()):
                    lines.append(text)
                    mapping[len(lines)] = (index, block_line + n)
            lines.append("export {};")
            (work / name).write_text("\n".join(lines) + "\n")
            line_map[name] = mapping
        result = subprocess.run(
            [str(work / "node_modules" / ".bin" / "tsc"), "-p", "."],
            cwd=work,
            capture_output=True,
            text=True,
        )
        error = re.compile(r"^(samples/\S+)\((\d+),\d+\): error (TS\d+: .*)$")
        for line in result.stdout.splitlines():
            m = error.match(line)
            if not m:
                continue
            index, block_line = line_map[m.group(1)].get(int(m.group(2)), (None, 1))
            if index is not None:
                problems.setdefault(index, []).append((block_line, m.group(3)))
        if result.returncode and not problems:
            raise SystemExit(f"tsc failed:\n{result.stdout}{result.stderr}")
        packages = json.loads((work / "package-lock.json").read_text())["packages"]
        deps = json.loads((work / "package.json").read_text())["dependencies"]
        versions = ", ".join(
            f"{d} {packages.get(f'node_modules/{d}', {}).get('version', '?')}" for d in deps
        )
        print(f"TypeScript packages: {versions}")
    return problems


# --- Main ---------------------------------------------------------------------------------------


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--report", type=Path, help="write a Markdown summary of failures here")
    args = parser.parse_args(argv)
    roots = args.paths or DEFAULT_PATHS
    files = sorted(
        f
        for root in roots
        if root.exists()
        for f in ([root] if root.is_file() else root.rglob("*.md"))
    )
    samples = [s for f in files for s in extract(f)]
    checked = [s for s in samples if s.skip_reason is None]
    python = [s for s in checked if s.lang in PYTHON_LANGS]
    typescript = [s for s in checked if s.lang in TS_LANGS]

    failures: list[tuple[Sample, int, str]] = []
    if python:
        print(f"Python {sys.version.split()[0]}: {python_versions()}")
    for sample in python:
        failures += [(sample, line, msg) for line, msg in check_python(sample)]
    if typescript:
        for index, found in check_typescript(typescript).items():
            failures += [(typescript[index], line, msg) for line, msg in found]

    for sample, line, message in failures:
        rel = os.path.relpath(sample.path, ROOT)
        print(f"{rel}:{sample.line + line - 1}: [{sample.skill}] {message}")
    for sample in samples:
        if sample.skip_reason is not None:
            print(f"skipped {sample.location}: {sample.skip_reason}")
    print(
        f"\nChecked {len(python)} Python and {len(typescript)} TypeScript samples "
        f"({len(samples) - len(checked)} skipped): {len(failures)} problem(s)."
    )

    if args.report:
        args.report.write_text(report(failures))
    return 1 if failures else 0


def report(failures: list[tuple[Sample, int, str]]) -> str:
    if not failures:
        return ""
    skills = sorted({s.skill for s, _, _ in failures})
    out = [f"Failing skills: {', '.join(f'`{s}`' for s in skills)}", ""]
    for skill in skills:
        out.append(f"### `{skill}`")
        out.append("")
        for sample, line, message in failures:
            if sample.skill == skill:
                rel = os.path.relpath(sample.path, ROOT)
                out.append(f"- `{rel}:{sample.line + line - 1}`: {message}")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
