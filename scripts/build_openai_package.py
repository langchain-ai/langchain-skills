#!/usr/bin/env python3
"""Build the ZIP uploaded to the OpenAI plugin directory.

OpenAI connects one MCP server per plugin, while the plugin bundles two, so the
ZIP's mcp.json keeps only the server named by --server. The repository keeps
both servers for every other install path.
"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SERVER = "langchain-docs"
PACKAGE_DIRS = ("skills", "assets")
PACKAGE_FILES = ("plugin.json", "LICENSE")
# Fixed timestamp so the same tree always builds the same ZIP.
ZIP_DATE = (1980, 1, 1, 0, 0, 0)


def single_server_mcp(server: str) -> bytes:
    config = json.loads((ROOT / "mcp.json").read_text())
    servers = config["mcpServers"]
    if server not in servers:
        raise ValueError(f"mcp.json has no server named {server!r}")
    config["mcpServers"] = {server: servers[server]}
    return (json.dumps(config, indent=2) + "\n").encode()


def package_files() -> list[Path]:
    files = [ROOT / name for name in PACKAGE_FILES]
    for directory in PACKAGE_DIRS:
        files.extend(
            path
            for path in (ROOT / directory).rglob("*")
            if path.is_file() and path.name != ".DS_Store" and "__pycache__" not in path.parts
        )
    return sorted(files)


def build(output: Path, server: str = DEFAULT_SERVER) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    entries = {path.relative_to(ROOT).as_posix(): path.read_bytes() for path in package_files()}
    entries["mcp.json"] = single_server_mcp(server)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, entries[name])
    return output


def main() -> None:
    version = json.loads((ROOT / "plugin.json").read_text())["version"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", default=DEFAULT_SERVER, help="MCP server to keep (default: %(default)s)")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "dist" / f"langchain-skills-openai-{version}.zip",
        help="ZIP path (default: %(default)s)",
    )
    args = parser.parse_args()
    print(build(args.output, args.server))


if __name__ == "__main__":
    main()
