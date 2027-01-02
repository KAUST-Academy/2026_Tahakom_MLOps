#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Record the demonstration's live identifiers (trace id, versions) for the capstone evidence.

    python capstone/demo/record_demo.py --trace-id "$TRACE_ID" --model-version 3 --prompt-version assist-v2 \
        --corpus-snapshot sha256:... --deck https://.../deck.pdf
"""
import argparse

from mlopslab.evidence import record

ap = argparse.ArgumentParser()
for k in ("trace-id", "model-version", "prompt-version", "corpus-snapshot", "deck"):
    ap.add_argument(f"--{k}", required=True)
a = ap.parse_args()
record("capstone", "demo", {k.replace("-", "_"): getattr(a, k.replace("-", "_"))
                            for k in ("trace-id", "model-version", "prompt-version", "corpus-snapshot", "deck")})
print("recorded")
