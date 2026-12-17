"""Offline checks for the public CI summary."""

from __future__ import annotations

import unittest
from uuid import uuid4

from ci_runner import _has_held_out_fixtures, _summarize_report, compare_onboarding


class SummaryTests(unittest.TestCase):
    def test_public_summary_keeps_only_aggregate_evidence(self) -> None:
        run_id = str(uuid4())
        report = {
            "profile": "full",
            "run_id": run_id,
            "source_sha": "a" * 40,
            "local": {
                "agent_cost_usd": 1.25,
                "agent_seconds": 60,
                "total_seconds": 80,
                "tool_calls": {"Skill": 2, "Read": 3},
                "skills_invoked": ["private-skill-name"],
                "trial_dir": "private-path",
            },
            "live": {
                "feedback_by_case": [{"feedback": [{"value": "private-feedback-text"}]}],
                "traces": [{"claude_turn_count": 2, "turns_nested_under_agent_start": True}],
            },
            "validators": {
                name: {"passed": True, "evidence": "private-evaluator-prompt"}
                for name in ("evaluator_pair", "chain_configuration", "insights_job")
            },
        }
        summary = _summarize_report(report)
        self.assertEqual(summary["tool_call_count"], 5)
        self.assertEqual(summary["feedback_count"], 1)
        self.assertTrue(summary["trace_parentage_ok"])
        self.assertTrue(all(summary["validators"].values()))
        self.assertNotIn("private", str(summary))

    def test_missing_validators_fail_closed(self) -> None:
        summary = _summarize_report({"profile": "full", "run_id": str(uuid4())})
        self.assertEqual(summary["validators"], {
            "evaluator_pair": False,
            "chain_configuration": False,
            "insights_job": False,
        })
        self.assertFalse(summary["trace_parentage_ok"])

    def test_failed_harbor_verifier_is_reported(self) -> None:
        summary = _summarize_report({
            "task": "managed-agent-setup-smoke",
            "profile": "mda-baseline",
            "run_id": str(uuid4()),
            "local": {"verifier_passed": False},
        })
        self.assertEqual(summary["validators"], {"harbor_verifier": False})

    def test_onboarding_comparison(self):
        def trial(passed, sha="b", matched=True):
            return {"task": "mda-onboarding", "scenario": "quickstart", "profile": "mda-baseline",
                    "run_id": str(uuid4()), "source_sha": "a" * 40, "content_digest": "c" * 64,
                    "skill_sha": sha * 40, "local": {"total_seconds": 20, "verifier_passed": True},
                    "validators": {"skill_revision": {"passed": matched}, "transcript": {"passed": True},
                                   "human_turns": {"total": 2}, "agent_cost_usd": 0.25,
                                   "default_agent": {"passed": passed, "evidence": "private-text"}}}

        old, new = compare_onboarding([trial(True), trial(False), trial(None), trial(True, matched=False), trial(None, "d")])
        self.assertEqual((old["trials"], old["eligible"]), (4, 3))
        self.assertEqual(old["checks"]["default_agent"], {"passed": 1, "measured": 2, "pass_rate": 0.5})
        self.assertIsNone(new["checks"]["default_agent"]["pass_rate"])
        self.assertEqual(new["metrics"]["human_turns"]["mean"], 2)
        self.assertEqual(new["metrics"]["agent_cost_usd"]["mean"], 0.25)
        self.assertNotIn("private", str(old))
        with self.assertRaises(ValueError):
            compare_onboarding([trial(True)] * 2)

    def test_free_form_metrics_are_not_uploaded(self) -> None:
        summary = _summarize_report({
            "profile": "none",
            "run_id": str(uuid4()),
            "source_sha": "private-source",
            "local": {"agent_cost_usd": "private-cost", "tool_calls": {"x": "private-count"}},
        })
        self.assertIsNone(summary["source_sha"])
        self.assertIsNone(summary["agent_cost_usd"])
        self.assertEqual(summary["tool_call_count"], 0)
        self.assertNotIn("private", str(summary))


class ReplayTests(unittest.TestCase):
    def test_replay_runs_only_for_tasks_with_held_out_fixtures(self) -> None:
        self.assertTrue(_has_held_out_fixtures("chained-eval"))
        for task in ("trace-sdk", "trace-otel", "trace-strands"):
            self.assertFalse(_has_held_out_fixtures(task))
        for task in ("../skills", "a/b", ".."):
            with self.assertRaises(ValueError):
                _has_held_out_fixtures(task)


if __name__ == "__main__":
    unittest.main()
