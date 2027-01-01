# Tahakom MLOps course v6.6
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
