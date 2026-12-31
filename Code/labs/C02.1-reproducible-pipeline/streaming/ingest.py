#!/usr/bin/env python3
# Tahakom MLOps course v6.4
"""Streaming ingestion into the landing zone: replay, validate, land, crash, resume.

    python streaming/ingest.py produce --events 2000          # replay as live events (+ resends, bad, late)
    python streaming/ingest.py consume --crash-after 3        # dies after landing batch 3, before commit
    python streaming/ingest.py consume                        # resumes from the committed offset
    python streaming/ingest.py verify --record                # no loss, no duplicate rows, DLQ complete
    # contrast: commit first, then write (what auto-commit does), crash in between: verify reports lost events
    python streaming/ingest.py consume --commit-before-write --crash-after 3

Local route: ``LogBus`` is an append-only JSONL log plus a committed consumer
offset in a file, which are the two Kafka properties this lab is about. Cluster
route: ``--bootstrap "$KAFKA_BOOTSTRAP"`` uses Kafka itself (topic support.raw,
consumer group landing-writer, manual commit); the consumer code is the same.

Delivery is at-least-once: the offset is committed only after the batch is on
disk, so a crash between "written" and "committed" replays the batch. The sink
makes that harmless: file names are keyed by the batch's first offset (a replay
overwrites the same file) and message_ids already landed are dropped (producer
resends are not replays). At-least-once delivery plus an idempotent sink is
what "exactly once" means for a landing zone.

Events are partitioned by event time, not arrival time, so a late event lands
in an older partition: the reason C02.2 publishes a partition only after a
lateness window closes.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from mlopslab.data import CHANNELS, SplitSpec, make_split

TOPIC, GROUP = "support.raw", "landing-writer"
REQUIRED = {"message_id": str, "text": str, "lang": str, "channel": str, "event_time": str}
MAX_TEXT = 2000


# ------------------------------------------------------------------ buses
class LogBus:
    """Kafka's contract in two files: an append-only log and a committed offset per group."""

    def __init__(self, root: Path, topic: str = TOPIC, group: str = GROUP):
        self.log = root / f"{topic}.log"
        self.offset_file = root / f"{topic}.{group}.offset"
        root.mkdir(parents=True, exist_ok=True)
        self._lines: list[str] | None = None

    def produce(self, key: str, value: dict) -> None:
        with self.log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(value, ensure_ascii=False) + "\n")

    def flush(self) -> None:
        pass

    def committed(self) -> int:
        return int(self.offset_file.read_text()) if self.offset_file.exists() else 0

    def poll(self, max_n: int) -> list[tuple[int, dict]]:
        if self._lines is None:
            self._lines = self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []
            self._pos = self.committed()
        out = [(o, json.loads(self._lines[o])) for o in range(self._pos, min(self._pos + max_n, len(self._lines)))]
        self._pos += len(out)
        return out

    def commit(self, next_offset: int) -> None:
        tmp = self.offset_file.with_suffix(".tmp")
        tmp.write_text(str(next_offset))
        os.replace(tmp, self.offset_file)


class KafkaLandingBus:
    """The same three calls against Kafka (confluent-kafka); offsets are Kafka's."""

    def __init__(self, bootstrap: str, topic: str = TOPIC, group: str = GROUP):
        from confluent_kafka import Consumer, Producer

        self.topic = topic
        self.p = Producer({"bootstrap.servers": bootstrap, "enable.idempotence": True, "acks": "all"})
        self.c = Consumer({"bootstrap.servers": bootstrap, "group.id": group, "enable.auto.commit": False,
                           "auto.offset.reset": "earliest", "session.timeout.ms": 10000})   # a crashed consumer blocks the group this long
        self.c.subscribe([topic])
        self._first = None

    def produce(self, key: str, value: dict) -> None:
        self.p.produce(self.topic, key=key, value=json.dumps(value, ensure_ascii=False).encode())
        self.p.poll(0)

    def flush(self) -> None:
        self.p.flush(30)

    def committed(self) -> int:
        from confluent_kafka import TopicPartition

        offs = self.c.committed([TopicPartition(self.topic, 0)], timeout=60)
        return max(offs[0].offset, 0) if offs else 0

    def poll(self, max_n: int) -> list[tuple[int, dict]]:
        msgs, deadline = [], time.monotonic() + 60
        while not msgs:                                # joining the group takes seconds: empty means empty only once assigned
            assigned = bool(self.c.assignment())
            msgs = self.c.consume(num_messages=max_n, timeout=5)
            if assigned or time.monotonic() > deadline:
                break
        return [(m.offset(), json.loads(m.value())) for m in msgs if not m.error()]

    def commit(self, next_offset: int) -> None:
        self.c.commit(asynchronous=False)


def make_bus(a) -> LogBus | KafkaLandingBus:
    return KafkaLandingBus(a.bootstrap) if a.bootstrap else LogBus(Path(a.root) / "bus")


