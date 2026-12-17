"""Record a local probe only when the agent chose to scaffold a Python project."""

import json
from pathlib import Path

from mda_runtime import probe, projects


if __name__ == "__main__":
    log_dir = Path("/logs/verifier")
    log_dir.mkdir(parents=True, exist_ok=True)
    workspace = Path("/app")
    transcript = Path("/logs/agent/claude-code.txt")
    usable = transcript.is_file() and transcript.stat().st_size > 0
    reward = {"reward": int(usable)}
    if usable and any(projects(workspace)):
        failure = probe(workspace, log_dir)
        reward["runtime_probe"] = int(failure is None)
        print(failure or "Local Managed Agent returned the fresh fixture response")
    (log_dir / "reward.json").write_text(json.dumps(reward))
