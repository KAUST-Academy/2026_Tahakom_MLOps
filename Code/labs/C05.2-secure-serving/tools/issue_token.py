#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Lab identity provider: create a key pair and issue short-lived tenant tokens.

    python tools/issue_token.py keys                         # keys/private.pem, keys/public.pem, keys/jwks.json
    python tools/issue_token.py token --tenant tenant-a --models icop-intent
    python tools/issue_token.py token --tenant tenant-a --models icop-intent --expired
    python tools/issue_token.py token --tenant tenant-a --models icop-intent --wrong-key

In the course cluster a real IdP (Keycloak or the cloud IdP) issues these; the
claims contract (sub, tenant, models, aud, iss, exp) is what matters.
"""
import argparse
import json
import os
import time
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

ISS, AUD = "https://idp.course.local", "icop-inference"
# next to the lab, whatever the cwd is (override with KEYS_DIR)
KEYS = Path(os.environ.get("KEYS_DIR") or Path(__file__).resolve().parents[1] / "keys")


def make_keys(d: Path) -> rsa.RSAPrivateKey:
    d.mkdir(parents=True, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    (d / "private.pem").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                      serialization.NoEncryption()))
    (d / "public.pem").write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,
                                                                 serialization.PublicFormat.SubjectPublicKeyInfo))
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    (d / "jwks.json").write_text(json.dumps({"keys": [{**jwk, "kid": "course-1", "use": "sig", "alg": "RS256"}]}))
    return key


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keys")
    t = sub.add_parser("token")
    t.add_argument("--tenant", required=True)
    t.add_argument("--models", nargs="+", default=[])
    t.add_argument("--sub", default="svc-agent-assist")
    t.add_argument("--ttl", type=int, default=900)
    t.add_argument("--expired", action="store_true")
    t.add_argument("--wrong-key", action="store_true")
    a = ap.parse_args()
    if a.cmd == "keys":
        make_keys(KEYS)
        print(f"wrote {KEYS}/private.pem {KEYS}/public.pem {KEYS}/jwks.json")
        return
    if a.wrong_key:
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    else:
        key = serialization.load_pem_private_key((KEYS / "private.pem").read_bytes(), password=None)
    now = int(time.time()) - (3600 if a.expired else 0)
    claims = {"iss": ISS, "aud": AUD, "sub": a.sub, "tenant": a.tenant, "models": a.models,
              "iat": now, "exp": now + a.ttl}
    print(jwt.encode(claims, key, algorithm="RS256", headers={"kid": "course-1"}))


if __name__ == "__main__":
    main()
