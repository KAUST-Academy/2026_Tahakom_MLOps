# Tahakom MLOps course v6.6
"""Offline regression tests. No cloud account, live rollout or accelerator required."""
import copy
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch, MagicMock
import yaml

ROOT = Path(__file__).resolve().parents[1]
L = ROOT/"labs/C07.1-llm-serving"
R = ROOT/"labs/C10.1-canary-rollback"
sys.path[:0] = list(map(str, [ROOT/"src", L/"tools", L/"plan", R/"tools", ROOT/"capstone/tools"]))
import placement as pl
import preflight
import release
import soak_report as soak

IMAGE = "example.org/lab@sha256:" + "a"*64


class Alignment(unittest.TestCase):
    def test_profiles(self):
        with patch.dict(os.environ, VLLM_IMAGE=IMAGE):
            for mode, expected in zip(preflight.PROFILES, [(1,1), (1,2), (2,1), (1,1)]):
                spec = preflight.profile(mode)[0]["spec"]
                c = spec["template"]["spec"]["containers"][0]
                self.assertEqual((spec["replicas"], c["resources"]["requests"][preflight.GPU]), expected)
                self.assertEqual(c["resources"]["limits"][preflight.GPU], expected[1])
                self.assertEqual(c["image"], IMAGE)
                self.assertEqual("--tensor-parallel-size=2" in c["args"], mode == "tp2")

    def test_worksheet(self):
        for layout, tp, kv, weight, n in [
                ("l4x1",1,"bf16","bf16",3), ("l4x1",1,"bf16","fp8",6),
                ("l4x1",1,"fp8","fp8",12), ("l4x4",2,"fp8","fp8",31)]:
            opts = pl.options(pl.MODELS["allam-7b"], pl.HARDWARE[layout], 4096, 1, tp, kv)
            self.assertEqual(next(o["full_len_seqs_per_replica"] for o in opts if o["precision"] == weight), n)

    def test_placement(self):
        m, hw = pl.MODELS["llama-3.1-70b"], pl.HARDWARE["a100-40x8"]
        rec = pl.recommend(m, hw, pl.options(m, hw, 8192))
        self.assertEqual(rec["layout"], "TP4 x DP2")
        self.assertNotIn("vllm serve", pl.serve_line(m, hw, rec, 8192))
        self.assertEqual(pl.serve_line(m, hw, rec, 8192, checkpoint="/models/w8a8").count("vllm serve"), 2)

    def test_tuple(self):
        base = yaml.safe_load((R/"rollouts/rollout.yaml").read_text().replace("COURSE_IMAGE_DIGEST", IMAGE))
        obj = release.candidate(base, "2", 200, .2, 0)
        self.assertIn("intent/2 ", release.validate(obj))
        self.assertIn("intent/1 ", release.validate(base))
        for idx, val in [(5, "2"), (6, "1")]:
            bad = copy.deepcopy(obj)
            bad["spec"]["template"]["spec"]["initContainers"][0]["command"][idx] = val
            with self.assertRaises(ValueError):
                release.validate(bad)

    def test_rate(self):
        rows = [(i/50, 200, 20) for i in range(90000)]
        self.assertTrue(soak.summarize(rows, 30, "restart")["performance_passed"])
        for sample in (rows[1::2], rows[3000:], rows[200:], rows[:1]):
            self.assertFalse(soak.summarize(sample, 30, "restart")["performance_passed"])

    def test_prometheus(self):
        for gap in (False, True):
            def response(url, params):
                data = MagicMock()
                is_time = "histogram_quantile" in params["query"]
                if "range" in url:
                    series = {"values": [[params["start"]+60*i, .12 if is_time else 3000]
                                         for i in range(30) if not (gap and i == 4)]}
                else:
                    series = {"value": [0, .08 if is_time else 90000]}
                data.raise_for_status.return_value.json.return_value = {"status":"success","data":{"result":[series]}}
                return data
            with patch.object(soak.httpx, "Client") as client:
                client.return_value.__enter__.return_value.get.side_effect = response
                result = soak.from_prometheus("http://localhost", 30)
                self.assertEqual(result["performance_passed"], not gap)
                self.assertEqual(result["p95_ms"], 80)
                self.assertEqual(result["worst_minute_p95_ms"], 120)


if __name__ == "__main__":
    unittest.main()
