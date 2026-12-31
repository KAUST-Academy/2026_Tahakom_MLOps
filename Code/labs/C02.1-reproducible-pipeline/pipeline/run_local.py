#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Run the pipeline locally with retries, and prove repeatability.

    python pipeline/run_local.py                         # one run, writes a run manifest
    FAIL_ONCE=transform python pipeline/run_local.py     # one controlled retry
    python pipeline/run_local.py --repeat                # two clean runs in fresh work dirs, compare
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import uuid
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import steps  # noqa: E402

from mlopslab.data import file_digest  # noqa: E402
from mlopslab.evidence import record  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]


def with_retry(fn, *args, retries: int = 2, backoff_s: float = 1.0, attempts_log: list, **kw):
    for attempt in range(1, retries + 2):
        try:
            res = fn(*args, **kw)
            attempts_log.append({"step": fn.__name__, "attempt": attempt, "status": "success", "cached": res.cached})
            return res
        except RuntimeError as exc:      # transient: retry. ValueError (bad data) is never retried.
            attempts_log.append({"step": fn.__name__, "attempt": attempt, "status": "failed", "error": str(exc)})
            if attempt > retries:
                raise
            time.sleep(backoff_s * attempt)


def run(raw: str, work: str, epochs: int, retries: int = 2) -> dict:
    attempts: list = []
    t0 = time.time()
    v = with_retry(steps.validate, raw, work, retries=retries, attempts_log=attempts)
    t = with_retry(steps.transform, v.outputs["validated"], work, retries=retries, attempts_log=attempts)
    m = with_retry(steps.train, t.outputs["features"], work, epochs=epochs, retries=retries, attempts_log=attempts)
    e = with_retry(steps.evaluate, t.outputs["features"], m.outputs["model"], work, retries=retries,
                   attempts_log=attempts)
    return {
        "run_id": uuid.uuid4().hex[:12],
        "input": raw,
        "input_digest": file_digest(raw),
        "duration_s": round(time.time() - t0, 2),
        "steps": [asdict(x) for x in (v, t, m, e)],
        "output_digests": {f"{x.step}.{k}": d for x in (v, t, m, e) for k, d in x.digests.items()},
        "metrics": e.metrics,
        "attempts": attempts,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "data/fixtures/train.parquet"))
    ap.add_argument("--work", default=str(ROOT / "data/work/c021"))
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--repeat", action="store_true")
    a = ap.parse_args()

    if a.repeat:
        runs = []
        for i in (1, 2):
            w = f"{a.work}-repeat{i}"
            shutil.rmtree(w, ignore_errors=True)       # fresh dirs: no cache hits allowed
            runs.append(run(a.raw, w, a.epochs))
        same = runs[0]["output_digests"] == runs[1]["output_digests"]
        for k in runs[0]["output_digests"]:
            flag = "==" if runs[0]["output_digests"][k] == runs[1]["output_digests"][k] else "!="
            print(f"{k:22} {runs[0]['output_digests'][k][:23]} {flag} {runs[1]['output_digests'][k][:23]}")
        print("IDENTICAL" if same else "DIFFERENT")
        record("C02.1", "repeatability", {"first_run": runs[0]["output_digests"],
                                          "second_run": runs[1]["output_digests"], "identical": same})
        return

    manifest = run(a.raw, a.work, a.epochs)
    Path(a.work).mkdir(parents=True, exist_ok=True)
    (Path(a.work) / f"run-{manifest['run_id']}.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({k: manifest[k] for k in ("run_id", "metrics", "attempts")}, indent=2))
    record("C02.1", "run_manifest", manifest)
    retried = [x for x in manifest["attempts"] if x["status"] == "failed"]
    if retried:
        step = retried[0]["step"]
        record("C02.1", "retry", {"step": step,
                                  "attempts": [x for x in manifest["attempts"] if x["step"] == step],
                                  "final_status": "success"})


if __name__ == "__main__":
    main()
