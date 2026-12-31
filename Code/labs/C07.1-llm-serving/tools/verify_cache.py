# Tahakom MLOps course v6.4
"""Verify the explicit flag on the sole Ready Qwen3 server, before benchmarking."""
import argparse
import json
from preflight import get, kubectl


def verify(args, mode):
    flags = {"--enable-prefix-caching", "--no-enable-prefix-caching"}
    expected = "--enable-prefix-caching" if mode == "on" else "--no-enable-prefix-caching"
    if [a for a in args if a.split("=")[0] in flags] != [expected]:
        raise SystemExit(f"Expected exactly {expected}. Stop the benchmark.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["on","off"])
    mode = parser.parse_args().mode
    pods = [p for p in get("pods", "-l", "app=vllm-qwen3")["items"]
            if not p["metadata"].get("deletionTimestamp") and any(
                c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))]
    if len(pods) != 1:
        raise SystemExit("Expected one Ready Qwen3 Pod.")
    pod = pods[0]
    name = pod["metadata"]["name"]
    verify(pod["spec"]["containers"][0]["args"], mode)
    argv = kubectl("exec", name, "-c", "vllm", "--", "python", "-c",
                   r'import json;print(json.dumps(open("/proc/1/cmdline","rb").read().decode().split("\x00")))')
    verify(json.loads(argv), mode)
    print(name, "prefix caching", mode)
