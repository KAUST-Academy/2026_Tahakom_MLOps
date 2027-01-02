#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Pre-flight check run at the start of Day 1 and before every lab.

Prints which route this machine supports (cpu / gpu) and which cluster tools
are present. It never installs anything.
"""
from __future__ import annotations

import importlib
import shutil
import subprocess


def probe(cmd: list[str]) -> str:
    try:
        return subprocess.check_output(cmd, stderr=subprocess.STDOUT, text=True, timeout=10).strip().splitlines()[0]
    except Exception as exc:  # noqa: BLE001
        return f"unavailable ({type(exc).__name__})"


def main() -> int:
    print("== Python packages")
    for mod in ["torch", "onnxruntime", "mlflow", "optuna", "fastapi", "great_expectations", "kfp", "langgraph"]:
        try:
            m = importlib.import_module(mod)
            print(f"  {mod:20} {getattr(m, '__version__', 'ok')}")
        except Exception as exc:  # noqa: BLE001
            print(f"  {mod:20} MISSING ({exc.__class__.__name__})")

    print("== GPU")
    gpu = shutil.which("nvidia-smi") is not None
    print("  nvidia-smi:", probe(["nvidia-smi", "--query-gpu=name,driver_version,memory.total",
                                    "--format=csv,noheader"]) if gpu else "not found -> CPU route")
    try:
        import onnxruntime as ort

        print("  ORT providers:", ", ".join(ort.get_available_providers()))
    except Exception:
        pass

    print("== Cluster tools")
    for tool, args in {"kubectl": ["version", "--client"], "helm": ["version", "--short"], "kind": ["version"],
                       "terraform": ["version"], "docker": ["--version"], "k6": ["version"],
                       "argocd": ["version", "--client", "--short"], "kubectl-argo-rollouts": ["version"]}.items():
        path = shutil.which(tool)
        print(f"  {tool:22} {probe([tool, *args]) if path else 'not found'}")

    print("\nRoute:", "GPU" if gpu else "CPU (every lab has a CPU route; see each README)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
