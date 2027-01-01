#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Turn training summaries into C03.1 evidence.

    python train/record.py compare  --runs out/ddp.json out/fsdp2.json
    python train/record.py recovery --baseline out/base.json --recovered out/recovered.json --tolerance 0.01
"""
import argparse
import json
from pathlib import Path

from mlopslab.evidence import record


def load(p):
    return json.loads(Path(p).read_text())


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare")
    c.add_argument("--runs", nargs="+", required=True)
    r = sub.add_parser("recovery")
    r.add_argument("--baseline", required=True)
    r.add_argument("--recovered", required=True)
    r.add_argument("--tolerance", type=float, default=0.01)
    a = ap.parse_args()

    if a.cmd == "compare":
        runs = [load(p) for p in a.runs]
        keys = ["strategy", "world_size", "device", "val_macro_f1", "samples_per_s", "tokens_per_s",
                "peak_mem_mb_rank0", "train_seconds", "run_id", "model_id"]
        rows = [{k: x.get(k) for k in keys} for x in runs]
        print(f"{'strategy':8} {'F1':>7} {'samples/s':>10} {'tokens/s':>10} {'peak MB':>8}")
        for x in rows:
            print(f"{x['strategy']:8} {x['val_macro_f1']:7.4f} {x['samples_per_s']:10.1f} {x['tokens_per_s']:10.1f} "
                  f"{x['peak_mem_mb_rank0']:8.1f}")
        record("C03.1", "training_comparison", {"strategies": [x["strategy"] for x in rows], "metrics": rows,
                                                "evidence_label": "measured"})
    else:
        b, rec = load(a.baseline), load(a.recovered)
        if not rec.get("resumed_from"):
            raise SystemExit("recovered run has no resumed_from: did torchrun restart it?")
        delta = rec["val_macro_f1"] - b["val_macro_f1"]
        ok = abs(delta) <= a.tolerance
        print(f"resumed from {rec['resumed_from']}; F1 baseline {b['val_macro_f1']} recovered {rec['val_macro_f1']} "
              f"delta {delta:+.4f} -> {'WITHIN' if ok else 'OUTSIDE'} tolerance {a.tolerance}")
        record("C03.1", "recovery", {
            "checkpoint_id": rec["resumed_from"], "resumed_step": int(rec["resumed_from"].rsplit("-", 1)[1]),
            "baseline_metric": b["val_macro_f1"], "resumed_metric": rec["val_macro_f1"], "delta": round(delta, 4),
            "within_tolerance": ok, "baseline_run_id": b["run_id"], "recovered_run_id": rec["run_id"],
        })


if __name__ == "__main__":
    main()