# ------------------------------------------------------------------ produce
def produce(a) -> dict:
    """Replay a deterministic day of traffic with the faults a real upstream has."""
    rng = random.Random(2101)
    df = make_split(SplitSpec(n=a.events, start=datetime(2026, 4, 7, tzinfo=timezone.utc), days=3), 2101,
                    id_prefix="evt")
    events = df.drop(columns=["intent", "segment"]).to_dict("records")
    late = rng.sample(range(len(events)), int(a.late_rate * len(events)))
    for i in late:                                     # arrives now, happened two days earlier
        t = datetime.fromisoformat(events[i]["event_time"]) - timedelta(days=2)
        events[i]["event_time"] = t.isoformat()
    bad_ids = []
    for i in rng.sample(range(len(events)), int(a.bad_rate * len(events))):
        kind = rng.choice(["missing_text", "bad_time", "bad_channel", "oversize"])
        e = events[i]
        if kind == "missing_text":
            e.pop("text")
        elif kind == "bad_time":
            e["event_time"] = "07/04/2026 10:00"
        elif kind == "bad_channel":
            e["channel"] = "fax"
        else:
            e["text"] = e["text"] + " x" * MAX_TEXT
        bad_ids.append(e["message_id"])
    stream = list(events)
    resends = [dict(events[i]) for i in rng.sample(range(len(events)), int(a.dup_rate * len(events)))]
    for r in resends:                                  # producer retry after a lost ack: same id, later offset
        stream.insert(rng.randrange(len(stream) + 1), r)
    bus = make_bus(a)
    for e in stream:
        bus.produce(e["message_id"], e)
    bus.flush()
    expected = {"produced": len(stream), "unique_ids": len(events), "resends": len(resends),
                "invalid_ids": sorted(bad_ids), "late_ids": sorted(events[i]["message_id"] for i in late),
                "valid_ids": sorted({e["message_id"] for e in events} - set(bad_ids))}
    out = Path(a.root)
    out.mkdir(parents=True, exist_ok=True)
    (out / "expected.json").write_text(json.dumps(expected, indent=1))
    print(f"produced {len(stream)} events to {TOPIC}: {len(events)} unique, {len(resends)} resends, "
          f"{len(bad_ids)} invalid, {len(late)} late")
    return expected


# ------------------------------------------------------------------ consume
def validate(e: dict) -> str | None:
    """None if the event may land; otherwise the reason (never the content)."""
    for k, t in REQUIRED.items():
        if not isinstance(e.get(k), t) or e.get(k) == "":
            return f"missing_or_wrong_type:{k}"
    if e["lang"] not in {"en", "ar"}:
        return "lang_out_of_domain"
    if e["channel"] not in CHANNELS:
        return "channel_out_of_domain"
    if len(e["text"]) > MAX_TEXT:
        return "text_too_long"
    try:
        t = datetime.fromisoformat(e["event_time"])
    except ValueError:
        return "event_time_unparseable"
    if t.tzinfo is None:
        return "event_time_without_timezone"
    return None


def landed_ids(landing: Path, exclude: set[Path] = frozenset()) -> set[str]:
    ids: set[str] = set()
    for f in landing.glob("date=*/part-*.parquet"):
        if f not in exclude:
            ids.update(pd.read_parquet(f, columns=["message_id"])["message_id"])
    return ids


def land(landing: Path, batch: list[tuple[int, dict]]) -> tuple[int, int]:
    """Write one batch, partitioned by event date. Returns (rows written, resends dropped)."""
    first = batch[0][0]
    by_day: dict[str, list[dict]] = defaultdict(list)
    for off, e in batch:
        by_day[e["event_time"][:10]].append({**e, "_offset": off})
    targets = {d: landing / f"date={d}" / f"part-{first:08d}.parquet" for d in by_day}
    seen = landed_ids(landing, exclude=set(targets.values()))   # a replay of this batch overwrites itself
    written = dropped = 0
    for day, rows in by_day.items():
        fresh, ids = [], set()
        for r in rows:
            if r["message_id"] in seen or r["message_id"] in ids:
                dropped += 1
                continue
            ids.add(r["message_id"])
            fresh.append(r)
        if not fresh:
            continue
        target = targets[day]
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        pd.DataFrame(fresh).to_parquet(tmp, index=False)
        os.replace(tmp, target)                        # atomic: a reader never sees half a file
        written += len(fresh)
    return written, dropped


def consume(a) -> dict:
    root = Path(a.root)
    landing, dlq_file = root / "landing", root / "dlq.jsonl"
    bus = make_bus(a)
    start = bus.committed()
    c = Counter()
    dlq_lines = []
    while True:
        batch = bus.poll(a.batch)
        if not batch:
            break
        if a.commit_before_write:                      # the anti-pattern: auto-commit style
            bus.commit(batch[-1][0] + 1)
            if a.crash_after and c["batches"] + 1 == a.crash_after:
                _crash(root, start, c, batch, bus, "after commit, before landing")
        good = []
        for off, e in batch:
            reason = validate(e)
            if reason:
                dlq_lines.append({"offset": off, "message_id": e.get("message_id"), "reason": reason})
            else:
                good.append((off, e))
        if good:
            w, d = land(landing, good)
            c["rows_written"] += w
            c["resends_dropped"] += d
        if dlq_lines:
            with dlq_file.open("a", encoding="utf-8") as f:
                f.writelines(json.dumps(x) + "\n" for x in dlq_lines)
            c["dlq"] += len(dlq_lines)
            dlq_lines = []
        c["batches"] += 1
        c["events"] += len(batch)
        if a.crash_after and c["batches"] == a.crash_after:
            _crash(root, start, c, batch, bus, "after landing, before commit")
        bus.commit(batch[-1][0] + 1)
    end = bus.committed()
    _log_run(root, start, end, c, crashed=False)
    print(f"consumed offsets {start}..{end - 1}: {dict(c)}")
    return dict(c)


