"""Event path: replay producer and micro-batching consumer (support.requests -> support.predictions, DLQ).

    # producer: replay the fixture as live events (burst for the M4 target: 200 events/s)
    KAFKA_BOOTSTRAP=course-kafka-kafka-bootstrap.kafka:9092 python -m capstone.services.stream replay --rate 50 --burst 200
    # consumer: micro-batch up to 32 events or 50 ms, call the model, publish predictions, commit after publish
    KAFKA_BOOTSTRAP=... MODEL_URL=http://team-a-intent-staging-intent.team-a-staging python -m capstone.services.stream consume

Delivery is at-least-once: offsets are committed only after predictions (or DLQ
records) are produced, and every output carries message_id so the downstream
store can be idempotent. Poison messages go to support.dlq after 3 attempts with
the error, never blocking the partition. MemoryBus runs the same logic in tests.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from collections import deque

import httpx

REQUESTS, PREDICTIONS, DLQ = "support.requests", "support.predictions", "support.dlq"


class MemoryBus:
    """In-process stand-in for Kafka with the same three operations the consumer uses."""

    def __init__(self):
        self.topics: dict[str, deque] = {}
        self.committed = 0

    def produce(self, topic: str, key: str, value: dict) -> None:
        self.topics.setdefault(topic, deque()).append((key, value))

    def poll_batch(self, topic: str, max_n: int, timeout_s: float) -> list[tuple[str, dict]]:
        q, out, end = self.topics.setdefault(topic, deque()), [], time.time() + timeout_s
        while len(out) < max_n and (q or time.time() < end):
            if q:
                out.append(q.popleft())
            else:
                time.sleep(0.001)
        return out

    def commit(self) -> None:
        self.committed += 1

    def flush(self) -> None:
        pass


class KafkaBus:
    def __init__(self, bootstrap: str, group: str = "intent-consumer"):
        from confluent_kafka import Consumer, Producer

        self.p = Producer({"bootstrap.servers": bootstrap, "enable.idempotence": True, "acks": "all",
                           "linger.ms": 5})
        self.c = Consumer({"bootstrap.servers": bootstrap, "group.id": group, "enable.auto.commit": False,
                           "auto.offset.reset": "earliest"})
        self.subscribed = False

    def produce(self, topic, key, value):
        self.p.produce(topic, key=key, value=json.dumps(value, ensure_ascii=False).encode())

    def poll_batch(self, topic, max_n, timeout_s):
        if not self.subscribed:
            self.c.subscribe([topic])
            self.subscribed = True
        msgs = self.c.consume(num_messages=max_n, timeout=timeout_s)
        return [(m.key().decode() if m.key() else "", json.loads(m.value())) for m in msgs if not m.error()]

    def commit(self):
        self.c.commit(asynchronous=False)

    def flush(self):
        self.p.flush(10)


def process_batch(bus, batch: list[tuple[str, dict]], model_url: str, client: httpx.Client, attempts: dict) -> dict:
    """Score a batch; publish predictions; route poison events to the DLQ. Returns counters."""
    good = [(k, v) for k, v in batch if isinstance(v.get("text"), str) and 0 < len(v["text"]) <= 512]
    for k, v in batch:
        if (k, v) not in good:
            bus.produce(DLQ, k, {**v, "error": "invalid event (text missing or too long)", "attempts": 1})
    stats = {"scored": 0, "dlq": len(batch) - len(good), "retried": 0}
    if not good:
        return stats
    try:
        r = client.post(f"{model_url}/v1/predict", json={"texts": [v["text"] for _, v in good]},
                        headers={"x-request-deadline-ms": "2000"})
        r.raise_for_status()
        body = r.json()
        for (k, v), p in zip(good, body["predictions"]):
            bus.produce(PREDICTIONS, k, {"message_id": v["message_id"], "intent": p["intent"],
                                         "confidence": p["confidence"], "model_version": body["model_version"],
                                         "trace_id": body.get("trace_id"), "event_time": v.get("event_time"),
                                         "scored_at": time.time()})
        stats["scored"] = len(good)
    except httpx.HTTPError as exc:
        for k, v in good:
            n = attempts.get(v["message_id"], 0) + 1
            attempts[v["message_id"]] = n
            if n >= 3:
                bus.produce(DLQ, k, {**v, "error": f"model call failed: {exc.__class__.__name__}", "attempts": n})
                stats["dlq"] += 1
            else:
                bus.produce(REQUESTS, k, v)      # re-enqueue; ordering per key is not required for scoring
                stats["retried"] += 1
    return stats


def consume(bus, model_url: str, max_batch: int = 32, max_wait_s: float = 0.05, max_batches: int | None = None):
    attempts, totals, n = {}, {"scored": 0, "dlq": 0, "retried": 0}, 0
    with httpx.Client(timeout=5) as client:
        while max_batches is None or n < max_batches:
            batch = bus.poll_batch(REQUESTS, max_batch, max_wait_s)
            if not batch:
                if max_batches is not None:
                    break
                continue
            s = process_batch(bus, batch, model_url, client, attempts)
            bus.flush()
            bus.commit()                          # after the outputs are produced: at-least-once
            for k in totals:
                totals[k] += s[k]
            n += 1
    return totals


def replay(bus, rate: float, burst: float | None, seconds: float, split: str = "replay_baseline") -> int:
    from mlopslab.data import load_split

    df = load_split(split)
    sent, t0 = 0, time.time()
    for row in df.itertuples():
        elapsed = time.time() - t0
        if elapsed > seconds:
            break
        r = burst if burst and 20 <= elapsed < 40 else rate      # 20 s burst window
        bus.produce(REQUESTS, row.message_id, {"message_id": row.message_id, "text": row.text, "channel": row.channel,
                                               "lang": row.lang, "event_time": row.event_time})
        sent += 1
        time.sleep(1 / r)
    bus.flush()
    return sent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["replay", "consume"])
    ap.add_argument("--rate", type=float, default=50)
    ap.add_argument("--burst", type=float)
    ap.add_argument("--seconds", type=float, default=120)
    a = ap.parse_args()
    bus = KafkaBus(os.environ["KAFKA_BOOTSTRAP"])
    if a.cmd == "replay":
        print(f"sent {replay(bus, a.rate, a.burst, a.seconds)} events")
    else:
        consume(bus, os.environ.get("MODEL_URL", "http://localhost:8080"))


if __name__ == "__main__":
    main()
