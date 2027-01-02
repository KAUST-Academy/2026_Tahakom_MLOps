#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Explain whether a CUDA container image can run on a given host driver.

    python tools/cuda_compat.py --driver 570.124.06 --cuda 13.0
    python tools/cuda_compat.py --driver "$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)" \
        --cuda 12.8

The table is the Linux x86_64 "minimum required driver" table from the CUDA
Toolkit release notes (toolkit GA column) plus the minor-version-compatibility
floor of each major release. Update it when a new toolkit ships.
"""
from __future__ import annotations

import argparse
import json

# toolkit "major.minor" -> minimum driver for full compatibility (GA release)
TOOLKIT_MIN_DRIVER = {
    "11.8": "520.61.05",
    "12.0": "525.60.13",
    "12.1": "530.30.02",
    "12.2": "535.54.03",
    "12.3": "545.23.06",
    "12.4": "550.54.14",
    "12.5": "555.42.02",
    "12.6": "560.28.03",
    "12.8": "570.26",
    "12.9": "575.51.03",
    "13.0": "580.65.06",
}
# major -> minimum driver for minor version compatibility within that major
MINOR_COMPAT_FLOOR = {"11": "450.80.02", "12": "525.60.13", "13": "580.65.06"}


def vtuple(v: str) -> tuple[int, ...]:
    return tuple(int(p) for p in v.strip().split("."))


def check(driver: str, cuda: str) -> dict:
    major = cuda.split(".")[0]
    key = ".".join(cuda.split(".")[:2])
    if key not in TOOLKIT_MIN_DRIVER:
        return {"verdict": "unknown", "reason": f"CUDA {cuda} not in table; update TOOLKIT_MIN_DRIVER"}
    full = TOOLKIT_MIN_DRIVER[key]
    floor = MINOR_COMPAT_FLOOR[major]
    d = vtuple(driver)
    if d >= vtuple(full):
        return {"verdict": "ok", "reason": f"driver {driver} >= {full} required by CUDA {key}"}
    if d >= vtuple(floor):
        return {
            "verdict": "ok-minor-compat",
            "reason": (f"driver {driver} is below {full} but within CUDA {major}.x minor version compatibility "
                       f"(>= {floor}). Binaries built as cubins for this GPU run; PTX JIT of newer code and "
                       "some new APIs fail with cudaErrorUnsupportedPtxVersion / cudaErrorCallRequiresNewerDriver."),
        }
    return {
        "verdict": "fail",
        "reason": (f"driver {driver} is older than {floor}, the floor for any CUDA {major}.x runtime. "
                   "The NVIDIA Container Toolkit refuses to start an image whose NVIDIA_REQUIRE_CUDA is not met; "
                   "without that check the app fails with 'CUDA driver version is insufficient'."),
        "fixes": [
            f"upgrade the node driver to >= {full} (GPU Operator driver upgrade or new node image)",
            "rebuild the image on a CUDA release the driver supports (the course pins CUDA in platform/versions.env)",
            "data-center GPUs only: install the cuda-compat forward-compatibility package matching the image",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--driver", required=True)
    ap.add_argument("--cuda", required=True, help="image CUDA version, e.g. 12.8 or 13.0.1")
    a = ap.parse_args()
    res = check(a.driver, a.cuda)
    print(json.dumps(res, indent=2))
    return 0 if res["verdict"].startswith("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
