# Tahakom MLOps course v6.5
"""Tiny intent classifier used on the CPU route.

Masked mean-pooled embeddings plus a two-layer head: trains in about a minute
on CPU, exports cleanly to ONNX, quantizes, and serves on Triton with the same
input contract as DistilBERT (see ``text.py``).
"""
from __future__ import annotations

import torch
from torch import nn

from . import INTENTS, MAX_LEN, VOCAB_BUCKETS


class TinyIntentModel(nn.Module):
    def __init__(self, vocab: int = VOCAB_BUCKETS, dim: int = 96, hidden: int = 128,
                 num_labels: int = len(INTENTS), dropout: float = 0.1):
        super().__init__()
        self.embed = nn.Embedding(vocab, dim, padding_idx=0)
        self.head = nn.Sequential(
            nn.Linear(dim, hidden), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden, num_labels)
        )

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        emb = self.embed(input_ids)
        mask = attention_mask.unsqueeze(-1).to(emb.dtype)
        pooled = (emb * mask).sum(1) / mask.sum(1).clamp(min=1.0)
        return self.head(pooled)


def export_onnx(model: nn.Module, path: str, opset: int = 18) -> None:
    """Export with a dynamic batch axis; sequence length stays fixed at MAX_LEN.

    Uses the TorchScript exporter while it exists (stable node names that the C06.1
    recipes and Triton configs were written against), and falls back to the
    torch.export-based exporter on PyTorch builds that removed it. Both produce the
    same input/output contract: input_ids, attention_mask -> logits.
    """
    import warnings

    model.eval()
    ids = torch.ones(2, MAX_LEN, dtype=torch.long)
    mask = torch.ones(2, MAX_LEN, dtype=torch.long)
    names = {"input_names": ["input_ids", "attention_mask"], "output_names": ["logits"]}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            torch.onnx.export(model, (ids, mask), path, **names, opset_version=opset, dynamo=False,
                              dynamic_axes={"input_ids": {0: "batch"}, "attention_mask": {0: "batch"},
                                            "logits": {0: "batch"}})
    except Exception:  # noqa: BLE001  (TorchScript exporter removed or failing)
        batch = torch.export.Dim("batch", min=1, max=4096)
        torch.onnx.export(model, (ids, mask), path, **names, opset_version=opset, dynamo=True,
                          dynamic_shapes={"input_ids": {0: batch}, "attention_mask": {0: batch}})
