#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Report what the container actually received: devices, driver, CUDA runtime.

Prints one JSON line (parsed by scripts/record_evidence.py). Works without a GPU:
on the CPU route it reports route=cpu and the scheduler-visible env only.
"""
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import time


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        return None


def main():
    # As PID 1 the default SIGTERM action is ignored; exit explicitly so `kill 1` restarts the container.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    out = {
        "hostname": platform.node(),
        "pod": os.environ.get("POD_NAME"),
        "node": os.environ.get("NODE_NAME"),
        "namespace": os.environ.get("POD_NAMESPACE"),
        "nvidia_visible_devices": os.environ.get("NVIDIA_VISIBLE_DEVICES"),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "restart_marker": os.path.exists("/scratch/probe-ran-before"),  # emptyDir survives container restarts
    }
    smi = run(["nvidia-smi", "--query-gpu=index,uuid,name,driver_version,memory.total,mig.mode.current",
               "--format=csv,noheader"]) if shutil.which("nvidia-smi") else None
    if smi and smi.returncode == 0:
        out["route"] = "gpu"
        out["gpus"] = [dict(zip(["index", "uuid", "name", "driver", "memory", "mig"],
                                [x.strip() for x in line.split(",")])) for line in smi.stdout.strip().splitlines()]
        va = run(["vector_add"])
        if va is not None:
            try:
                out["kernel"] = json.loads(va.stdout.strip().splitlines()[-1])
            except Exception:
                out["kernel"] = {"ok": False, "raw": va.stdout + va.stderr}
    else:
        out["route"] = "cpu"
        out["gpus"] = []
        out["note"] = "no NVIDIA device injected (expected on the CPU route / fake-GPU kind node)"
    try:  # /scratch is an emptyDir in the Job; absent when run with plain `docker run`
        open("/scratch/probe-ran-before", "w").close()
    except OSError:
        pass
    print(json.dumps(out), flush=True)  # stdout is a pipe in a pod: flush, or `kubectl logs` stays empty while we sleep
    # Stay alive long enough for the restart exercise when PROBE_SLEEP is set.
    time.sleep(int(os.environ.get("PROBE_SLEEP", "0")))


if __name__ == "__main__":
    main()
