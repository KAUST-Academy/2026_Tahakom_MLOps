#!/usr/bin/env python3
"""Build an offline bundle on a connected machine: images, wheels, charts, model assets, repo.

    python platform/airgap/bundle.py --out /media/transfer/mlops-bundle            # everything
    python platform/airgap/bundle.py --out B --images-file my-images.txt --skip-wheels --skip-charts

Every file in the bundle is listed with its SHA-256 in BUNDLE.json, and every
image with the digest it had upstream. On the air-gapped side, load.py refuses
anything whose hash does not match, and pushes images so their digests are
unchanged: digest pins, signatures and Kyverno policies keep working.

Needs: crane (go-containerregistry), pip; helm for charts; the course assets/
directory from scripts/fetch_assets.py for models.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHARTS = [  # repo, chart, versions.env key
    ("https://prometheus-community.github.io/helm-charts", "kube-prometheus-stack", "KUBE_PROMETHEUS_STACK"),
    ("https://helm.ngc.nvidia.com/nvidia", "gpu-operator", "GPU_OPERATOR"),
    ("https://kyverno.github.io/kyverno", "kyverno", "KYVERNO"),
    ("https://kedacore.github.io/charts", "keda", "KEDA"),
    ("https://charts.external-secrets.io", "external-secrets", "EXTERNAL_SECRETS"),
]


def sh(*cmd: str) -> str:
    return subprocess.check_output(cmd, text=True).strip()


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def versions() -> dict[str, str]:
    out = {}
    for line in (ROOT / "platform/versions.env").read_text().splitlines():
        m = re.match(r"^([A-Z_]+)=(\S+)", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def image_list(path: str | None) -> list[str]:
    if path:
        lines = Path(path).read_text().splitlines()
    else:
        lines = sh(str(ROOT / "platform/list-images.sh")).splitlines()
    return [x.strip() for x in lines if x.strip() and not x.startswith("#")]


def safe_name(ref: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", ref)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--images-file")
    ap.add_argument("--insecure", action="store_true", help="plain-HTTP source registry (lab rehearsal)")
    ap.add_argument("--skip-wheels", action="store_true")
    ap.add_argument("--skip-charts", action="store_true")
    ap.add_argument("--requirements", nargs="*", default=["requirements/dev.txt"])
    a = ap.parse_args()
    out = Path(a.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    ins = ["--insecure"] if a.insecure else []
    images = []
    for ref in image_list(a.images_file):
        digest = sh("crane", "digest", *ins, ref)
        tar = out / "images" / f"{safe_name(ref)}.tar"
        subprocess.run(["crane", "pull", *ins, f"{ref.split('@')[0]}@{digest}", str(tar)], check=True)
        images.append({"ref": ref, "digest": digest, "file": str(tar.relative_to(out))})
        print(f"image  {ref} -> {digest[:19]}")
    if not a.skip_wheels:
        reqs = [str(ROOT / r) for r in a.requirements]
        subprocess.run(["pip", "download", "-d", str(out / "wheels"), *sum([["-r", r] for r in reqs], [])], check=True)
    if not a.skip_charts:
        v = versions()
        (out / "charts").mkdir(exist_ok=True)
        for repo, chart, key in CHARTS:
            subprocess.run(["helm", "pull", chart, "--repo", repo, "--version", v[key].lstrip("v"),
                            "--destination", str(out / "charts")], check=True)
    if (ROOT / "assets").exists():
        shutil.copytree(ROOT / "assets", out / "assets", dirs_exist_ok=True)
    with tarfile.open(out / "course-repo.tar.gz", "w:gz") as t:
        t.add(ROOT, arcname="mlops-labs", filter=lambda ti: None if any(
            s in ti.name for s in (".venv", "__pycache__", "/data/work", "/mlartifacts", ".git/")) else ti)
    shutil.copy(ROOT / "platform/versions.env", out / "versions.env")
    files = {str(p.relative_to(out)): sha256(p) for p in sorted(out.rglob("*"))
             if p.is_file() and p.name != "BUNDLE.json"}
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "images": images, "files": files, "versions": versions(),
                "crane": sh("crane", "version")}
    (out / "BUNDLE.json").write_text(json.dumps(manifest, indent=2))
    print(f"bundle: {len(images)} images, {len(files)} files -> {out}/BUNDLE.json")


if __name__ == "__main__":
    main()
