#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Build an offline bundle on a connected machine: images, wheels, charts, model assets, repo.

    python platform/airgap/bundle.py --out /media/transfer/mlops-bundle            # everything
    python platform/airgap/bundle.py --out B --images-file my-images.txt --skip-wheels --skip-charts

Every file in the bundle is listed with its SHA-256 in BUNDLE.json, and every
image with the digest it had upstream. On the air-gapped side, load.py refuses
anything whose hash does not match, and pushes images so their digests are
unchanged: digest pins, signatures and Kyverno policies keep working.

The repository tarball holds the files git tracks (`git ls-files`), never the working tree: a participant's
private keys (cosign.key), evidence, results, local databases and scratch files must not cross an air gap. Outside a
git checkout a deny-list applies instead. Wheels are downloaded for the *target* (Linux x86-64, Python 3.12 by default),
not for the machine running this script: see --wheel-platform / --wheel-python / --wheels-for-this-machine.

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


# What never goes into the repository tarball (used when the tree is not a git checkout).
DENY = ("/.venv", "/.git/", "__pycache__", "/data/work", "/mlartifacts", "/mlruns", "/evidence/", "/results/", "/artifacts/",
        "mlflow.db", ".env", "cosign.key", ".pem", ".key", "id_rsa", "kubeconfig", ".tar", ".pyc", ".DS_Store")


def repo_files() -> list[Path]:
    """Files to ship: git-tracked ones, or (no git) everything except the deny-list."""
    try:
        listed = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"], text=True,
                                         stderr=subprocess.DEVNULL).split("\0")
        files = [ROOT / f for f in listed if f]
    except (subprocess.CalledProcessError, FileNotFoundError):
        files = [p for p in ROOT.rglob("*") if not any(d in f"/{p.relative_to(ROOT)}" for d in DENY)]
    return sorted(p for p in files if p.is_file() and not any(p.name == d or p.name.endswith(d)
                                                              for d in ("cosign.key", ".pem", "id_rsa")))


def wheel_args(a) -> list[str]:
    """pip download flags: wheels for the enclave's platform, not for this machine."""
    if a.wheels_for_this_machine:
        return []
    plats = sum([["--platform", p] for p in a.wheel_platform], [])
    return [*plats, "--python-version", a.wheel_python, "--implementation", "cp", "--only-binary=:all:"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--images-file")
    ap.add_argument("--insecure", action="store_true", help="plain-HTTP source registry (lab rehearsal)")
    ap.add_argument("--skip-wheels", action="store_true")
    ap.add_argument("--skip-charts", action="store_true")
    ap.add_argument("--requirements", nargs="*", default=["requirements/dev.txt"])
    ap.add_argument("--wheel-platform", nargs="+", default=["manylinux_2_28_x86_64", "manylinux2014_x86_64"],
                    help="pip platform tags of the enclave's nodes (Linux x86-64 by default)")
    ap.add_argument("--wheel-python", default="3.12", help="Python version of the enclave")
    ap.add_argument("--wheels-for-this-machine", action="store_true",
                    help="download wheels for this machine instead (a rehearsal on one machine)")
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
        subprocess.run(["pip", "download", "-d", str(out / "wheels"), *wheel_args(a),
                        *sum([["-r", r] for r in reqs], [])], check=True)
    if not a.skip_charts:
        v = versions()
        (out / "charts").mkdir(exist_ok=True)
        for repo, chart, key in CHARTS:
            subprocess.run(["helm", "pull", chart, "--repo", repo, "--version", v[key].lstrip("v"),
                            "--destination", str(out / "charts")], check=True)
    if (ROOT / "assets").exists():
        shutil.copytree(ROOT / "assets", out / "assets", dirs_exist_ok=True)
    with tarfile.open(out / "course-repo.tar.gz", "w:gz") as t:
        for f in repo_files():
            t.add(f, arcname=f"mlops-labs/{f.relative_to(ROOT)}")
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
