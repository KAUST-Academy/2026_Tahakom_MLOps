#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Download the optional real-data and model assets for the GPU/cloud route.

Nothing in the CPU route needs this script. In a cloud sandbox with internet,
run it once per cluster and copy the result into the shared PVC or object
store; in an air-gapped site run it on a connected machine, then mirror
``assets/`` (and the container images in platform/images.txt) inside.

Every asset is pinned to a revision and its files are hashed into
assets/ASSETS.lock.json so the mirror can be verified offline.

    python scripts/fetch_assets.py --only banking77
    python scripts/fetch_assets.py --all
    python scripts/fetch_assets.py --verify
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
LOCK = ASSETS / "ASSETS.lock.json"

# Pin `revision` to a commit SHA before delivery (run with --resolve to print the
# current main SHAs, then paste them here). Branch names are allowed only while
# preparing the course.
CATALOG = {
    "banking77": {"repo": "PolyAI/banking77", "type": "dataset", "revision": "refs/convert/parquet",
                   "license": "CC-BY-4.0", "used_by": "C03.x GPU route, capstone"},
    "bitext": {"repo": "bitext/Bitext-customer-support-llm-chatbot-training-dataset", "type": "dataset",
                "revision": "main", "license": "CDLA-Sharing-1.0", "used_by": "C07.1 LoRA, capstone"},
    "distilbert": {"repo": "distilbert/distilbert-base-uncased", "type": "model", "revision": "main",
                    "license": "Apache-2.0", "used_by": "C03.1 GPU route, C05/C06 GPU route"},
    "distilbert-multilingual": {"repo": "distilbert/distilbert-base-multilingual-cased", "type": "model",
                                 "revision": "main", "license": "Apache-2.0",
                                 "used_by": "Arabic+English intent model (GPU route)"},
    "qwen3-0.6b": {"repo": "Qwen/Qwen3-0.6B", "type": "model", "revision": "main", "license": "Apache-2.0",
                    "used_by": "C07.x, capstone LLM path"},
    "allam-7b": {"repo": "humain-ai/ALLaM-7B-Instruct-preview", "type": "model", "revision": "main",
                  "license": "Apache-2.0 (check the repository LICENSE file)",
                  "used_by": "X2 Arabic LLM lab (GPU route), capstone Arabic drafting option"},
    "bge-m3": {"repo": "BAAI/bge-m3", "type": "model", "revision": "main", "license": "MIT",
                   "used_by": "capstone RAG embeddings (multilingual, covers Arabic)"},
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(name: str) -> dict:
    from huggingface_hub import snapshot_download  # installed with requirements/gpu.txt

    spec = CATALOG[name]
    target = ASSETS / name
    snapshot_download(repo_id=spec["repo"], repo_type=spec["type"], revision=spec["revision"],
                      local_dir=target)
    files = {str(p.relative_to(target)): sha256(p) for p in sorted(target.rglob("*"))
             if p.is_file() and ".cache" not in p.parts}
    return {**spec, "files": files}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=[])
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--resolve", action="store_true", help="print current commit SHAs for pinning")
    args = ap.parse_args()

    if args.resolve:
        from huggingface_hub import HfApi

        api = HfApi()
        for name, spec in CATALOG.items():
            info = (api.dataset_info if spec["type"] == "dataset" else api.model_info)(spec["repo"])
            print(f"{name:24} {info.sha}")
        return 0

    lock = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    if args.verify:
        bad = 0
        for name, entry in lock.items():
            for rel, digest in entry["files"].items():
                p = ASSETS / name / rel
                if not p.exists() or sha256(p) != digest:
                    print(f"MISMATCH {name}/{rel}")
                    bad += 1
        print("assets verified" if not bad else f"{bad} mismatches")
        return 1 if bad else 0

    names = list(CATALOG) if args.all else args.only
    if not names:
        ap.error("pass --only NAME ... or --all")
    ASSETS.mkdir(exist_ok=True)
    for n in names:
        print(f"fetching {n} ...")
        lock[n] = fetch(n)
    LOCK.write_text(json.dumps(lock, indent=2))
    print(f"wrote {LOCK.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
