# Tahakom MLOps course v6.4
"""Offline regression tests. Run from Code/ with unittest discovery."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx

from capstone.services import stream as s


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.batch = [(k, {"text": "test", "message_id": k}) for k in ("a", "b")]
        self.pred = {"intent": "test", "confidence": 0.8}
        self.bus = s.KafkaBus.__new__(s.KafkaBus)
        self.bus.p = Mock()
        self.bus.c = Mock()
        self.bus.c.commit.return_value = []
        self.bus.enqueued = self.bus.delivered = self.bus.failed = 0
        self.bus.blocked = False
        self.bus.p.flush.return_value = 0
        self.out = []
        self.delivery = "ok"
        def send(topic, key, value, on_delivery):
            self.out.append((topic, key, json.loads(value)))
            if self.delivery != "pending":
                on_delivery(None if self.delivery == "ok" else "failed", None)
        self.bus.p.produce.side_effect = send

    def run_batch(self, preds):
        self.bus.poll_batch = Mock(return_value=self.batch)
        response = httpx.Response(200, request=httpx.Request("POST", "http://example.test"),
                                  json={"model_version": "1", "predictions": preds})
        with patch.object(s.httpx, "Client") as client:
            client.return_value.__enter__.return_value.post.return_value = response
            return s.consume(self.bus, "http://example.test", max_batches=1)

    def test_pending_prediction_blocks_commit(self):
        self.batch = self.batch[:1]
        self.delivery = "pending"
        self.bus.p.flush.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "outstanding"):
            self.run_batch([self.pred])
        self.bus.c.commit.assert_not_called()

    def test_failed_delivery_blocks_commit_even_with_empty_queue(self):
        self.delivery = "failed"
        with self.assertRaisesRegex(RuntimeError, "failed"):
            self.run_batch([self.pred]*2)
        self.bus.c.commit.assert_not_called()

    def test_short_response_requeues_both_without_partial_success(self):
        result = self.run_batch([self.pred])
        self.assertEqual(result, dict(scored=0, retried=2, dlq=0))
        self.assertEqual([(t,v["message_id"],v["attempts"]) for t,k,v in self.out],
                         [(s.REQUESTS,"a",1),(s.REQUESTS,"b",1)])
        self.bus.c.commit.assert_called_once_with(asynchronous=False)

    def test_reversed_ids(self):
        self.assertEqual(self.run_batch([dict(self.pred,message_id=k) for k in "ba"])["retried"],2)

    def test_failed_retry_blocks_commit(self):
        self.delivery = "failed"
        with self.assertRaises(RuntimeError):
            self.run_batch([])
        self.bus.c.commit.assert_not_called()

    def test_failed_dlq_blocks_commit(self):
        self.delivery = "failed"
        self.batch = [("a", {"text": "", "message_id": "a"})]
        with self.assertRaises(RuntimeError):
            self.run_batch([])
        self.bus.c.commit.assert_not_called()

    def test_retry_survives_worker_change(self):
        for attempt in range(1,4):
            self.out.clear()
            result = self.run_batch([])
            self.assertEqual(result["dlq"],2 if attempt==3 else 0)
            self.assertEqual([v["attempts"] for _,_,v in self.out],[attempt]*2)
            self.batch = [(v["message_id"],v) for _,_,v in self.out]
        self.assertEqual([t for t,_,_ in self.out],[s.DLQ]*2)

    def test_mixed_batch(self):
        self.batch[1][1]["text"] = "x"*900
        self.assertEqual(self.run_batch([self.pred]),dict(scored=1,retried=0,dlq=1))

    def test_replay_report(self):
        row = SimpleNamespace(message_id="a",text="text",channel="app",lang="en",event_time=0)
        data = Mock()
        data.load_split.return_value.itertuples.return_value = [row]
        with patch.dict("sys.modules",{"mlopslab":Mock(),"mlopslab.data":data}), patch("builtins.print") as log:
            self.assertEqual(s.replay(self.bus,100,None,2),1)
            log.assert_called_once_with(dict(enqueued=1,delivered=1,failed=0,outstanding=0))
