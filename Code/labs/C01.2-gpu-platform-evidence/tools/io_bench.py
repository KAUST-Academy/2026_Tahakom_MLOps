#!/usr/bin/env python3
"""Measure the data path a training job will actually use.

    python tools/io_bench.py --dir /data/bench --shards 16 --shard-mb 128      # on the GPU node's PVC
    python tools/io_bench.py --dir /tmp/bench --shards 4 --shard-mb 16         # quick laptop run

Three numbers matter for Day 1 planning:
  * sequential shard read MB/s with a cold-ish cache (dataset streaming)
  * random 1 MiB read IOPS (shuffled small-record access)
  * fsync'd checkpoint write MB/s (what blocks a synchronous checkpoint)

Method notes are recorded with the numbers so another team can repeat them.
Page cache is dropped when running as root (`echo 3 > /proc/sys/vm/drop_caches`);
otherwise the read figure is flagged as possibly cache-assisted.
"""
from __future__ import annotations

import argparse
import os
import random
import shutil
import statistics
import time
from pathlib import Path

from mlopslab.evidence import record

MiB = 1 << 20


def drop_caches() -> bool:
    try:
        os.sync()
        Path("/proc/sys/vm/drop_caches").write_text("3\n")
        return True
    except OSError:
        return False


def write_shards(d: Path, n: int, mb: int) -> float:
    block = os.urandom(MiB)
    t0 = time.perf_counter()
    for i in range(n):
        with open(d / f"shard-{i:04d}.bin", "wb") as f:
            for _ in range(mb):
                f.write(block)
            f.flush()
            os.fsync(f.fileno())
    return n * mb / (time.perf_counter() - t0)


def seq_read(d: Path) -> float:
    total = 0
    t0 = time.perf_counter()
    for p in sorted(d.glob("shard-*.bin")):
        with open(p, "rb", buffering=0) as f:
            while chunk := f.read(8 * MiB):
                total += len(chunk)
    return total / MiB / (time.perf_counter() - t0)


def random_read(d: Path, n_reads: int, seed: int = 0) -> float:
    rng = random.Random(seed)
    files = sorted(d.glob("shard-*.bin"))
    sizes = {p: p.stat().st_size for p in files}
    t0 = time.perf_counter()
    for _ in range(n_reads):
        p = rng.choice(files)
        with open(p, "rb", buffering=0) as f:
            f.seek(rng.randrange(0, sizes[p] - MiB) // 4096 * 4096)
            f.read(MiB)
    return n_reads / (time.perf_counter() - t0)


def checkpoint_write(d: Path, mb: int, repeats: int) -> list[float]:
    block = os.urandom(MiB)
    rates = []
    for r in range(repeats):
        p = d / f"ckpt-{r}.pt"
        t0 = time.perf_counter()
        with open(p, "wb") as f:
            for _ in range(mb):
                f.write(block)
            f.flush()
            os.fsync(f.fileno())
        rates.append(mb / (time.perf_counter() - t0))
        p.unlink()
    return rates


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--shards", type=int, default=8)
    ap.add_argument("--shard-mb", type=int, default=64)
    ap.add_argument("--random-reads", type=int, default=200)
    ap.add_argument("--ckpt-mb", type=int, default=512)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--storage-class", default=os.environ.get("STORAGE_CLASS", "unknown"))
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()

    d = Path(a.dir)
    d.mkdir(parents=True, exist_ok=True)
    write_mbps = write_shards(d, a.shards, a.shard_mb)
    cold = drop_caches()
    seq = seq_read(d)
    iops = random_read(d, a.random_reads)
    ckpt = checkpoint_write(d, a.ckpt_mb, a.repeats)
    results = {
        "shard_write_mbps": round(write_mbps, 1),
        "seq_read_mbps": round(seq, 1),
        "seq_read_cache_dropped": cold,
        "random_1mib_read_iops": round(iops, 1),
        "ckpt_write_mbps_median": round(statistics.median(ckpt), 1),
        "ckpt_write_mbps_all": [round(x, 1) for x in ckpt],
    }
    for k, v in results.items():
        print(f"{k:28} {v}")
    record("C01.2", "io_benchmark", {
        "method": {"tool": "tools/io_bench.py", "dir": str(d), "storage_class": a.storage_class,
                   "shards": a.shards, "shard_mb": a.shard_mb, "random_reads": a.random_reads,
                   "ckpt_mb": a.ckpt_mb, "repeats": a.repeats, "fsync": True},
        "results": results,
        "dataset_bytes": a.shards * a.shard_mb * MiB,
    })
    if not a.keep:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
