#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""CI job 2 (cont.): score candidate and current @champion on the same frozen test set.

    python ci/evaluate_vs_champion.py --candidate build/candidate --out build/eval.json --md build/eval.md

eval.json records the two facts that make a comparison valid across pull
requests: the test-set digest and the champion version it was compared with.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

from mlopslab import INTENTS
from mlopslab.data import file_digest, frame_digest, load_split
from mlopslab.infer import OnnxIntentModel
from mlopslab.metrics import bootstrap_ci, paired_bootstrap_delta
from mlopslab.tracking import setup_mlflow

ROOT = Path(__file__).resolve().parents[3]
MODEL_NAME = os.environ.get("REGISTERED_MODEL", "icop-intent")


def champion_onnx(mlflow) -> tuple[str | None, str | None]:
    client = mlflow.MlflowClient()
    try:
        mv = client.get_model_version_by_alias(MODEL_NAME, "champion")
    except Exception:
        return None, None
    d = tempfile.mkdtemp()
    path = mlflow.artifacts.download_artifacts(run_id=mv.run_id, artifact_path="onnx", dst_path=d)
    onnx = next(Path(path).glob("*.onnx"))
    return str(onnx), mv.version


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", default="build/candidate")
    ap.add_argument("--out", default="build/eval.json")
    ap.add_argument("--md", default="build/eval.md")
    a = ap.parse_args()
    mlflow = setup_mlflow(os.environ.get("MLFLOW_EXPERIMENT", "c04-ci"))
    test = load_split("test", ROOT / "data/fixtures")
    y = test.intent.map({k: i for i, k in enumerate(INTENTS)}).to_numpy()
    cand = OnnxIntentModel(Path(a.candidate) / "model.onnx")
    cp = cand.logits(test.text.tolist()).argmax(1)
    f1, lo, hi = bootstrap_ci(y, cp)
    ar = (test.lang == "ar").to_numpy()
    ar_f1 = bootstrap_ci(y[ar], cp[ar], n=300)[0]
    result = {"test_digest": frame_digest(test), "candidate": {
        "model_digest": cand.digest, "macro_f1": round(f1, 4), "ci": [round(lo, 4), round(hi, 4)],
        "ar_macro_f1": round(ar_f1, 4), **json.loads((Path(a.candidate) / "meta.json").read_text())}}
    champ_path, champ_version = champion_onnx(mlflow)
    if champ_path:
        champ = OnnxIntentModel(champ_path)
        chp = champ.logits(test.text.tolist()).argmax(1)
        d, dlo, dhi = paired_bootstrap_delta(y, chp, cp)
        result["champion"] = {"version": champ_version, "model_digest": champ.digest,
                              "macro_f1": round(bootstrap_ci(y, chp, n=200)[0], 4)}
        result["delta_vs_champion"] = {"delta": round(d, 4), "ci": [round(dlo, 4), round(dhi, 4)]}
    else:
        result["champion"] = None
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(result, indent=2))
    rows = [f"| candidate | {result['candidate']['macro_f1']} | {result['candidate']['ci']} | "
            f"{result['candidate']['ar_macro_f1']} |"]
    if result["champion"]:
        rows.append(f"| champion v{champ_version} | {result['champion']['macro_f1']} | | |")
        rows.append(f"| delta | {result['delta_vs_champion']['delta']:+} | {result['delta_vs_champion']['ci']} | |")
    md = "\n".join([
        "### Model CI: candidate evaluation",
        f"Test set `{result['test_digest'][:19]}...`, eval digest `{file_digest(a.out)[:19]}...`",
        "", "| model | macro F1 | 95% CI | Arabic F1 |", "|---|---|---|---|", *rows,
        "", f"MLflow run `{result['candidate']['run_id']}`, model id `{result['candidate']['model_id']}`"])
    Path(a.md).write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
