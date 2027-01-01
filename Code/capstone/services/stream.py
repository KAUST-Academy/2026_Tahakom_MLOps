# Tahakom MLOps course v6.5
"""Event path: replay producer and micro-batching consumer (support.requests -> support.predictions, DLQ).

    # producer: replay the fixture as live events (burst for the M4 target: 200 events/s)
    KAFKA_BOOTSTRAP=course-kafka-kafka-bootstrap.kafka:9092 python -m capstone.services.stream replay --rate 50 --burst 200
    # consumer: micro-batch up to 32 events or 50 ms, call the model, publish predictions, commit after publish
    KAFKA_BOOTSTRAP=... MODEL_URL=http://team-a-intent-staging-intent.team-a-staging python -m capstone.services.stream consume

Commit only after all deliveries succeed. A crash before commit can replay outputs.
Use message_id for downstream deduplication. Retry records carry their own counts.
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
        self.enqueued = self.delivered = self.failed = 0
        self.blocked = False

    def _delivery(self, err, msg):
        if err is None:
            self.delivered += 1
        else:
            self.failed += 1

    def produce(self, topic, key, value):
        self.p.produce(topic, key=key, value=json.dumps(value, ensure_ascii=False).encode(),
                       on_delivery=self._delivery)
        self.enqueued += 1
        self.p.poll(0)

    def poll_batch(self, topic, max_n, timeout_s):
        if not self.subscribed:
            self.c.subscribe([topic])
            self.subscribed = True
        msgs = self.c.consume(num_messages=max_n, timeout=timeout_s)
        return [(m.key().decode() if m.key() else "", json.loads(m.value())) for m in msgs if not m.error()]

    def commit(self):
        if self.blocked or self.enqueued:
            raise RuntimeError("Unconfirmed outputs")
        offsets = self.c.commit(asynchronous=False)
        if any(part.error is not None for part in (offsets or [])):
            raise RuntimeError("Offset commit failed")

    def flush(self):
        pending = self.p.flush(10)
        outstanding = max(pending, self.enqueued - self.delivered - self.failed)
        report = dict(enqueued=self.enqueued, delivered=self.delivered,
                      failed=self.failed, outstanding=outstanding)
        if self.blocked or outstanding or self.failed or self.delivered != self.enqueued:
            self.blocked = True
            raise RuntimeError(f"Delivery incomplete: {report}")
        self.enqueued = self.delivered = self.failed = 0
        return report


def process_batch(bus, batch, model_url, client, attempts=None):
    """The legacy attempts argument is accepted for callers of the original lab."""
    good, outputs = [], []
    for k, v in batch:
        text = v.get("text")
        if isinstance(text, str) and 0 < len(text) <= 512 and v.get("message_id"):
            good.append((k, v))
        else:
            outputs.append((DLQ, k, {**v, "error": "invalid text or missing ID", "attempts": 1}))
    if good:
        try:
            r = client.post(f"{model_url}/v1/predict", json={"texts": [v["text"] for _, v in good]},
                            headers={"x-request-deadline-ms": "2000"})
            r.raise_for_status()
            body = r.json()
            preds = body.get("predictions") if isinstance(body, dict) else None
            if not isinstance(preds, list) or len(preds) != len(good):
                raise ValueError("Incomplete or oversized prediction batch")
            # The lab API returns predictions in input order. Check IDs when supplied.
            for (k, v), p in zip(good, preds):
                if not isinstance(p, dict) or p.get("message_id", v["message_id"]) != v["message_id"]:
                    raise ValueError("Prediction mismatch")
                if not p.get("intent") or p.get("confidence") is None or not body.get("model_version"):
                    raise ValueError("Missing prediction fields")
        except (httpx.HTTPError, ValueError) as exc:
            for k, v in good:
                n = v.get("attempts", 0) + 1
                if n >= 3:
                    outputs.append((DLQ, k, {**v, "attempts": n, "error": type(exc).__name__}))
                else:
                    outputs.append((REQUESTS, k, {**v, "attempts": n}))
        else:
            for (k, v), p in zip(good, preds):
                outputs.append((PREDICTIONS, k, {"message_id": v["message_id"], "intent": p["intent"],
                    "confidence": p["confidence"], "model_version": body["model_version"],
                    "trace_id": body.get("trace_id"), "event_time": v.get("event_time"),
                    "scored_at": time.time()}))
    for topic, key, record in outputs:
        bus.produce(topic, key, record)
    bus.flush()  # raises on failed or outstanding deliveries
    return {label: sum(t == topic for t, _, _ in outputs)
            for label, topic in (("scored", PREDICTIONS), ("retried", REQUESTS), ("dlq", DLQ))}


def consume(bus, model_url: str, max_batch: int = 32, max_wait_s: float = 0.05, max_batches: int | None = None):
    totals, n = {"scored": 0, "dlq": 0, "retried": 0}, 0
    with httpx.Client(timeout=5) as client:
        while max_batches is None or n < max_batches:
            batch = bus.poll_batch(REQUESTS, max_batch, max_wait_s)
            if not batch:
                if max_batches is not None:
                    break
                continue
            s = process_batch(bus, batch, model_url, client)
            bus.commit()  # only after process_batch confirms all deliveries
            for k in totals:
                totals[k] += s[k]
            n += 1
    return totals


def replay(bus, rate: float, burst: float | None, seconds: float, split: str = "replay_baseline") -> int:
    from mlopslab.data import load_split

    df = load_split(split)
    enqueued, t0 = 0, time.time()
    for row in df.itertuples():
        elapsed = time.time() - t0
        if elapsed > seconds:
            break
        r = burst if burst and 20 <= elapsed < 40 else rate      # 20 s burst window
        bus.produce(REQUESTS, row.message_id, {"message_id": row.message_id, "text": row.text,
                                               "channel": row.channel, "lang": row.lang,
                                               "event_time": row.event_time})
        enqueued += 1
        time.sleep(1 / r)
    report = bus.flush()
    if report is not None:
        print(report)
    return enqueued


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["replay", "consume"])
    ap.add_argument("--rate", type=float, default=50)
    ap.add_argument("--burst", type=float)
    ap.add_argument("--seconds", type=float, default=120)
    a = ap.parse_args()
    bus = KafkaBus(os.environ["KAFKA_BOOTSTRAP"])
    if a.cmd == "replay":
        print(f"enqueued {replay(bus, a.rate, a.burst, a.seconds)} events")
    else:
        consume(bus, os.environ.get("MODEL_URL", "http://localhost:8080"))


if __name__ == "__main__":
    main()
