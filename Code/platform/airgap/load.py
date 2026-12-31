#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Verify an offline bundle and load it into the internal registry (air-gapped side).

    python platform/airgap/load.py --bundle /media/transfer/mlops-bundle --verify-only
    python platform/airgap/load.py --bundle B --registry registry.internal:5000 [--insecure] [--record]

1. Every file's SHA-256 must match BUNDLE.json (a changed or missing file stops the load).
2. Each image is pushed to <registry>/<original path>, and its digest is checked to be
   identical to the upstream digest, so manifests pinned by digest work unchanged.
3. Prints the containerd mirror configuration and the offline pip and Hugging Face settings.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def internal_ref(registry: str, ref: str) -> str:
    name = ref.split("@")[0].rsplit(":", 1)[0] if ":" in ref.split("/")[-1] else ref.split("@")[0]
    first = name.split("/")[0]
    path = name.split("/", 1)[1] if ("." in first or ":" in first or first == "localhost") and "/" in name else name
    return f"{registry}/{path}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--registry")
    ap.add_argument("--insecure", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args()
    b = Path(a.bundle)
    man = json.loads((b / "BUNDLE.json").read_text())
    bad = [f for f, h in man["files"].items() if not (b / f).exists() or sha256(b / f) != h]
    print(f"verify: {len(man['files'])} files, {len(bad)} mismatched or missing")
    for f in bad[:10]:
        print("  MISMATCH", f)
    result = {"files": len(man["files"]), "mismatched": bad, "images": []}
    if bad or a.verify_only or not a.registry:
        ok = not bad
    else:
        ins = ["--insecure"] if a.insecure else []
        for img in man["images"]:
            dst = internal_ref(a.registry, img["ref"])
            subprocess.run(["crane", "push", *ins, str(b / img["file"]), f"{dst}:loaded"], check=True,
                           capture_output=True)
            got = subprocess.check_output(["crane", "digest", *ins, f"{dst}:loaded"], text=True).strip()
            same = got == img["digest"]
            result["images"].append({"ref": img["ref"], "internal": f"{dst}@{got}", "digest_preserved": same})
            print(f"{'OK ' if same else 'BAD'} {img['ref']} -> {dst}@{got[:19]}")
        ok = all(i["digest_preserved"] for i in result["images"])
        host = a.registry
        if host.split(":")[0] in ("localhost", "127.0.0.1"):
            # on a kind node "localhost" is the node itself: the registry container is kind-registry:5000
            host = "kind-registry:5000"
            print("(kind rehearsal: the nodes reach this registry as kind-registry:5000, see platform/kind/local-registry.sh)")
        print(f"""
containerd mirror (every node, /etc/containerd/certs.d/<upstream>/hosts.toml):
  server = "https://<upstream>"
  [host."http://{host}"]
    capabilities = ["pull", "resolve"]
pip:          pip install --no-index --find-links {b}/wheels -r requirements/dev.txt
Hugging Face: export HF_HUB_OFFLINE=1 and copy {b}/assets to the assets PVC
""")
    result["ok"] = ok
    if a.record:
        from mlopslab.evidence import record

        record("X1", "bundle_load", result, route="cpu")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
