# Tahakom MLOps course v6.5
"""Golden-set probe: send labelled messages to one service, fail if accuracy is too low.

    python -m mlopslab.golden_probe --url http://intent-canary/v1/predict --n 300 --min-accuracy 0.85

Used as an Argo Rollouts Job metric (C10.1) and in the capstone's release
gate. The golden set is a fixed, versioned sample of the test split, stratified
by language, so the probe answers "is this release wrong?" in seconds, long
before production labels arrive. Exit code 0 = pass, 1 = fail.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx
import pandas as pd

from .data import frame_digest, load_split

ROOT = Path(__file__).resolve().parents[2]


def golden(n: int) -> pd.DataFrame:
    test = load_split("test", ROOT / "data/fixtures")
    per = max(1, n // 2)
    return pd.concat([g.sample(min(per, len(g)), random_state=7) for _, g in test.groupby("lang")]).reset_index(drop=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--min-accuracy", type=float, default=0.85)
    ap.add_argument("--batch", type=int, default=16)
    a = ap.parse_args()
    gs = golden(a.n)
    preds, versions = [], set()
    with httpx.Client(timeout=10) as c:
        for i in range(0, len(gs), a.batch):
            r = c.post(a.url, json={"texts": gs.text.iloc[i:i + a.batch].tolist()})
            r.raise_for_status()
            body = r.json()
            versions.add(body.get("model_version"))
            preds += [p["intent"] for p in body["predictions"]]
    gs["pred"] = preds
    acc = float((gs.pred == gs.intent).mean())
    by_lang = gs.assign(ok=gs.pred == gs.intent).groupby("lang").ok.mean().round(4).to_dict()
    ok = acc >= a.min_accuracy
    print(json.dumps({"golden_digest": frame_digest(gs[["message_id", "text", "intent"]]), "n": len(gs),
                      "accuracy": round(acc, 4), "by_lang": by_lang, "min_accuracy": a.min_accuracy,
                      "model_versions": sorted(v for v in versions if v), "pass": ok}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
