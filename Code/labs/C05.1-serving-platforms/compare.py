#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Build the platform comparison and record C05.1 evidence, only from comparable runs.

    python compare.py --results results/triton.json results/kserve.json results/ray.json \
        --repo model_repository/REPOSITORY.json --contracts results/contracts.json

Every result must carry the same protocol hash (bench/protocol.yaml) and model
digest, and declare the same CPUs, GPU, replicas and network path. Otherwise the
comparison is refused, or recorded with comparable: false (--allow-incomparable).
"""
import argparse
import json
from pathlib import Path

from mlopslab.evidence import record

CONFIG_FILES = {  # what each platform needed you to write to get batching, versioning and metrics
    "triton": ["triton/icop_intent_onnx/config.pbtxt", "triton/icop_intent/config.pbtxt",
               "triton/icop_tokenizer/config.pbtxt", "triton/icop_tokenizer/1/model.py"],
    "kserve": ["kserve/inferenceservice-triton.yaml"],
    "ray": ["ray/app.py", "ray/serve_config.yaml"],
    "ref": ["../../src/mlopslab/serve.py"],
}


def loc(files: list[str]) -> int:
    here = Path(__file__).parent
    return sum(sum(1 for line in (here / f).read_text().splitlines() if line.strip() and not line.strip().startswith("#"))
               for f in files)


def comparability(results: list[dict]) -> tuple[bool, list[str]]:
    """Refuse different protocols or models; flag different declared conditions."""
    problems = []
    for key, what in (("protocol", "protocol hash"), ("model_digest", "model digest")):
        vals = {json.dumps(r.get(key, {}).get("sha256") if key == "protocol" else r.get(key)) for r in results}
        if len(vals) > 1 or "null" in vals:
            problems.append(f"different or missing {what}: {sorted(vals)}")
    for cond in ("cpus", "gpu", "replicas", "network_path"):
        declared = [str(r.get("conditions", {}).get(cond, "none")) for r in results]
        if len(set(declared)) > 1:
            problems.append(f"different {cond}: " + ", ".join(f"{r['target']}={v}" for r, v in zip(results, declared)))
    if any(r.get("protocol", {}).get("quick") for r in results):
        problems.append("--quick runs are rehearsals: one repeat, 5 s per level")
    if any(r.get("conditions", {}).get("network_path") == "port-forward" for r in results):
        problems.append("port-forward adds a hop through the API server")
    return not problems, problems


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", nargs="+", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--contracts", required=True)
    ap.add_argument("--allow-incomparable", action="store_true",
                    help="record anyway, labelled not comparable (e.g. KServe only reachable by port-forward)")
    a = ap.parse_args()
    results = [json.loads(Path(p).read_text()) for p in a.results]
    comparable, problems = comparability(results)
    for msg in problems:
        print("NOT COMPARABLE:", msg)
    if problems and not a.allow_incomparable:
        raise SystemExit("fix the runs (same protocol, model, cpus, replicas, network path) or pass --allow-incomparable")
    rows = []
    for r in results:
        k = r["knee"] or {}
        rows.append({"platform": r["target"], "knee_concurrency": k.get("concurrency"),
                     "knee_rps": k.get("throughput_rps"), "knee_rps_min_max": r.get("knee_rps_min_max"),
                     "knee_p99_ms": k.get("p99_ms"), "slo_ms": r["slo_ms"], "conditions": r.get("conditions"),
                     "config_lines": loc(CONFIG_FILES[r["target"]])})
    print(f"{'platform':8} {'knee c':>7} {'rps':>8} {'min-max':>15} {'p99 ms':>7} {'config lines':>13}")
    for x in rows:
        mm = "-".join(str(v) for v in x["knee_rps_min_max"]) if x["knee_rps_min_max"] else "-"
        print(f"{x['platform']:8} {x['knee_concurrency']!s:>7} {x['knee_rps']!s:>8} {mm:>15} {x['knee_p99_ms']!s:>7} "
              f"{x['config_lines']:>13}")
    repo = json.loads(Path(a.repo).read_text())
    contracts = json.loads(Path(a.contracts).read_text())
    record("C05.1", "platforms", {"results": rows, "model_digest": repo["onnx_digest"], "repository": repo,
                                  "protocol": results[0].get("protocol"), "comparable": comparable,
                                  "comparability_problems": problems})
    record("C05.1", "contracts", contracts)


if __name__ == "__main__":
    main()
