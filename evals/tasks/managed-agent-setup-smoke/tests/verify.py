"""Exercise the submitted project through the local Managed Agents runtime."""

import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


def projects(root):
    for parent, dirs, files in os.walk(root):
        dirs[:] = [name for name in dirs if not name.startswith(".") and name != "node_modules"]
        if "pyproject.toml" in files:
            path = Path(parent)
            try:
                config = tomllib.loads((path / "pyproject.toml").read_text())
            except (OSError, ValueError):
                continue
            deps = config.get("project", {}).get("dependencies", [])
            if any(dep.startswith("managed-deepagents") for dep in deps):
                yield path


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def process(command, log, **kwargs):
    with log.open("w") as stream, subprocess.Popen(
        command, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True, **kwargs,
    ) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)


def request(base, path, payload=None, timeout=3):
    args = {} if payload is None else {
        "data": json.dumps(payload).encode(), "headers": {"Content-Type": "application/json"},
    }
    with urlopen(Request(base + path, **args), timeout=timeout) as response:
        return json.load(response)


def contains_reply(content, probe):
    return content == probe or (
        isinstance(content, list)
        and "".join(block.get("text", "") for block in content if isinstance(block, dict)) == probe
    )


def verify(project, log_dir):
    model_port, dev_port = port(), port()
    base = f"http://127.0.0.1:{dev_port}"
    env = {name: os.environ[name] for name in ("PATH", "HOME", "UV_CACHE_DIR", "UV_PYTHON_DOWNLOADS") if name in os.environ}
    model_base = f"http://127.0.0.1:{model_port}"
    env.update(OPENAI_API_KEY="local-fixture", OPENAI_BASE_URL=f"{model_base}/v1",
               ANTHROPIC_API_KEY="local-fixture", ANTHROPIC_BASE_URL=model_base,
               LANGSMITH_TRACING="false", LANGSMITH_API_KEY="local-fixture", UV_OFFLINE="1")
    empty_env = log_dir / "fixture.env"
    empty_env.write_text("")
    model_log = log_dir / "model.log"
    with process([sys.executable, "/opt/mda-smoke/model.py", str(model_port)], model_log), process(
        ["mda", "dev", "--no-browser", "--no-schedules", "--hostname", "127.0.0.1",
         "--port", str(dev_port), "--env-file", str(empty_env)],
        log_dir / "mda-dev.log", cwd=project, env=env,
    ) as dev:
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            if dev.poll() is not None:
                return "mda dev exited before it was ready"
            try:
                request(base, "/ok")
                break
            except (OSError, URLError):
                time.sleep(1)
        else:
            return "mda dev did not become ready"
        try:
            assistants = request(base, "/assistants/search", {"limit": 1})
            if not assistants:
                return "local server exposed no assistant"
            probe = f"mda-smoke-{secrets.token_hex(12)}"
            result = request(base, "/runs/wait", {
                "assistant_id": assistants[0]["assistant_id"],
                "input": {"messages": [{"role": "user", "content": probe}]},
            }, timeout=25)
        except (OSError, ValueError):
            return "local assistant invocation failed"
        if not any(f'"POST /v1/{route} HTTP/1.1" 200' in model_log.read_text()
                   for route in ("chat/completions", "responses", "messages")):
            return "local assistant did not reach the model fixture"
        if not any(msg.get("type") == "ai" and contains_reply(msg.get("content"), probe)
                   for msg in result.get("messages", [])):
            return "local assistant did not return the fixture response"
        return None


def main():
    log_dir = Path("/logs/verifier")
    log_dir.mkdir(parents=True, exist_ok=True)
    candidates = list(projects(Path("/app")))
    if len(candidates) == 1:
        failure = verify(candidates[0], log_dir)
    else:
        failure = f"expected one new Python Managed Agent project, found {len(candidates)}"
    (log_dir / "reward.json").write_text(json.dumps({"reward": int(failure is None)}))
    print(failure or "Local Managed Agent returned the fresh fixture response")


if __name__ == "__main__":
    main()
