"""Harbor Claude Code adapter that resumes the headless session with a simulated user's replies.

Version-bound to Harbor 0.18.0 and the patched adapter in `patch_harbor.py`: it
reuses the adapter's own `claude --print` command, so tracing, skills, and MCP
setup are unchanged.
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timezone
from typing import Any

from harbor.agents.installed.claude_code import ClaudeCode

from mda_sim import SIMULATOR_MODEL, STOP, last_result, resume_command, simulate_reply

TRANSCRIPT = "/logs/agent/claude-code.txt"
AGENT_ENV_FILE = "/tmp/mda-agent-env.sh"
ALWAYS_HIDDEN = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "OPENAI_API_KEY",
                 "LANGSMITH_API_KEY", "LANGCHAIN_API_KEY", "CC_LANGSMITH_API_KEY")


def hide_credentials(command: str, env: dict[str, str] | None) -> tuple[str, dict[str, str]]:
    """Keep the harness's keys out of the agent's Bash commands.

    Claude Code and the tracing hook still read them from the process environment;
    Claude Code sources `CLAUDE_ENV_FILE` before each Bash command, and that file unsets them.
    """
    env = dict(env or {})
    secret = sorted({*ALWAYS_HIDDEN, *(n for n in env if re.search(r"KEY|TOKEN|SECRET|PASSWORD", n))})
    names = " ".join(n for n in secret if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", n))
    env["CLAUDE_ENV_FILE"] = AGENT_ENV_FILE
    return f"printf 'unset %s\\n' '{names}' > {AGENT_ENV_FILE}; {command}", env


class SimulatedUserClaudeCode(ClaudeCode):
    def __init__(self, *args: Any, persona: str | None = None, max_human_turns: int = 0,
                 simulator_model: str = SIMULATOR_MODEL, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._persona = persona
        self._max_human_turns = int(max_human_turns) if persona else 0
        self._simulator_model = simulator_model
        self._claude_call: tuple[str, dict[str, str] | None] | None = None

    async def exec_as_agent(self, environment, command, env=None, cwd=None, timeout_sec=None):
        if env and "LANGSMITH_API_KEY" in env:
            # The tracing plugin reads CC_LANGSMITH_API_KEY; `mda` reads only LANGSMITH_API_KEY.
            # Moving the key keeps traces while `mda deploy` finds no credential in the sandbox.
            env = dict(env)
            env.setdefault("CC_LANGSMITH_API_KEY", env.pop("LANGSMITH_API_KEY"))
        if "claude --verbose" in command:
            if AGENT_ENV_FILE not in command:
                command, env = hide_credentials(command, env)
            self._claude_call = (command, env)
        return await super().exec_as_agent(environment, command, env=env, cwd=cwd, timeout_sec=timeout_sec)

    async def run(self, instruction, environment, context) -> None:
        log: list[dict] = [{"role": "user", "source": "instruction", "content": instruction}]
        stopped = None
        session_id = None
        try:
            await super().run(instruction, environment, context)
            for turn in range(self._max_human_turns + 1):
                shown = await environment.exec(f"cat {TRANSCRIPT}")
                result = last_result(shown.stdout or "", turn + 1)
                if not result or result.get("is_error") or not self._claude_call or not result.get("session_id"):
                    stopped = "no usable result from the agent"
                    break
                if session_id is not None and session_id != result["session_id"]:
                    stopped = "agent session changed"
                    break
                session_id = result["session_id"]
                log.append({"role": "assistant", "content": result.get("result"), "at": _now()})
                if turn == self._max_human_turns:
                    stopped = "max_human_turns reached"
                    break
                reply = await asyncio.to_thread(simulate_reply, self._persona, result["result"], self._simulator_model)
                if reply == STOP:
                    stopped = "simulated user stopped"
                    break
                log.append({"role": "user", "source": "simulator", "content": reply, "at": _now()})
                command, env = self._claude_call
                await super().exec_as_agent(environment, resume_command(command, result["session_id"], reply), env=env)
        finally:
            # Host-side only: the verifier in the sandbox never sees the simulator's words.
            self.logs_dir.mkdir(parents=True, exist_ok=True)
            (self.logs_dir / "interaction.json").write_text(json.dumps(
                {"persona": self._persona, "simulator_model": self._simulator_model,
                 "max_human_turns": self._max_human_turns, "stopped": stopped, "turns": log}, indent=2) + "\n")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
