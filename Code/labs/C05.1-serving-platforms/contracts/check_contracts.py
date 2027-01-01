#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Exercise the three request contracts and write results/contracts.json.

    python contracts/check_contracts.py --online http://localhost:8000 --online-target triton \
        --jobs http://localhost:8090 --batch-meta results/scored.json --out results/contracts.json
"""
import argparse
import json
import time
import uuid
from pathlib import Path

import httpx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--online", required=True)
    ap.add_argument("--online-target", choices=["triton", "ref"], default="triton")
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--batch-meta", required=True)
    ap.add_argument("--out", default="results/contracts.json")
    a = ap.parse_args()
    out = {}
    with httpx.Client(timeout=10) as c:
        text = "I lost my mada card yesterday"
        if a.online_target == "triton":
            body = {"inputs": [{"name": "TEXT", "shape": [1, 1], "datatype": "BYTES", "data": [text]}]}
            r = c.post(f"{a.online}/v2/models/icop_intent/infer", json=body)
            meta = c.get(f"{a.online}/v2/models/icop_intent").json()
        else:
            r = c.post(f"{a.online}/v1/predict", json={"texts": [text]}, headers={"x-request-deadline-ms": "200"})
            meta = c.get(f"{a.online}/readyz").json()
        # deadline contract: an impossible deadline must fail fast, not hang
        t0 = time.perf_counter()
        d = c.post(f"{a.online}/v1/predict", json={"texts": [text]}, headers={"x-request-deadline-ms": "0.001"}) \
            if a.online_target == "ref" else None
        out["online"] = {"status": r.status_code, "latency_ms": round(r.elapsed.total_seconds() * 1000, 2),
                         "model_metadata": meta,
                         "deadline_test": {"status": d.status_code, "ms": round((time.perf_counter() - t0) * 1000, 1)}
                         if d is not None else "Triton: use the gateway deadline in C05.2"}
        key = uuid.uuid4().hex
        s1 = c.post(f"{a.jobs}/v1/jobs", json={"texts": [text]}, headers={"Idempotency-Key": key})
        s2 = c.post(f"{a.jobs}/v1/jobs", json={"texts": [text]}, headers={"Idempotency-Key": key})
        job = s1.json()["id"]
        for _ in range(50):
            g = c.get(f"{a.jobs}/v1/jobs/{job}").json()
            if g["status"] in ("done", "failed"):
                break
            time.sleep(0.1)
        out["async"] = {"submit_status": s1.status_code, "location": s1.headers.get("location"),
                        "idempotent_resubmit_same_id": s2.json()["id"] == job, "final_status": g["status"]}
    out["batch"] = json.loads(Path(a.batch_meta).read_text())
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2)[:1200])


if __name__ == "__main__":
    main()
