# Tahakom MLOps course v6.5
"""Offline checks of the release, benchmark and recovery contracts."""
import asyncio
import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"src"), str(ROOT/"labs/C10.1-canary-rollback/tools")]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT/path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


soak = module("recovery_metrics", "capstone/tools/soak_report.py")
recorder = module("recorder", "labs/C10.1-canary-rollback/tools/record_cluster.py")
gate = module("gate", "labs/C10.1-canary-rollback/tools/governance_gate.py")
intent = module("intent_load", "labs/C05.1-serving-platforms/bench/load.py")
llm = module("llm_load", "labs/C07.1-llm-serving/bench/bench_llm.py")


class AcceptanceTests(unittest.TestCase):
    def test_recovery(self):
        base = dict(disruption="none", window_end=3000, soak_minutes=30, performance_passed=True)
        event = dict(deleted_at=2100, recovered_at=2130, deleted_uid="a",
                     replacement_uid="b", evidence_ref="events.json")
        self.assertFalse(soak.assess(base.copy(), event)["passed"])
        base["disruption"] = "replica-deleted"
        self.assertTrue(soak.assess(base.copy(), event)["passed"])
        for bad in ({}, dict(event, deleted_at=1300), dict(event, recovered_at=2000),
                    dict(event, replacement_uid="a"), dict(event, evidence_ref="")):
            self.assertFalse(soak.assess(base.copy(), bad)["passed"])

    def test_scoped_analysis(self):
        key = "rollout.argoproj.io/revision"
        ro = {"metadata": {"uid": "u", "annotations": {key: "3"}}}
        def run(uid, revision):
            return {"metadata": {"ownerReferences": [{"kind": "Rollout", "uid": uid}],
                                 "annotations": {key: revision}}}
        runs = [run("other", "3"), run("u", "2"), run("u", "3")]
        self.assertEqual(recorder.scoped_runs(ro, runs)[1], runs[-1:])
        with self.assertRaises(ValueError):
            recorder.scoped_runs(ro, runs[:2])

    def test_card(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"card"
            card = "".join(f"## {h}\nReviewed content.\n" for h in gate.SECTIONS)
            for bad in ("", "# Card", card.replace("Reviewed content.", "", 1), card+"TODO"):
                path.write_text(bad)
                self.assertFalse(gate.card_check(path)["pass"])
            path.write_text(card)
            self.assertTrue(gate.card_check(path)["pass"])

    def test_prompt(self):
        tokenizer = Mock()
        tokenizer.apply_chat_template.side_effect = lambda m, **kw: "template "+m[0]["content"]
        tokenizer.encode.side_effect = lambda s, **kw: s.split()
        messages = [{"content": "Some text"}]
        llm.exact_prompt(tokenizer, messages)
        self.assertEqual(len(messages[0]["content"].split())+1, 1000)

    def test_rate(self):
        client = AsyncMock()
        response = Mock(status_code=200)
        response.json.return_value = {"predictions":[{"intent":"card_lost","confidence":.9}],
                                      "model_version":"1", "trace_id":"abc"}
        client.post.return_value = response
        result = asyncio.run(intent.fixed_rate(client, "ref", "http://local", ["hello"], rate=10, seconds=1))
        self.assertEqual(result["requests"], 10)
        self.assertEqual(result["sent_in_window"], 10)
        self.assertEqual(result["errors"], 0)


if __name__ == "__main__":
    unittest.main()
