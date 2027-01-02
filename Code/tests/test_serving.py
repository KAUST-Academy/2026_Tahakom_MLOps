# Tahakom MLOps course v6.7
"""Reference server, gateway and tiers, exercised in-process with TestClient."""
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from conftest import ROOT, load_module

C052 = ROOT / "labs/C05.2-secure-serving"


@pytest.fixture()
def server(onnx_model, monkeypatch):
    import mlopslab.serve as serve  # metrics register once per process: configure, do not reload

    monkeypatch.setitem(serve.cfg, "model_path", str(onnx_model))
    monkeypatch.setitem(serve.cfg, "model_version", "7")
    with TestClient(serve.app) as c:
        yield c


def test_predict_and_metrics(server):
    r = server.post("/v1/predict", json={"texts": ["I lost my card", "فقدت بطاقتي"]})
    assert r.status_code == 200 and r.json()["model_version"] == "7" and len(r.json()["predictions"]) == 2
    assert r.headers["x-model-version"] == "7"
    assert "intent_requests_total" in server.get("/metrics").text


def test_limits_and_deadlines(server):
    assert server.post("/v1/predict", json={"texts": ["x" * 600]}).status_code == 413
    assert server.post("/v1/predict", json={"texts": []}).status_code == 422
    assert server.post("/v1/predict", json={"texts": ["hi there"]},
                       headers={"x-request-deadline-ms": "0.001"}).status_code == 504


def test_batcher_survives_an_expired_request(server):
    """Regression: a request that times out must not kill the batching loop for everyone after it."""
    server.post("/v1/predict", json={"texts": ["hi there"]}, headers={"x-request-deadline-ms": "0.001"})
    for _ in range(3):
        assert server.post("/v1/predict", json={"texts": ["my bill is wrong"]}).status_code == 200


@pytest.fixture()
def gateway(tmp_path, monkeypatch, server):
    keys = tmp_path / "keys"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KEYS_DIR", str(keys))
    subprocess.check_call([sys.executable, str(C052 / "tools/issue_token.py"), "keys"])
    monkeypatch.setenv("GATEWAY_PUBLIC_KEY", str(keys / "public.pem"))
    monkeypatch.setenv("GATEWAY_POLICY", str(C052 / "gateway/policy.yaml"))
    gw = load_module(C052 / "gateway/app.py", "gateway_app")

    class _Upstream:          # route the gateway's upstream call into the in-process model server
        async def post(self, url, content=None, headers=None):
            import httpx

            r = server.post("/v1/predict", content=content, headers=headers)
            return httpx.Response(r.status_code, content=r.content, headers=dict(r.headers))

    with TestClient(gw.app) as c:
        gw.client = _Upstream()
        yield c, lambda *a: subprocess.check_output([sys.executable, str(C052 / "tools/issue_token.py"), "token", *a],
                                                    text=True).strip()


def test_gateway_security_matrix(gateway):
    c, tok = gateway
    a = tok("--tenant", "tenant-a", "--models", "icop-intent")
    url = "/v1/models/{}/predict"
    assert c.post(url.format("icop-intent"), json={"texts": ["I lost my card"]},
                  headers={"Authorization": f"Bearer {a}"}).status_code == 200
    assert c.post(url.format("icop-intent"), json={"texts": ["x y"]}).status_code == 401
    expired = tok("--tenant", "tenant-a", "--models", "icop-intent", "--expired")
    assert c.post(url.format("icop-intent"), json={"texts": ["x y"]},
                  headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    r = c.post(url.format("icop-intent-canary"), json={"texts": ["x y"]},
               headers={"Authorization": f"Bearer {a}", "x-tenant-id": "tenant-b"})
    assert r.status_code == 403 and "predictions" not in r.text
    assert c.post(url.format("icop-intent"), json={"texts": ["a b"] * 100},
                  headers={"Authorization": f"Bearer {a}"}).status_code == 413


def test_cache_key_changes_with_version_and_ignores_case():
    sys.path.insert(0, str(ROOT / "labs/C08.1-tiers-and-caching"))
    from tiers.cache import MemoryCache, cache_key

    assert cache_key("m", "1", "Hi, I LOST my card") == cache_key("m", "1", "hi, i lost my card")
    assert cache_key("m", "1", "x y") != cache_key("m", "2", "x y")
    c = MemoryCache(max_items=2)
    c.set_many({"a": {"v": 1}, "b": {"v": 2}, "c": {"v": 3}})
    assert c.get_many(["a", "c"]) == [None, {"v": 3}]
