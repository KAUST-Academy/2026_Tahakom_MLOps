#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Distributed training with DDP or FSDP2, async DCP checkpoints, resume and MLflow lineage.

CPU route (gloo, 2 processes):
    torchrun --standalone --nproc_per_node 2 train/train.py --strategy ddp   --epochs 3
    torchrun --standalone --nproc_per_node 2 train/train.py --strategy fsdp2 --epochs 3
GPU route (nccl, 2 GPUs, DistilBERT):
    torchrun --standalone --nproc_per_node 2 train/train.py --strategy fsdp2 --model distilbert \
        --model-path /assets/distilbert --bf16 --epochs 2
Failure and recovery:
    torchrun --standalone --nproc_per_node 2 --max-restarts 1 train/train.py --strategy ddp --epochs 3 \
        --ckpt-dir ckpt/run1 --ckpt-every 50 --kill-at-step 120

Rank 1 dies at --kill-at-step (after the pending async save completes); torchrun
restarts the group; the job resumes from the latest complete checkpoint.
"""
from __future__ import annotations

import argparse
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import torch
import torch.distributed as dist
import torch.distributed.checkpoint as dcp
from torch.distributed.checkpoint.state_dict import (
    StateDictOptions,
    get_model_state_dict,
    get_state_dict,
    set_state_dict,
)
from torch.utils.data import DataLoader, DistributedSampler, TensorDataset

from mlopslab import INTENTS
from mlopslab.data import frame_digest, load_split
from mlopslab.metrics import macro_f1
from mlopslab.model import TinyIntentModel, export_onnx
from mlopslab.text import encode_batch

ROOT = Path(__file__).resolve().parents[3]
LABEL = {k: i for i, k in enumerate(INTENTS)}


def git_sha() -> str:
    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                      stderr=subprocess.DEVNULL).strip()
        dirty = subprocess.call(["git", "diff", "--quiet"], cwd=ROOT, stderr=subprocess.DEVNULL) != 0
        return sha + ("-dirty" if dirty else "")
    except Exception:
        return "no-git"


def setup():
    # One GPU per local process, or the CPU: with 2 processes and 1 GPU, rank 1 would ask for a cuda:1 that does not exist.
    need = int(os.environ.get("LOCAL_WORLD_SIZE", 1))
    cuda = torch.cuda.is_available() and torch.cuda.device_count() >= need
    if torch.cuda.is_available() and not cuda and os.environ.get("RANK") == "0":
        print(f"{need} processes but {torch.cuda.device_count()} GPU(s): training on the CPU (gloo)", flush=True)
    if "RANK" in os.environ:
        backend = "nccl" if cuda else "gloo"
        store = None
        if os.environ.get("TORCHELASTIC_USE_AGENT_STORE") == "True":
            # torchrun keeps one store across restarts: without a prefix per attempt, the restarted ranks read the
            # dead attempt's addresses ("Gloo connectFullMesh failed").
            store = dist.PrefixStore(f"attempt-{os.environ.get('TORCHELASTIC_RESTART_COUNT', '0')}", dist.TCPStore(
                os.environ["MASTER_ADDR"], int(os.environ["MASTER_PORT"]), is_master=False))
        dist.init_process_group(backend, store=store, rank=int(os.environ["RANK"]), world_size=int(os.environ["WORLD_SIZE"]))
        rank, world = dist.get_rank(), dist.get_world_size()
        local = int(os.environ.get("LOCAL_RANK", 0))
    else:
        rank, world, local = 0, 1, 0
    dev = torch.device(f"cuda:{local}") if cuda else torch.device("cpu")
    if dev.type == "cuda":
        torch.cuda.set_device(dev)
    return rank, world, dev


def build_model(a, dev):
    if a.model == "tiny":
        return TinyIntentModel(dropout=a.dropout).to(dev), None
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(a.model_path)
    m = AutoModelForSequenceClassification.from_pretrained(a.model_path, num_labels=len(INTENTS))
    return m.to(dev), tok


def encode(df: pd.DataFrame, tok):
    if tok is None:
        enc = encode_batch(df.text.tolist())
        ids, mask = torch.from_numpy(enc["input_ids"]), torch.from_numpy(enc["attention_mask"])
    else:
        enc = tok(df.text.tolist(), padding="max_length", truncation=True, max_length=64, return_tensors="pt")
        ids, mask = enc["input_ids"], enc["attention_mask"]
    y = torch.tensor(df.intent.map(LABEL).to_numpy(), dtype=torch.long)
    return ids, mask, y


def forward(model, ids, mask, is_hf: bool):
    return model(input_ids=ids, attention_mask=mask).logits if is_hf else model(ids, mask)


def wrap(model, strategy: str, dev):
    if strategy == "ddp":
        from torch.nn.parallel import DistributedDataParallel as DDP

        return DDP(model, device_ids=[dev.index] if dev.type == "cuda" else None)
    if strategy == "fsdp2":
        from torch.distributed.device_mesh import init_device_mesh
        from torch.distributed.fsdp import fully_shard

        # explicit mesh: the default one probes the MPS accelerator on macOS and crashes
        mesh = init_device_mesh(dev.type, (dist.get_world_size(),))
        for mod in model.modules():   # shard leaf layers first, then the root
            if isinstance(mod, (torch.nn.Linear, torch.nn.Embedding)) and mod is not model:
                fully_shard(mod, mesh=mesh)
        fully_shard(model, mesh=mesh)
        return model
    return model


def peak_mem_mb(dev) -> float:
    if dev.type == "cuda":
        return torch.cuda.max_memory_allocated(dev) / 2**20
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss / (1024 * 1024) if sys.platform == "darwin" else rss / 1024   # bytes on macOS, KiB on Linux


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", choices=["ddp", "fsdp2", "single"], default="ddp")
    ap.add_argument("--model", choices=["tiny", "distilbert"], default="tiny")
    ap.add_argument("--model-path", default=str(ROOT / "assets/distilbert"))
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--dropout", type=float, default=0.1)
    ap.add_argument("--batch-size", type=int, default=64, help="per rank")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--bf16", action="store_true")
    ap.add_argument("--ckpt-dir", default="")
    ap.add_argument("--ckpt-every", type=int, default=100)
    ap.add_argument("--kill-at-step", type=int, default=-1)
    ap.add_argument("--experiment", default="c03-training")
    ap.add_argument("--run-name", default="")
    ap.add_argument("--summary", default="")
    a = ap.parse_args()

    rank, world, dev = setup()
    # Async checkpoints run collectives on a background thread: give them their own
    # gloo group so they never interleave with the training collectives (deadlock).
    ckpt_pg = dist.new_group(backend="gloo") if world > 1 else None
    torch.manual_seed(a.seed)
    model, tok = build_model(a, dev)
    is_hf = tok is not None
    if a.model == "distilbert" and a.lr == 3e-3:
        a.lr = 5e-5
    model = wrap(model, a.strategy if world > 1 else "single", dev)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01)

    train_df, val_df = load_split("train", ROOT / "data/fixtures"), load_split("val", ROOT / "data/fixtures")
    ids, mask, y = encode(train_df, tok)
    sampler = DistributedSampler(TensorDataset(ids, mask, y), num_replicas=world, rank=rank, shuffle=True,
                                 seed=a.seed) if world > 1 else None
    loader = DataLoader(TensorDataset(ids, mask, y), batch_size=a.batch_size, sampler=sampler,
                        shuffle=sampler is None, drop_last=True)
    steps_per_epoch = len(loader)

    # ---- resume -------------------------------------------------------------
    start_step, resumed_from = 0, None
    latest = Path(a.ckpt_dir) / "latest" if a.ckpt_dir else None
    if latest and latest.exists():
        ckpt_id = str(Path(a.ckpt_dir) / latest.read_text().strip())   # pointer is relative to --ckpt-dir
        msd, osd = get_state_dict(model, opt)
        state = {"model": msd, "optim": osd, "step": torch.tensor(0)}
        dcp.load(state, checkpoint_id=ckpt_id, process_group=ckpt_pg)
        set_state_dict(model, opt, model_state_dict=state["model"], optim_state_dict=state["optim"])
        start_step, resumed_from = int(state["step"]), ckpt_id
        if rank == 0:
            print(f"resumed from {ckpt_id} at step {start_step}", flush=True)

    # ---- MLflow (rank 0 only) -------------------------------------------------
    run = None
    if rank == 0:
        from mlopslab.tracking import setup_mlflow

        mlflow = setup_mlflow(a.experiment)
        run = mlflow.start_run(run_name=a.run_name or f"{a.strategy}-{a.model}-w{world}")
        mlflow.log_params({"strategy": a.strategy, "model": a.model, "epochs": a.epochs, "lr": a.lr,
                           "dropout": a.dropout, "batch_size_per_rank": a.batch_size, "world_size": world,
                           "seed": a.seed, "bf16": a.bf16, "ckpt_every": a.ckpt_every})
        mlflow.set_tags({"data.train_digest": frame_digest(train_df), "data.val_digest": frame_digest(val_df),
                         "code.git_sha": git_sha(), "runtime.torch": torch.__version__,
                         "runtime.device": str(dev), "runtime.image": os.environ.get("COURSE_IMAGE", "local"),
                         "resumed_from": resumed_from or ""})

    # ---- train ---------------------------------------------------------------
    pending, last_ckpt = None, resumed_from
    step, last_loss = 0, None
    t0, samples, tokens = time.perf_counter(), 0, 0
    for epoch in range(a.epochs):
        if sampler:
            sampler.set_epoch(epoch)
        model.train()
        for b_ids, b_mask, b_y in loader:
            step += 1
            if step <= start_step:          # fast-forward to the checkpointed position
                continue
            b_ids, b_mask, b_y = b_ids.to(dev), b_mask.to(dev), b_y.to(dev)
            with torch.autocast(device_type=dev.type, dtype=torch.bfloat16, enabled=a.bf16):
                loss = torch.nn.functional.cross_entropy(forward(model, b_ids, b_mask, is_hf), b_y)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            last_loss = float(loss.detach())
            samples += len(b_y)
            tokens += int(b_mask.sum())
            if a.ckpt_dir and step % a.ckpt_every == 0:
                if pending:
                    pending.result()          # never more than one save in flight
                last_ckpt = str(Path(a.ckpt_dir) / f"step-{step:06d}")
                msd, osd = get_state_dict(model, opt)
                pending = dcp.async_save({"model": msd, "optim": osd, "step": torch.tensor(step)},
                                         checkpoint_id=last_ckpt, process_group=ckpt_pg)
                if rank == 0:                 # publish "latest" only once the save is complete
                    pending.add_done_callback(lambda f, c=last_ckpt: f.exception() or latest.write_text(Path(c).name))
            if step == a.kill_at_step and rank == 1 and resumed_from is None:
                if pending:
                    pending.result()          # the lab rule: fault only after the save completed
                print(f"rank 1: injected failure at step {step}", flush=True)
                os._exit(1)
        if rank == 0 and run and last_loss is not None:
            mlflow.log_metric("train_loss", last_loss, step=step)

    if pending:
        pending.result()
    elapsed = time.perf_counter() - t0
    stats = torch.tensor([samples, tokens, elapsed], dtype=torch.float64, device=dev)   # NCCL reduces GPU tensors only
    if world > 1:
        dist.all_reduce(stats[:2])

    # ---- evaluate on rank 0 with a gathered full state dict -------------------
    full = get_model_state_dict(model, options=StateDictOptions(full_state_dict=True, cpu_offload=True))
    if rank == 0:
        import mlflow

        if is_hf:
            from transformers import AutoModelForSequenceClassification

            # A fresh copy, like the tiny model: an FSDP2 model evaluated on rank 0 alone waits for rank 1 forever.
            eval_model = AutoModelForSequenceClassification.from_pretrained(a.model_path, num_labels=len(INTENTS))
            eval_model.load_state_dict(full)
        else:
            eval_model = TinyIntentModel(dropout=a.dropout)
            eval_model.load_state_dict(full)
        eval_model.eval()
        vids, vmask, vy = encode(val_df, tok)
        with torch.no_grad():
            logits = torch.cat([forward(eval_model, vids[i:i + 512], vmask[i:i + 512], is_hf)
                                for i in range(0, len(vids), 512)])
        f1 = macro_f1(vy.numpy(), logits.argmax(1).numpy())
        metrics = {"val_macro_f1": round(f1, 4), "samples_per_s": round(stats[0].item() / elapsed, 1),
                   "tokens_per_s": round(stats[1].item() / elapsed, 1), "peak_mem_mb_rank0": round(peak_mem_mb(dev), 1),
                   "train_seconds": round(elapsed, 2), "steps": step, "steps_per_epoch": steps_per_epoch}
        mlflow.log_metrics(metrics)
        # 'pickle' keeps the module class import (mlopslab / transformers must be installed to load);
        # the ONNX artifact below is the framework-free form used for serving.
        info = mlflow.pytorch.log_model(eval_model, name="model", serialization_format="pickle")
        if not is_hf:
            onnx_path = Path(f"/tmp/model-{run.info.run_id}.onnx")
            export_onnx(eval_model, str(onnx_path))
            mlflow.log_artifact(str(onnx_path), artifact_path="onnx")
        summary = {"run_id": run.info.run_id, "model_id": info.model_id, "strategy": a.strategy, "world_size": world,
                   "device": str(dev), "resumed_from": resumed_from, "last_checkpoint": last_ckpt, **metrics}
        mlflow.end_run()
        print(json.dumps(summary), flush=True)
        if a.summary:
            Path(a.summary).parent.mkdir(parents=True, exist_ok=True)   # Step 3 may run without Step 1's mkdir
            Path(a.summary).write_text(json.dumps(summary, indent=2))
    if world > 1:
        dist.barrier()
        dist.destroy_process_group()


if __name__ == "__main__":
    sys.exit(main())
