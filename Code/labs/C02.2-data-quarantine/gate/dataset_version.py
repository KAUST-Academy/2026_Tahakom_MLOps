#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Record which dataset versions exist and prove that an old one can be restored exactly.

    python gate/dataset_version.py --root ../../data/work/c022 --record

Run it after the DVC commands in the README: two tagged versions of
``published/`` (v1 before the repairs, v2 after), pushed to the DVC remote, and
the workspace checked out back at v1. The script reads, it never changes
anything:

  versions   for every git tag: the directory hash DVC stored in published.dvc
  restored   which tag the workspace's published.dvc points at, and whether the
             files on disk match it (``dvc status``: nothing changed)
  remote     whether every version's data is in the remote (``dvc status -c``),
             i.e. whether a colleague or a CI runner could restore it too
  visible    the partitions a consumer would read now (``_manifest.json``)

The tag and its directory hash are what a training run logs (C03.1 tags its
MLflow run with the digest): "which data trained this model" becomes a lookup.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import yaml


def sh(root: Path, *cmd: str) -> tuple[int, str]:
    r = subprocess.run(list(cmd), cwd=root, text=True, capture_output=True)
    return r.returncode, (r.stdout + r.stderr).strip()


def dvc_out(text: str) -> dict:
    out = yaml.safe_load(text)["outs"][0]
    return {"md5": out["md5"], "nfiles": out.get("nfiles"), "size": out.get("size")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="../../data/work/c022")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    if not (root / ".dvc").exists():
        raise SystemExit(f"{root} is not a DVC project yet: run the dvc init commands in the README first")

    _, tags = sh(root, "git", "tag", "--sort=creatordate")
    versions = []
    for tag in tags.split():
        code, text = sh(root, "git", "show", f"{tag}:published.dvc")
        if code == 0:
            versions.append({"tag": tag, **dvc_out(text)})
    current = dvc_out((root / "published.dvc").read_text())
    code, status = sh(root, "dvc", "status", "published.dvc")
    on_disk_ok = code == 0 and ("up to date" in status.lower() or "unchanged" in status.lower() or status == "")
    restored = next((v["tag"] for v in versions if v["md5"] == current["md5"]), None)
    code_c, remote = sh(root, "dvc", "status", "-c", "--all-tags")
    remote_ok = code_c == 0 and ("in sync" in remote.lower() or "up to date" in remote.lower() or remote == "")
    manifest = json.loads((root / "published" / "_manifest.json").read_text())
    visible = sorted(p if isinstance(p, str) else p.get("date", str(p)) for p in manifest.get("partitions", manifest))

    result = {"versions": versions, "distinct_versions": len({v["md5"] for v in versions}),
              "restored_tag": restored, "restored_matches": bool(restored) and on_disk_ok,
              "remote_in_sync": remote_ok, "visible_partitions": visible, "tool": "dvc " + sh(root, "dvc", "--version")[1]}
    for v in versions:
        print(f"{v['tag']:4} {v['md5']}  files={v['nfiles']}")
    print(f"workspace -> {restored or 'untagged'}; files match: {on_disk_ok}; remote complete: {remote_ok}")
    print(f"visible partitions now: {visible}")
    if a.record:
        from mlopslab.evidence import record

        record("C02.2", "dataset_version", result, route="cpu")
    ok = result["distinct_versions"] >= 2 and result["restored_matches"] and remote_ok
    if not ok:
        print("not yet: need two tagged versions, a clean checkout of one of them, and dvc push done")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
