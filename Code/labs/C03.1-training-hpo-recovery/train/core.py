# Tahakom MLOps course v6.7
"""Single-process training used by the HPO study and candidate export.

Kept separate from train.py (distributed) so a trial is cheap and deterministic.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import torch

from mlopslab import INTENTS
from mlopslab.metrics import macro_f1
from mlopslab.model import TinyIntentModel
from mlopslab.text import encode_batch

LABEL = {k: i for i, k in enumerate(INTENTS)}
DEFAULTS = {"lr": 3e-3, "dropout": 0.1, "dim": 96, "hidden": 128, "batch_size": 64, "weight_decay": 0.01}


def tensors(df: pd.DataFrame):
    enc = encode_batch(df.text.tolist())
    y = torch.tensor(df.intent.map(LABEL).to_numpy(), dtype=torch.long)
    return torch.from_numpy(enc["input_ids"]), torch.from_numpy(enc["attention_mask"]), y


@torch.no_grad()
def predict(model, ids, mask, batch: int = 1024) -> np.ndarray:
    model.eval()
    out = [model(ids[i:i + batch], mask[i:i + batch]) for i in range(0, len(ids), batch)]
    return torch.cat(out).numpy()


def train_tiny(params: dict, train_df: pd.DataFrame, val_df: pd.DataFrame, epochs: int, seed: int,
               report=None) -> tuple[TinyIntentModel, dict]:
    """report(epoch, val_f1) may raise optuna.TrialPruned."""
    p = {**DEFAULTS, **params}
    torch.manual_seed(seed)
    torch.set_num_threads(max(1, torch.get_num_threads()))
    model = TinyIntentModel(dim=p["dim"], hidden=p["hidden"], dropout=p["dropout"])
    opt = torch.optim.AdamW(model.parameters(), lr=p["lr"], weight_decay=p["weight_decay"])
    ids, mask, y = tensors(train_df)
    vids, vmask, vy = tensors(val_df)
    g = torch.Generator().manual_seed(seed)
    history = []
    t0 = time.perf_counter()
    for epoch in range(1, epochs + 1):
        model.train()
        perm = torch.randperm(len(y), generator=g)
        for i in range(0, len(y), p["batch_size"]):
            b = perm[i:i + p["batch_size"]]
            loss = torch.nn.functional.cross_entropy(model(ids[b], mask[b]), y[b])
            opt.zero_grad()
            loss.backward()
            opt.step()
        f1 = macro_f1(vy.numpy(), predict(model, vids, vmask).argmax(1))
        history.append(round(f1, 4))
        if report:
            report(epoch, f1)
    return model, {"val_macro_f1": history[-1], "history": history,
                   "train_seconds": round(time.perf_counter() - t0, 2), "params": p, "seed": seed, "epochs": epochs}
