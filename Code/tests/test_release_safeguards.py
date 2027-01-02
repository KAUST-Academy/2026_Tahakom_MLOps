# Tahakom MLOps course v6.7
"""Offline regression cases for cache state, evidence isolation and latency."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, AsyncMock, patch
import yaml

ROOT = Path(__file__).resolve().parents[1]
R = ROOT/'labs/C10.1-canary-rollback'
L = ROOT/'labs/C07.1-llm-serving'
sys.path[:0] = [str(ROOT/'src'), str(R/'tools'), str(L/'tools')]
import release
import preflight
import verify_cache
from mlopslab import evidence


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


image = 'registry.example/test@sha256:'+'a'*64
load = module('intent_bench', ROOT/'labs/C05.1-serving-platforms/bench/load.py')
bench = module('llm_bench', L/'bench/bench_llm.py')
soak = module('soak_metrics', ROOT/'capstone/tools/soak_report.py')


class Safeguards(unittest.TestCase):
    def test_cache(self):
        with patch.dict(os.environ, VLLM_IMAGE=image):
            for state in ('on','off'):
                args = preflight.profile('single',state)[0]['spec']['template']['spec']['containers'][0]['args']
                verify_cache.verify(args,state)
                with self.assertRaises(SystemExit):
                    verify_cache.verify(args, 'off' if state == 'on' else 'on')
        for args in ([], ['--enable-prefix-caching','--no-enable-prefix-caching']):
            with self.assertRaises(SystemExit):
                verify_cache.verify(args, 'off')

    def test_release_digests(self):
        ro = yaml.safe_load((R/'rollouts/rollout.yaml').read_text().replace('COURSE_IMAGE_DIGEST',image))
        candidates = [release.candidate(ro,'2',*x) for x in [(0,0,0),(200,.2,0),(0,0,.3)]]
        self.assertEqual(len({release.validate(c) for c in candidates}),3)
        candidates[1]['spec']['template']['metadata']['annotations'][release.TUPLE] = release.validate(candidates[0])
        with self.assertRaises(ValueError):
            release.validate(candidates[1])

    def test_preservation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(evidence,'EVIDENCE_DIR',Path(tmp)):
            root = Path(tmp)/'C10.1'
            def log(name, data, route='cluster'):
                return evidence.record('C10.1',name,data,route)
            gate = dict(tuple='release-a',rollout_uid='uid',parent_revision='1',decision='PROMOTE')
            log('governance_gate',gate)
            context = dict(tuple='release-a',rollout_uid='uid',revision='2',run_id='test')
            a = log('canary',dict(context,analysis=[{'name':'run'}]))
            b = log('release_tuple',context)
            index = evidence.accept_cluster(a,b)
            before = {p:p.read_bytes() for p in root.glob('*.json')}
            cpu = log('canary',dict(tuple='local',revision='local-v2'),'cpu')
            log('release_tuple',dict(tuple='local',revision='local-v2'),'cpu')
            self.assertIn('cpu',cpu.parts)
            self.assertTrue(all(p.read_bytes()==v for p,v in before.items()))
            self.assertEqual(json.loads(index.read_text())['revision'],'2')
            log('governance_gate',dict(gate,decision='BLOCK'))
            with self.assertRaises(ValueError):
                evidence.accept_cluster(a,b)
            self.assertEqual(index.read_bytes(),before[index])

    def test_partial_streams_are_isolated(self):
        import httpx

        async def exercise():
            prefix = 'data:{"choices":[{"delta":{"content":"word"}}]}\n\n' * 2
            done = 'data: [DONE]\n\n'
            tails = {
                "invalid_json": "data: {bad}\n\n" + done,
                "invalid_delta": 'data: {"choices":[{"delta":null}]}\n\n' + done,
                "server_error_event": 'data: {"error":{"message":"failed"}}\n\n' + done,
                "incomplete_stream": "",
                "valid": done,
            }

            def respond(request):
                key = json.loads(request.content)["model"]
                return httpx.Response(200, text=prefix + tails[key])

            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                results = await asyncio.gather(*(
                    bench.one(client, "https://example.invalid/v1", {"model": key})
                    for key in tails
                ))
            for result in results:
                if result["model"] == "valid":
                    self.assertTrue(result["completed"])
                    self.assertEqual(result["output_chunks"], 2)
                    self.assertIsNone(result["output_tokens"])
                    self.assertIsNotNone(result["itl_ms_p95"])
                else:
                    self.assertFalse(result["completed"])
                    self.assertEqual(result["error"], result["model"])
                    self.assertIsNone(result["ttft_ms"])
                    self.assertIsNone(result["itl_ms_p95"])

        asyncio.run(exercise())

    def test_single_token_rate_includes_first_token_wait(self):
        import httpx

        async def exercise():
            stream = ('data: {"choices":[{"delta":{"content":"a"}}]}\n\n'
                      'data: {"usage":{"completion_tokens":1},"choices":[]}\n\n'
                      'data: [DONE]\n\n')
            transport = httpx.MockTransport(lambda req: httpx.Response(200, text=stream))
            async with httpx.AsyncClient(transport=transport) as client:
                with patch.object(bench, "time") as clock:
                    clock.perf_counter.side_effect = [1.0, 1.100, 1.101]
                    result = await bench.one(client, "https://example.invalid", {"model": "test"})
            self.assertEqual(result["ttft_ms"], 100)
            self.assertEqual(result["e2e_ms"], 101)
            self.assertEqual(result["tok_per_s_user"], 9.9)
            self.assertIsNone(result["itl_ms_p95"])

        asyncio.run(exercise())

    def test_lora_evidence_requires_two_valid_runs(self):
        import io
        import runpy

        script = str(L / "bench" / "record.py")
        common = {"scenario": "lora", "requests": 2, "ok": 2, "failed": 0,
                  "wall_s": 1, "ok_without_token_count": 0, "aggregate_tok_per_s": 3,
                  "ttft_ms_p95": 16, "ttft_ms_p95_by_adapter": {"a": 12, "b": 16}}
        valid = [dict(common, run_id="four"), dict(common, run_id="one")]

        def document(summary):
            return {"summary": dict(summary), "requests": [
                dict(model="a", completed=True, status=200, error=None, output_tokens=2, ttft_ms=12, e2e_ms=24),
                dict(model="b", completed=True, status=200, error=None, output_tokens=1, ttft_ms=16, e2e_ms=16),
            ]}

        with tempfile.TemporaryDirectory() as tmp, patch.object(evidence, "EVIDENCE_DIR", Path(tmp)):
            inputs = [Path(tmp) / name for name in ("four.json", "one.json")]
            target = Path(tmp) / "C07.1" / "lora_mix.json"
            argv = [script, "lora", "--max-loras-4", str(inputs[0]),
                    "--max-loras-1", str(inputs[1]), "--adapters", "a", "b"]

            def run(summaries):
                for path, summary in zip(inputs, summaries):
                    path.write_text(json.dumps(document(summary)))
                with patch.object(sys, "argv", argv), patch.object(sys, "stdout", io.StringIO()):
                    runpy.run_path(script, run_name="__main__")

            run(valid)
            before = target.read_bytes()
            self.assertEqual(json.loads(before)["data"], {
                "adapters": ["a", "b"], "max_loras_4": valid[0], "max_loras_1": valid[1]})
            for idx, flag in enumerate(("--max-loras-4", "--max-loras-1")):
                for field, invalid in (
                    ("aggregate_tok_per_s", [None, 0, -1, True, "42", float("nan"), float("inf"), -float("inf")]),
                    ("ok", [None, 0, -1, True, "1", 1.5]),
                ):
                    for value in [*invalid, "missing"]:
                        with self.subTest(flag=flag, field=field, value=value):
                            pair = [dict(item) for item in valid]
                            if value == "missing":
                                del pair[idx][field]
                            else:
                                pair[idx][field] = value
                            with patch.object(sys, "stderr", io.StringIO()) as err:
                                with self.assertRaises(SystemExit) as caught:
                                    run(pair)
                            self.assertEqual(caught.exception.code, 2)
                            self.assertIn(flag, err.getvalue())
                            self.assertIn(field, err.getvalue())
                            self.assertIn("No evidence recorded", err.getvalue())
                            self.assertEqual(target.read_bytes(), before)

            def rejected(expected):
                with patch.object(sys, "argv", argv), patch.object(sys, "stderr", io.StringIO()) as err:
                    with self.assertRaises(SystemExit) as caught:
                        runpy.run_path(script, run_name="__main__")
                self.assertEqual(caught.exception.code, 2)
                self.assertIn(expected, err.getvalue())
                self.assertEqual(target.read_bytes(), before)

            def write_pair(pair):
                for path, doc in zip(inputs, pair):
                    path.write_text(json.dumps(doc))

            for idx in range(2):
                for field, value in [
                    ("scenario", "shared"), ("scenario", None),
                    ("ttft_ms_p95_by_adapter", {"a": 1}),
                    ("ttft_ms_p95_by_adapter", {"a": 1, "wrong": 3}),
                    ("ttft_ms_p95_by_adapter", {"a": 1, "b": 2, "c": 3}),
                    ("requests", 1), ("requests", 10), ("failed", -1),
                    ("failed", False), ("ok_without_token_count", 1),
                    ("ok_without_token_count", None), ("run_id", ""),
                ]:
                    with self.subTest(index=idx, field=field, value=value):
                        pair = [document(item) for item in valid]
                        pair[idx]["summary"][field] = value
                        write_pair(pair)
                        rejected("No evidence recorded")

            original = [document(item) for item in valid]
            write_pair(original)
            argv[5] = argv[3]
            rejected("separate benchmark runs")
            argv[5] = str(inputs[1])
            write_pair([original[0], original[0]])
            rejected("separate benchmark runs")
            write_pair([original[0], document(dict(valid[1], run_id="four"))])
            rejected("separate benchmark runs")
            write_pair(original)
            inputs[1].unlink()
            os.link(inputs[0], inputs[1])
            rejected("separate benchmark runs")
            inputs[1].unlink()
            for idx in range(2):
                docs = [document(item) for item in valid]
                docs[idx]["requests"][0]["output_tokens"] = None
                write_pair(docs)
                rejected("output_tokens")
                docs[idx]["requests"][0].update(output_tokens=1, model="x")
                write_pair(docs)
                rejected("unexpected adapter")
                docs[idx]["requests"].pop()
                write_pair(docs)
                rejected("request records")

            for idx in range(2):
                for field, invalid in (
                    ("e2e_ms", [11.99, None, 0, -1, True, "24", float("nan"), float("inf"), -float("inf")]),
                    ("ttft_ms_p95", [900, 12, None, 0, -1, True, "16", float("nan"), float("inf")]),
                ):
                    for value in [*invalid, "missing"]:
                        with self.subTest(index=idx, field=field, value=value):
                            docs = [document(item) for item in valid]
                            obj = docs[idx]["summary"] if field == "ttft_ms_p95" else docs[idx]["requests"][0]
                            if value == "missing":
                                del obj[field]
                            else:
                                obj[field] = value
                            write_pair(docs)
                            rejected(field)

            for idx in range(2):
                for field, expected in [("requests", "request records"), ("wall_s", "wall_s"),
                                        ("ttft_ms", "ttft_ms")]:
                    with self.subTest(index=idx, missing=field):
                        docs = [document(item) for item in valid]
                        doc = docs[idx]
                        if field == "requests":
                            del doc[field]
                        elif field == "wall_s":
                            del doc["summary"][field]
                        else:
                            del doc["requests"][0][field]
                        write_pair(docs)
                        rejected(expected)
                for value in [None, -1, 0, True, "12", float("nan"), float("inf"), -float("inf")]:
                    with self.subTest(index=idx, raw_ttft=value):
                        docs = [document(item) for item in valid]
                        docs[idx]["requests"][0]["ttft_ms"] = value
                        write_pair(docs)
                        rejected("ttft_ms")
                for adapter in ("a", "b"):
                    with self.subTest(index=idx, adapter=adapter):
                        docs = [document(item) for item in valid]
                        docs[idx]["summary"]["ttft_ms_p95_by_adapter"] = dict(
                            common["ttft_ms_p95_by_adapter"], **{adapter: 900})
                        write_pair(docs)
                        rejected("P95")

    def test_lora_request_integrity(self):
        import io
        import runpy

        script = str(L / "bench" / "record.py")

        def sample(uid):
            return {
                "summary": {
                    "scenario": "lora", "run_id": uid, "requests": 3, "ok": 2,
                    "failed": 1, "ok_without_token_count": 0, "wall_s": 1.0,
                    "aggregate_tok_per_s": 20, "ttft_ms_p95": 16, "ttft_ms_p95_by_adapter": {"a": 12, "b": 16},
                },
                "requests": [
                    dict(model="a", status=200, completed=True, error=None, output_tokens=8, ttft_ms=12, e2e_ms=24),
                    dict(model="b", status=200, completed=True, error=None, output_tokens=12, ttft_ms=16, e2e_ms=16),
                    dict(model="a", status=200, completed=False, error="incomplete_stream", output_tokens=None),
                ],
            }

        argv = [script, "lora", "--max-loras-4", "four", "--max-loras-1", "one", "--adapters", "a", "b"]

        def run(pair):
            with patch.object(sys, "argv", argv), patch.object(sys, "stdout", io.StringIO()), \
                    patch.object(Path, "samefile", return_value=False), \
                    patch.object(Path, "read_text", side_effect=[json.dumps(doc) for doc in pair]):
                runpy.run_path(script, run_name="__main__")

        with patch.object(evidence, "record") as record:
            pair = [sample("four"), sample("one")]
            # 20 tokens / 1.0049 seconds rounds to 19.9 tok/s, wall_s to 1.00.
            pair[0]["summary"]["aggregate_tok_per_s"] = 19.9
            pair[1]["requests"][2].update(status=0, error="ReadTimeout")
            run(pair)
            record.assert_called_once()
            record.reset_mock()
            # Rank 19 of 20 is 19. The slowest success and failed request
            # must not inflate the adapter P95 or affect the other adapter.
            many = sample("four")
            many["requests"] = [
                dict(many["requests"][0], ttft_ms=t, e2e_ms=1000, output_tokens=1)
                for t in [1000, *range(19, 0, -1)]
            ] + many["requests"][1:]
            many["requests"][-1]["ttft_ms"] = 3000
            many["summary"].update(requests=22, ok=21, aggregate_tok_per_s=32, ttft_ms_p95=19,
                                   ttft_ms_p95_by_adapter={"a": 19, "b": 16})
            run([many, sample("one")])
            record.assert_called_once()
            record.reset_mock()
            # With 21 successes, the overall P95 is rank 20. Pool the requests,
            # not the two adapter percentiles. The failed 3000 ms sample is excluded.
            many["requests"][20].update(ttft_ms=40, e2e_ms=45)
            many["summary"]["ttft_ms_p95_by_adapter"]["b"] = 40
            many["summary"]["ttft_ms_p95"] = 40
            run([many, sample("one")])
            record.assert_called_once()
            record.reset_mock()
            for wrong in (19, 900, 1000):
                many["summary"]["ttft_ms_p95"] = wrong
                with self.subTest(overall=wrong), patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
                    run([many, sample("one")])
                record.assert_not_called()
            # Here the pooled percentile is neither adapter's P95.
            many["requests"][20].update(ttft_ms=1100, e2e_ms=1200)
            many["summary"]["ttft_ms_p95_by_adapter"]["b"] = 1100
            many["summary"]["ttft_ms_p95"] = 1000
            many["summary"].update(wall_s=2, aggregate_tok_per_s=16)
            run([many, sample("one")])
            record.assert_called_once()
            record.reset_mock()
            many["summary"]["ttft_ms_p95_by_adapter"]["a"] = 1000
            with patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
                run([many, sample("one")])
            record.assert_not_called()
            record.reset_mock()
            for idx in range(2):
                for field, values in [
                    ("aggregate_tok_per_s", [9999, 19.8, 20.2]),
                    ("wall_s", [0, -1, None, True, "1", float("inf"), float("nan")]),
                    ("latency", [None, -1, 0, False, "12", float("nan"), float("inf")]),
                    ("status", [0, 404, 500, 302, None, True, "200"]),
                    ("error", ["server_error_event", ""]),
                    ("failed_error", [None, "", False]),
                ]:
                    for value in values:
                        with self.subTest(run=idx, field=field, value=value):
                            docs = [sample("four"), sample("one")]
                            doc = docs[idx]
                            if field == "latency":
                                doc["summary"]["ttft_ms_p95_by_adapter"]["b"] = value
                            elif field == "failed_error":
                                doc["requests"][2]["error"] = value
                            elif field in ("status", "error"):
                                doc["requests"][0][field] = value
                            else:
                                doc["summary"][field] = value
                            with patch.object(sys, "stderr", io.StringIO()) as err:
                                with self.assertRaises(SystemExit) as caught:
                                    run(docs)
                            self.assertEqual(caught.exception.code, 2)
                            self.assertIn("No evidence recorded", err.getvalue())
                            record.assert_not_called()

    def test_prefix_evidence_requires_valid_p95(self):
        import io
        import runpy

        script = str(L / "bench" / "record.py")
        labels = ["shared-on", "shared-off", "unique-on", "unique-off"]
        argv = [script, "prefix", "--engine", "test"]
        for label in labels:
            argv.extend(["--" + label, label + ".json"])

        def run(values):
            summaries = [json.dumps({"summary": {"ttft_ms_p95": v}}) for v in values]
            with patch.object(sys, "argv", argv), patch.object(Path, "read_text", side_effect=summaries):
                runpy.run_path(script, run_name="__main__")

        with patch.object(evidence, "record") as record:
            for index, label in enumerate(labels):
                for bad in [None, 0, -1, float("nan"), float("inf"), True, "100"]:
                    values = [100, 200, 80, 120]
                    values[index] = bad
                    with self.subTest(label=label, value=bad), patch.object(sys, "stderr", io.StringIO()) as err:
                        with self.assertRaises(SystemExit) as caught:
                            run(values)
                        self.assertEqual(caught.exception.code, 2)
                        self.assertIn(label, err.getvalue())
                        record.assert_not_called()
            with patch.object(sys, "stdout", io.StringIO()):
                run([100, 200, 80, 120])
            record.assert_called_once()
            report = record.call_args.args[2]
            self.assertEqual(report["ttft_p95_gain_shared"], 2)
            self.assertEqual(report["ttft_p95_gain_unique"], 1.5)

    def test_percentiles(self):
        values = [3000]*5 + [50]*95
        for f in [load.nearest_rank,bench.pct,soak.pct]:
            self.assertEqual(f(values,.95),50)
            self.assertEqual(f([10,20,30],.95),30)

    def test_prediction(self):
        response = Mock(status_code=200)
        def check(target,obj):
            response.json.return_value = obj
            return load.valid_prediction(target,response)
        prediction = dict(intent="card_lost",confidence=.75)
        self.assertTrue(check("ray",prediction))
        self.assertFalse(check("ray",dict(prediction,confidence=2)))
        self.assertTrue(check("ref",dict(model_version="2",trace_id="abc",predictions=[prediction])))
        self.assertFalse(check("ref",dict(predictions=[prediction])))
        tensor = dict(name='logits',shape=[1,12],datatype='FP32',data=[0.1]*12)
        for t in ['triton','kserve']:
            self.assertTrue(check(t,dict(outputs=[tensor])))
            for bad in [dict(data=[float('nan')]*12),dict(shape=[12]),dict(data=[])]:
                self.assertFalse(check(t,dict(outputs=[dict(tensor,**bad)])))
        for t in ['triton','kserve','ref','ray']:
            self.assertFalse(check(t,{}))

    def test_empty_http_200(self):
        c = AsyncMock()
        c.post.return_value = Mock(status_code=200)
        c.post.return_value.json.return_value = {}
        result = asyncio.run(load.fixed_rate(c,'triton','http://mock',['test'],rate=2,seconds=1))
        self.assertEqual(result['errors'],2)
        self.assertFalse(result['passed'])


if __name__ == '__main__':
    unittest.main()
