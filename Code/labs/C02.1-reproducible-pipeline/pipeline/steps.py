# Tahakom MLOps course v6.7
"""validate -> transform -> train -> evaluate, as pure functions with typed I/O.

Every step:
  * takes explicit input paths and parameters (no hidden globals, no "latest")
  * writes into a content-addressed directory: work/<step>/<cache_key>/
    where cache_key = H(step code, input digests, params)
  * returns a StepResult with output digests
so re-running with the same inputs is a cache hit, and changing anything that
matters (code, data, params) produces a new identity. Orchestrators (local,
Airflow, KFP) only call these functions; they never contain ML logic.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from mlopslab import INTENTS
from mlopslab.data import file_digest, frame_digest

REQUIRED_COLUMNS = ["message_id", "text", "intent", "lang", "channel", "event_time"]


@dataclass
class StepResult:
    step: str
    cache_key: str
    outputs: dict[str, str]           # name -> path
    digests: dict[str, str]           # name -> content digest
    metrics: dict = field(default_factory=dict)
    cached: bool = False


def _key(step_fn, inputs: dict[str, str], params: dict) -> str:
    h = hashlib.sha256()
    h.update(inspect.getsource(step_fn).encode())
    for k in sorted(inputs):
        h.update(f"{k}={inputs[k]}".encode())
    h.update(json.dumps(params, sort_keys=True).encode())
    return h.hexdigest()[:16]


def _out_dir(work: Path, step: str, key: str) -> Path:
    return work / step / key


def _done(d: Path) -> StepResult | None:
    marker = d / "_RESULT.json"
    if marker.exists():
        r = StepResult(**json.loads(marker.read_text()))
        r.cached = True
        return r
    return None


def _commit(d: Path, result: StepResult) -> StepResult:
    """Write the result marker last: a crashed step leaves no marker and is redone."""
    (d / "_RESULT.json").write_text(json.dumps(asdict(result), indent=2))
    return result


def _fault(step: str, work: Path) -> None:
    """FAIL_ONCE=<step> makes that step fail on its first attempt only (C02.1 step 3)."""
    if os.environ.get("FAIL_ONCE") == step:
        flag = work / f".failed-once-{step}"
        if not flag.exists():
            flag.parent.mkdir(parents=True, exist_ok=True)
            flag.touch()
            raise RuntimeError(f"injected transient failure in {step}")


def validate(raw_path: str, work: str) -> StepResult:
    work_p = Path(work)
    in_digest = file_digest(raw_path)
    key = _key(validate, {"raw": in_digest}, {})
    d = _out_dir(work_p, "validate", key)
    if (r := _done(d)):
        return r
    _fault("validate", work_p)
    d.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(raw_path)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"schema check failed, missing columns {missing}")
    bad_intent = ~df["intent"].isin(INTENTS)
    empty = df["text"].str.strip().str.len() == 0
    report = {"rows": len(df), "unknown_intent": int(bad_intent.sum()), "empty_text": int(empty.sum())}
    if report["unknown_intent"] or report["empty_text"]:
        raise ValueError(f"validation failed: {report}")
    out = d / "validated.parquet"
    df[REQUIRED_COLUMNS].to_parquet(out, index=False)
    return _commit(d, StepResult("validate", key, {"validated": str(out)},
                                 {"validated": frame_digest(df[REQUIRED_COLUMNS])}, report))


def transform(validated_path: str, work: str, seed: int = 0, val_fraction: float = 0.2) -> StepResult:
    work_p = Path(work)
    params = {"seed": seed, "val_fraction": val_fraction}
    key = _key(transform, {"validated": file_digest(validated_path)}, params)
    d = _out_dir(work_p, "transform", key)
    if (r := _done(d)):
        return r
    _fault("transform", work_p)
    d.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(validated_path)
    df["label"] = df["intent"].map({k: i for i, k in enumerate(INTENTS)}).astype("int64")
    # Deterministic split by message_id hash: stable even if rows are re-ordered or appended.
    bucket = df["message_id"].map(lambda m: int(hashlib.sha256(f"{seed}:{m}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF)
    df["split"] = np.where(bucket < val_fraction, "val", "train")
    out = d / "features.parquet"
    df = df[["message_id", "text", "lang", "channel", "label", "split"]]
    df.to_parquet(out, index=False)
    return _commit(d, StepResult("transform", key, {"features": str(out)}, {"features": frame_digest(df)},
                                 {"train_rows": int((df.split == "train").sum()),
                                  "val_rows": int((df.split == "val").sum())}))


def _state_digest(state: dict) -> str:
    h = hashlib.sha256()
    for k in sorted(state):
        h.update(k.encode())
        h.update(state[k].detach().cpu().numpy().tobytes())
    return "sha256:" + h.hexdigest()


def train(features_path: str, work: str, epochs: int = 3, lr: float = 3e-3, seed: int = 0,
          batch_size: int = 64) -> StepResult:
    import torch

    from mlopslab.model import TinyIntentModel
    from mlopslab.text import encode_batch

    work_p = Path(work)
    params = {"epochs": epochs, "lr": lr, "seed": seed, "batch_size": batch_size}
    key = _key(train, {"features": file_digest(features_path)}, params)
    d = _out_dir(work_p, "train", key)
    if (r := _done(d)):
        return r
    _fault("train", work_p)
    d.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)               # bitwise-reproducible CPU training
    df = pd.read_parquet(features_path)
    tr = df[df.split == "train"].reset_index(drop=True)
    enc = encode_batch(tr.text.tolist())
    ids, mask = torch.from_numpy(enc["input_ids"]), torch.from_numpy(enc["attention_mask"])
    y = torch.from_numpy(tr.label.to_numpy().copy())
    model = TinyIntentModel()
    opt = torch.optim.AdamW(model.parameters(), lr=lr)
    g = torch.Generator().manual_seed(seed)
    losses = []
    for _ in range(epochs):
        perm = torch.randperm(len(y), generator=g)
        for i in range(0, len(y), batch_size):
            b = perm[i:i + batch_size]
            loss = torch.nn.functional.cross_entropy(model(ids[b], mask[b]), y[b])
            opt.zero_grad()
            loss.backward()
            opt.step()
        losses.append(round(float(loss.detach()), 5))
    out = d / "model.pt"
    torch.save(model.state_dict(), out)
    return _commit(d, StepResult("train", key, {"model": str(out)},
                                 {"model": _state_digest(model.state_dict())}, {"final_loss": losses[-1]}))


def evaluate(features_path: str, model_path: str, work: str) -> StepResult:
    import torch
    from sklearn.metrics import accuracy_score, f1_score

    from mlopslab.model import TinyIntentModel
    from mlopslab.text import encode_batch

    work_p = Path(work)
    key = _key(evaluate, {"features": file_digest(features_path), "model": file_digest(model_path)}, {})
    d = _out_dir(work_p, "evaluate", key)
    if (r := _done(d)):
        return r
    _fault("evaluate", work_p)
    d.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(features_path)
    va = df[df.split == "val"]
    model = TinyIntentModel()
    model.load_state_dict(torch.load(model_path, weights_only=True))
    model.eval()
    enc = encode_batch(va.text.tolist())
    with torch.no_grad():
        pred = model(torch.from_numpy(enc["input_ids"]), torch.from_numpy(enc["attention_mask"])).argmax(1).numpy()
    metrics = {"val_accuracy": round(float(accuracy_score(va.label, pred)), 4),
               "val_macro_f1": round(float(f1_score(va.label, pred, average="macro")), 4),
               "val_rows": int(len(va))}
    out = d / "metrics.json"
    out.write_text(json.dumps(metrics, indent=2, sort_keys=True))
    return _commit(d, StepResult("evaluate", key, {"metrics": str(out)}, {"metrics": file_digest(out)}, metrics))
