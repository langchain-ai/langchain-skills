"""The simulated user must leave a decision record whenever it fails."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(
    0, str(ROOT / "skills/langchain-eval-engineering/references/multi-turn-simulation")
)

from model_user import MAX_CONTEXT_CHARS, ModelUser  # noqa: E402
from runner import SimulatorProtocolError, Turn  # noqa: E402


class ModelUserSizeLimitTests(unittest.IsolatedAsyncioTestCase):
    async def fail_reply(self, observation: dict, transcript: tuple) -> dict:
        async def read_observation() -> dict:
            return observation

        async def call_model(system: str, payload: str) -> str:
            self.fail("the model must not be called")

        user = ModelUser(
            contract="Ask for a refund.",
            call_model=call_model,
            read_observation=read_observation,
        )
        with self.assertRaises(SimulatorProtocolError) as raised:
            await user.reply(transcript)
        self.assertEqual(user.records, [raised.exception.evidence])
        self.assertEqual(user.records[0]["error"], str(raised.exception))
        return user.records[0]

    async def test_oversized_observation_is_recorded_without_its_content(self) -> None:
        record = await self.fail_reply({"page": "x" * MAX_CONTEXT_CHARS}, ())
        self.assertGreater(record["observation_chars"], MAX_CONTEXT_CHARS)
        self.assertNotIn("observation", record)

    async def test_oversized_context_is_recorded(self) -> None:
        turn = Turn("assistant", "x" * MAX_CONTEXT_CHARS, "harness")
        record = await self.fail_reply({}, (turn,))
        self.assertGreater(record["context_chars"], MAX_CONTEXT_CHARS)


if __name__ == "__main__":
    unittest.main()
