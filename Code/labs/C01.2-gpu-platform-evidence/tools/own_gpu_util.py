#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Step 1 on your own NVIDIA GPU: compare "GPU busy %" with power, without DCGM.

    python tools/own_gpu_util.py            # about 2.5 minutes; the GPU runs at full power for part of it

Runs the three workloads of workloads/gpu_load.py one after the other and samples nvidia-smi
while each one runs. SM_ACTIVE (the README's metric) comes from DCGM on data center GPUs; here
power draw is the stand-in: a rough sign of how much of the card works, not a replacement.
Records `utilization_own_gpu` in evidence/C01.2/, next to the lab's `utilization` record.
"""
from __future__ import annotations

import argparse
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

from mlopslab.evidence import record

LOAD = Path(__file__).resolve().parents[1] / "workloads" / "gpu_load.py"
MODES = ["matmul", "tiny", "onesm"]


def smi(fields: str) -> list[str]:
    out = subprocess.run(["nvidia-smi", "--id=0", f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, check=True).stdout
    return [x.strip() for x in out.strip().splitlines()[0].split(",")]


def number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:   # some laptop GPUs report power as [N/A]
        return None


def summary(samples: list[list[str]]) -> dict:
    out = {}
    for i, key in enumerate(["gpu_util_pct", "power_w"]):
        values = [v for v in (number(s[i]) for s in samples) if v is not None]
        out[key] = round(statistics.mean(values), 1) if values else None
    return out


def sample(n: int, every: float, proc: subprocess.Popen | None = None) -> dict:
    samples = []
    for _ in range(n):
        if proc is not None and proc.poll() is not None:
            raise SystemExit(f"the workload stopped early (exit code {proc.returncode}); read its message above")
        samples.append(smi("utilization.gpu,power.draw"))
        time.sleep(every)
    return summary(samples)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=40, help="run time of each workload")
    ap.add_argument("--warmup", type=float, default=15, help="seconds to wait before sampling")
    ap.add_argument("--samples", type=int, default=10)
    ap.add_argument("--every", type=float, default=2, help="seconds between samples")
    a = ap.parse_args()
    name, driver, limit = smi("name,driver_version,power.limit")
    print(f"{name}, driver {driver}, power limit {limit} W")
    # nvidia-smi and CUDA must talk about the same card on a PC with several.
    env = {**os.environ, "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "CUDA_VISIBLE_DEVICES": "0"}
    rows = [{"workload": "idle", **sample(5, 1)}]
    for mode in MODES:
        print(f"running {mode} for {a.seconds} s ...", flush=True)
        proc = subprocess.Popen([sys.executable, str(LOAD), mode, "--seconds", str(a.seconds)], env=env)
        try:
            time.sleep(a.warmup)
            rows.append({"workload": mode, **sample(a.samples, a.every, proc)})
            proc.wait()
        finally:
            if proc.poll() is None:
                proc.terminate()
    print(f"\n{'workload':10} {'busy %':>8} {'power W':>8}")
    for r in rows:
        print(f"{r['workload']:10} {str(r['gpu_util_pct']):>8} {str(r['power_w']):>8}")
    record("C01.2", "utilization_own_gpu", {
        "gpu": name, "driver": driver, "power_limit_w": number(limit), "rows": rows,
        "method": "nvidia-smi utilization.gpu and power.draw; power is a stand-in, SM_ACTIVE was not measured",
    }, route="gpu")


if __name__ == "__main__":
    main()