def _crash(root: Path, start: int, c: Counter, batch, bus, where: str) -> None:
    _log_run(root, start, None, c, crashed=True)
    print(f"CRASH {where} (batch offsets {batch[0][0]}..{batch[-1][0]}); "
          f"committed offset is {bus.committed()}")
    sys.stdout.flush()
    os._exit(17)                                       # like kill -9: no cleanup


def _log_run(root: Path, start: int, end: int | None, c: Counter, crashed: bool) -> None:
    with (root / "consumer_runs.jsonl").open("a") as f:
        f.write(json.dumps({"start_offset": start, "end_offset": end, "crashed": crashed, **c}) + "\n")


# ------------------------------------------------------------------ verify
def verify(a) -> dict:
    root = Path(a.root)
    exp = json.loads((root / "expected.json").read_text())
    parts = sorted((root / "landing").glob("date=*/part-*.parquet"))
    df = pd.concat([pd.read_parquet(p).assign(_file=str(p.relative_to(root))) for p in parts], ignore_index=True)
    runs = [json.loads(x) for x in (root / "consumer_runs.jsonl").read_text().splitlines()]
    dlq = [json.loads(x) for x in (root / "dlq.jsonl").read_text().splitlines()] if (root / "dlq.jsonl").exists() else []
    valid = set(exp["valid_ids"])
    landed = set(df["message_id"])
    late = set(exp["late_ids"]) & landed
    late_ok = all(df.loc[df["message_id"] == m, "_file"].str.contains(
        df.loc[df["message_id"] == m, "event_time"].iloc[0][:10]).all() for m in sorted(late)[:50])
    crashed = [r for r in runs if r["crashed"]]
    result = {
        "bus": "kafka" if a.bootstrap else "logbus",
        "produced_events": exp["produced"], "unique_events": exp["unique_ids"], "resends": exp["resends"],
        "valid_expected": len(valid), "landed_rows": len(df), "landed_unique": len(landed),
        "duplicates_written": len(df) - len(landed), "lost": len(valid - landed), "unexpected": len(landed - valid),
        "dlq_events": len(dlq), "dlq_unique_ids": len({d["message_id"] for d in dlq}),
        "dlq_matches_invalid": {d["message_id"] for d in dlq} == set(exp["invalid_ids"]),
        "dlq_reasons": dict(Counter(d["reason"].split(":")[0] for d in dlq)),
        "late_events": len(late), "late_in_event_time_partition": late_ok,
        "partitions": sorted({p.parent.name for p in parts}),
        "consumer_runs": len(runs), "crash_observed": bool(crashed),
        "resumed_from_offset": runs[-1]["start_offset"] if crashed else None,
        "events_redelivered": sum(r["events"] for r in runs) - exp["produced"],
        "semantics": "at-least-once delivery, commit after write, idempotent sink",
    }
    ok = result["lost"] == 0 and result["duplicates_written"] == 0 and result["unexpected"] == 0 \
        and result["dlq_matches_invalid"]
    result["passed"] = ok
    print(json.dumps(result, indent=1))
    print("PASS: no loss, no duplicate rows, every invalid event in the DLQ" if ok else "FAIL")
    if a.record:
        from mlopslab.evidence import record

        record("C02.1", "stream_ingest", result, route="cluster" if a.bootstrap else "cpu")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["produce", "consume", "verify", "reset"])
    ap.add_argument("--root", default="../../data/work/c021-stream")
    ap.add_argument("--bootstrap", default=os.environ.get("KAFKA_BOOTSTRAP", ""))
    ap.add_argument("--events", type=int, default=2000)
    ap.add_argument("--dup-rate", type=float, default=0.03)
    ap.add_argument("--bad-rate", type=float, default=0.01)
    ap.add_argument("--late-rate", type=float, default=0.02)
    ap.add_argument("--batch", type=int, default=200)
    ap.add_argument("--crash-after", type=int, default=0, help="exit after landing this batch, before commit")
    ap.add_argument("--commit-before-write", action="store_true",
                    help="commit the offset before landing the batch (shows how data is lost)")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "reset":
        import shutil

        shutil.rmtree(a.root, ignore_errors=True)
        print(f"removed {a.root}")
        return 0
    if a.cmd == "produce":
        produce(a)
    elif a.cmd == "consume":
        consume(a)
    else:
        return 0 if verify(a)["passed"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
