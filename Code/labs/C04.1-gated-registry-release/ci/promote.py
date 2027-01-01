#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Promote @challenger to @champion (keeping @previous for rollback). Run only
from the approved release workflow (C10.1), never from training code.

    python ci/promote.py --approved-by "$APPROVER"
    python ci/promote.py --rollback            # @previous -> @champion
"""
import argparse
import os

from mlopslab.tracking import setup_mlflow

MODEL_NAME = os.environ.get("REGISTERED_MODEL", "icop-intent")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--approved-by", default=os.environ.get("GITHUB_ACTOR", "local-reviewer"))
    ap.add_argument("--rollback", action="store_true")
    a = ap.parse_args()
    client = setup_mlflow("c04-ci").MlflowClient()
    get = lambda alias: client.get_model_version_by_alias(MODEL_NAME, alias)  # noqa: E731
    if a.rollback:
        prev, cur = get("previous"), get("champion")
        client.set_registered_model_alias(MODEL_NAME, "champion", prev.version)
        client.set_registered_model_alias(MODEL_NAME, "previous", cur.version)
        print(f"rollback: champion v{cur.version} -> v{prev.version}")
        return
    chal = get("challenger")
    try:
        cur = get("champion")
        client.set_registered_model_alias(MODEL_NAME, "previous", cur.version)
    except Exception:
        cur = None
    client.set_registered_model_alias(MODEL_NAME, "champion", chal.version)
    client.set_model_version_tag(MODEL_NAME, chal.version, "promoted_by", a.approved_by)
    print(f"champion: v{cur.version if cur else '-'} -> v{chal.version}")


if __name__ == "__main__":
    main()
