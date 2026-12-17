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

from mda_sim import (
    GATEWAY,
    PROXY_PLACEHOLDER,
    STOP,
    last_result,
    resume_command,
    simulate_reply,
)

TRANSCRIPT = "/logs/agent/claude-code.txt"
AGENT_ENV_FILE = "/tmp/mda-agent-env.sh"
MODEL_SETTINGS = {
    "ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL",
}
AGENT_SETTINGS = {
    "CLAUDE_CODE_MAX_OUTPUT_TOKENS",
    "FORCE_AUTO_BACKGROUND_TASKS", "ENABLE_BACKGROUND_TASKS", "CLAUDE_CODE_DISABLE_ADAPTIVE_THINKING",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "IS_SANDBOX", "MAX_THINKING_TOKENS", "CLAUDE_CONFIG_DIR",
    "TRACE_TO_LANGSMITH", "CC_LANGSMITH_PARENT_DOTTED_ORDER", "CC_LANGSMITH_PROJECT",
    "CC_LANGSMITH_DEBUG", "CC_LANGSMITH_LOG_FILE",
}


def delegated_env(env: dict[str, str], model: str) -> dict[str, str]:
    """Pass settings, never the host credentials Harbor adds for Claude and tracing."""
    return {
        **{key: value for key, value in env.items() if key in AGENT_SETTINGS},
        **dict.fromkeys(MODEL_SETTINGS, model),
        "ANTHROPIC_BASE_URL": GATEWAY,
        "ANTHROPIC_API_KEY": PROXY_PLACEHOLDER,
        "CC_LANGSMITH_API_KEY": PROXY_PLACEHOLDER,
        "CLAUDE_ENV_FILE": AGENT_ENV_FILE,
    }


class SimulatedUserClaudeCode(ClaudeCode):
    def __init__(self, *args: Any, persona: str | None = None, max_human_turns: int = 0,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        if not self.model_name:
            raise ValueError("Managed Agent evaluations require a model ID")
        self._persona = persona
        self._max_human_turns = int(max_human_turns) if persona else 0
        self._claude_call: tuple[str, dict[str, str] | None] | None = None

    async def install(self, environment) -> None:
        """Use the npm registry available on restricted-egress workspaces."""
        if not self._version or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", self._version):
            raise ValueError("Managed Agent evaluations require a pinned Claude Code version")
        await self.exec_as_root(environment, command=f"npm install -g @anthropic-ai/claude-code@{self._version}")

    async def exec_as_agent(self, environment, command, env=None, cwd=None, timeout_sec=None):
        env = delegated_env(env or {}, self.model_name)
        if "claude --verbose" in command:
            command = (
                "echo 'unset ANTHROPIC_API_KEY ANTHROPIC_BASE_URL LANGSMITH_API_KEY CC_LANGSMITH_API_KEY' "
                f"> {AGENT_ENV_FILE} && {command}"
            )
            self._claude_call = (command, env)
        return await super().exec_as_agent(environment, command, env=env, cwd=cwd, timeout_sec=timeout_sec)

    async def run(self, instruction, environment, context) -> None:
        if not self._persona:
            return await super().run(instruction, environment, context)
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
                reply = await asyncio.to_thread(simulate_reply, self._persona, result["result"], self.model_name)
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
                {"persona": self._persona, "simulator_model": self.model_name,
                 "max_human_turns": self._max_human_turns, "stopped": stopped, "turns": log}, indent=2) + "\n")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
