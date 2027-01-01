# Tahakom MLOps course v6.6
"""Render the selected profile and check one reserved GPU node and team quota."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import yaml

LAB = Path(__file__).resolve().parents[1]
ROOT = LAB.parents[1]
sys.path.insert(0, str(ROOT))
from scripts.render_image import render

GPU = "nvidia.com/gpu"
PROFILES = ("single", "tp2", "dp2", "allam")


def kubectl(*args, data=None):
    return subprocess.check_output(["kubectl", "-n", "team-a", *args], input=data, text=True)


def get(*args):
    return json.loads(kubectl("get", *args, "-o", "json"))


def profile(mode, cache="on"):
    path = (LAB.parent / "X2-arabic-llm/manifests/vllm-allam-l4.yaml" if mode == "allam"
            else LAB / "manifests/vllm-l4.yaml")
    deploy, service = yaml.safe_load_all(render(path.read_text(), os.environ["VLLM_IMAGE"]))
    spec = deploy["spec"]
    c = spec["template"]["spec"]["containers"][0]
    if cache == "off":
        c["args"][c["args"].index("--enable-prefix-caching")] = "--no-enable-prefix-caching"
    if mode == "tp2":
        c["args"].insert(0, "--tensor-parallel-size=2")
        for key in ("requests", "limits"):
            c["resources"][key][GPU] = 2
    if mode == "dp2":
        spec["replicas"] = 2
    return deploy, service


def qty(value):
    units = {"": 1, "m": .001, "n": 1e-9, "u": 1e-6}
    for i, suffix in enumerate(("Ki", "Mi", "Gi", "Ti"), 1):
        units[suffix] = 1024**i
        units[suffix[0]] = 1000**i
    m = re.fullmatch(r"([\d.]+)([A-Za-z]*)", str(value))
    if not m:
        raise ValueError(value)
    return float(m[1]) * units[m[2]]


def reserve():
    nodes = get("nodes", "-l", "course.mlops/pool=gpu")["items"]
    eligible = [n for n in nodes if not n["spec"].get("unschedulable")
                and any(c["type"] == "Ready" and c["status"] == "True" for c in n["status"]["conditions"])
                and n["metadata"]["name"] == os.getenv("DAY7_NODE", n["metadata"]["name"])]
    if len(eligible) != 1:
        raise SystemExit("Reserve one ready node and export DAY7_NODE with its node name.")
    return eligible[0]


def check(deploy, node):
    spec = deploy["spec"]
    pod = spec["template"]["spec"]
    for volume in pod["volumes"]:
        if "persistentVolumeClaim" in volume:
            claim = volume["persistentVolumeClaim"]["claimName"]
            if get("pvc", claim)["status"]["phase"] != "Bound":
                raise SystemExit("Unbound claim " + claim)
    table = kubectl("describe", "node", node["metadata"]["name"]).split("Allocated resources:")[-1]
    quotas = get("resourcequota")["items"]
    if not any(q["metadata"]["name"] == "gpu-quota" for q in quotas):
        raise SystemExit("Apply the Day 7 quota first.")
    req = pod["containers"][0]["resources"]["requests"]
    for key, value in dict(req, pods=1).items():
        demand = qty(value) * spec["replicas"]
        if key != "pods":
            row = re.search(r"(?m)^[ \t]*" + re.escape(key) + r"\s+(\S+)", table)
            if not row or qty(node["status"]["allocatable"][key]) - qty(row[1]) < demand:
                raise SystemExit("Check free node capacity for " + key)
        for q in quotas:
            for name in (key, "requests." + key):
                if name in q["spec"]["hard"]:
                    status = q["status"]
                    if qty(status["hard"][name]) - qty(status["used"][name]) < demand:
                        raise SystemExit("Insufficient remaining quota for " + name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=PROFILES)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--cache", choices=("on","off"), default="on")
    args = parser.parse_args()
    deploy, service = profile(args.mode, args.cache)
    node = reserve()
    check(deploy, node)
    if args.render:
        deploy["spec"]["template"]["spec"]["nodeSelector"]["kubernetes.io/hostname"] = node["metadata"]["labels"]["kubernetes.io/hostname"]
        print(yaml.safe_dump_all([deploy, service]))
    else:
        print("Node and quota checks passed for", args.mode)
