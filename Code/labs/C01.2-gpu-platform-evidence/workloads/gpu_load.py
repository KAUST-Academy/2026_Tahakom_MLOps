#!/usr/bin/env python3
"""Two GPU workloads that look identical to nvidia-smi and very different to DCGM.

    python gpu_load.py matmul --seconds 300   # large GEMMs: GPU_UTIL ~100 %, SM_ACTIVE high
    python gpu_load.py tiny   --seconds 300   # 1-element kernels in a loop: GPU_UTIL ~100 %, SM_ACTIVE ~1 %

GPU_UTIL (nvidia-smi "utilization.gpu") is the fraction of time *any* kernel was
running. SM_ACTIVE is the fraction of SM cycles with work. The tiny loop keeps a
kernel resident almost all the time while using one SM, so only the second
metric tells you the GPU is mostly idle.
"""
import argparse
import time

import torch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["matmul", "tiny"])
    ap.add_argument("--seconds", type=int, default=300)
    ap.add_argument("--size", type=int, default=8192)
    a = ap.parse_args()
    if not torch.cuda.is_available():
        raise SystemExit("no CUDA device: on the CPU route use fixtures/recorded_dcgm.csv instead")
    dev = torch.device("cuda")
    end = time.time() + a.seconds
    iters = 0
    if a.mode == "matmul":
        x = torch.randn(a.size, a.size, device=dev, dtype=torch.float16)
        y = torch.randn(a.size, a.size, device=dev, dtype=torch.float16)
        while time.time() < end:
            for _ in range(20):
                x = (x @ y).clamp_(-1, 1)
            torch.cuda.synchronize()
            iters += 20
    else:
        t = torch.zeros(1, device=dev)
        while time.time() < end:
            for _ in range(1000):
                t.add_(1.0)
            torch.cuda.synchronize()
            iters += 1000
    print({"mode": a.mode, "iterations": iters, "device": torch.cuda.get_device_name()})


if __name__ == "__main__":
    main()
