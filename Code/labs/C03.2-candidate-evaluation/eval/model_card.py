#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Generate a model card skeleton whose evaluation section cites real numbers.

    python eval/model_card.py --report report/report.json --decision ../../evidence/C03.2/gate_decision.json

Sections marked TODO must be written by a person; the generator refuses to
invent intended use, limitations or ethical considerations.
"""
import argparse
import json
from pathlib import Path

TEMPLATE = """# Model card: ICOP intent classifier ({name})

| Field | Value |
|---|---|
| Model id (MLflow) | `{model_id}` |
| Training run | `{run_id}` |
| ONNX digest | `{model_digest}` |
| Test set digest | `{test_digest}` |
| Evaluation run | `{eval_run}` |
| Gate decision | **{verdict}** (rule {rule_version}) |

## Intended use
TODO (owner): which channels, which languages, who acts on the prediction, what happens on low confidence.

## Out of scope
TODO: e.g. dialects not represented in training data, voice transcripts with heavy ASR errors, legal complaints.

## Evaluation (frozen test set, n={n})
| Slice | Macro F1 | 95 % CI |
|---|---|---|
| overall | {f1} | {ci} |
{slice_rows}

Paired difference versus the other candidate: {delta} (CI {delta_ci}).
Calibration: ECE {ece_before} before, {ece_after} after temperature scaling (T={temp}, fitted on validation).
Robustness (prediction flip rate): typo {typo}, courtesy prefix {prefix}, Arabic diacritics {diac}.

## Limitations
TODO: write at least three real ones. Start from the weakest slice above.

## Training data
Synthetic ICOP support messages (English and Arabic), fixture digests recorded in the training run tags.

## Ethical and privacy considerations
TODO: what personal data can appear in messages, how it is redacted in logs (Day 5, Day 9), retention.
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default="report/report.json")
    ap.add_argument("--decision", required=True)
    ap.add_argument("--out", default="report/model_card.md")
    a = ap.parse_args()
    rep = json.loads(Path(a.report).read_text())
    dec = json.loads(Path(a.decision).read_text())["data"]
    winner = "candidate" if dec["verdict"] == "PROMOTE" else "baseline"
    c = rep["candidates"][winner]
    rows = "\n".join(f"| {k} | {v['macro_f1']} | {v['ci']} |" for k, v in c["slices"].items())
    text = TEMPLATE.format(
        name=winner, model_id=c["model_id"], run_id=c["run_id"], model_digest=c["model_digest"][:23] + "...",
        test_digest=rep["test_digest"][:23] + "...", eval_run=rep.get("mlflow_run_id"), verdict=dec["verdict"],
        rule_version=dec["rule"]["version"], n=c["overall"]["n"], f1=c["overall"]["macro_f1"], ci=c["overall"]["ci"],
        slice_rows=rows, delta=rep["paired_delta_macro_f1"]["delta"], delta_ci=rep["paired_delta_macro_f1"]["ci"],
        ece_before=c["calibration"]["ece_before"], ece_after=c["calibration"]["ece_after"],
        temp=c["calibration"]["temperature"], typo=c["robustness"]["typo"]["flip_rate"],
        prefix=c["robustness"]["courtesy_prefix"]["flip_rate"], diac=c["robustness"]["arabic_diacritics"]["flip_rate"])
    Path(a.out).write_text(text)
    print(f"wrote {a.out} for the {winner} model; fill the TODO sections before C04.1 registers it")


if __name__ == "__main__":
    main()
