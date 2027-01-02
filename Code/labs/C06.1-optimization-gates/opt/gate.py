#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Accept or reject each quantization recipe; record C06.1 evidence.

    python opt/gate.py --quant results/quant --ladder results/ladder.json results/ladder_int8.json
Exit code 1 if no recipe passes (usable as a CI step).
"""
import argparse
import json
import sys
from pathlib import Path

import yaml

from mlopslab.evidence import record


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quant", default="results/quant")
    ap.add_argument("--gate", default=str(Path(__file__).with_name("gate.yaml")))
    ap.add_argument("--ladder", nargs="*", default=[])
    a = ap.parse_args()
    g = yaml.safe_load(Path(a.gate).read_text())
    q = Path(a.quant)
    fp32 = json.loads((q / "fp32_eval.json").read_text())
    recipes, verdicts = {}, {}
    for d in sorted(p for p in q.iterdir() if (p / "eval.json").exists()):
        ev, rc = json.loads((d / "eval.json").read_text()), json.loads((d / "recipe.json").read_text())
        drop = max(fp32["per_class_f1"][k] - ev["per_class_f1"][k] for k in fp32["per_class_f1"])
        checks = {
            "f1_ratio": (round(ev["macro_f1"] / fp32["macro_f1"], 4), ev["macro_f1"] >= g["min_f1_ratio_to_fp32"] * fp32["macro_f1"]),
            "worst_class_drop": (round(drop, 4), drop <= g["max_class_drop"]),
            "disagreement": (ev["disagreement_vs_fp32"], ev["disagreement_vs_fp32"] <= g["max_disagreement"]),
            "mean_kl": (ev["mean_kl_to_fp32"], ev["mean_kl_to_fp32"] <= g["max_mean_kl"]),
        }
        ok = all(v[1] for v in checks.values())
        verdicts[d.name] = {"pass": ok, "checks": {k: {"value": v[0], "pass": v[1]} for k, v in checks.items()},
                            "size_bytes": ev["size_bytes"], "model_digest": ev["model_digest"]}
        recipes[d.name] = rc
        print(f"{d.name:13} {'PASS' if ok else 'FAIL'}  " + "  ".join(f"{k}={v[0]}{'' if v[1] else '(!)'}" for k, v in checks.items()))
    ladder = [json.loads(Path(p).read_text()) for p in a.ladder]
    cold = {f"{Path(lad['model']).name}:{ln['ep']}:{ln['run']}": ln["cold_start_s"] for lad in ladder for ln in lad["lanes"]}
    rows = [{"model": Path(lad["model"]).name, "ep": ln["ep"], "run": ln["run"], **r}
            for lad in ladder for ln in lad["lanes"] for r in ln["rows"]]
    cached = [v for k, v in cold.items() if "cached" in k]
    # a warm start is only measured when a TensorRT engine cache existed (GPU route); never relabel a CPU cold start
    warm = min(cached) if cached else "n/a: no engine cache on this route (CPU); cold starts only"
    record("C06.1", "ep_ladder", {"rows": rows, "cold_start_s": cold, "warm_start_s": warm,
                                  "engine_cache_measured": bool(cached)})
    record("C06.1", "quantization_gate", {"gate": g, "fp32": {"macro_f1": fp32["macro_f1"], "digest": fp32["model_digest"]},
                                          "recipes": recipes, "verdicts": verdicts})
    return 0 if any(v["pass"] for v in verdicts.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
