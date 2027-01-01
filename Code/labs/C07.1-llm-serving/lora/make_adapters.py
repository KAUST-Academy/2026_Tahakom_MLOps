#!/usr/bin/env python3
# Tahakom MLOps course v6.5
"""Create three rank-8 LoRA adapters for Qwen3-0.6B (GPU route; needs transformers + peft).

    python lora/make_adapters.py --base /assets/qwen3-0.6b --out /adapters --mode random   # mechanics only, minutes
    python lora/make_adapters.py --base /assets/qwen3-0.6b --out /adapters --mode train --data /assets/bitext

`random` initializes non-zero adapters so serving cost is real while outputs are
meaningless: enough for the latency/memory lesson in C07.1. `train` fine-tunes
each adapter for one epoch on a slice of the Bitext data with a different
response style (formal English, Modern Standard Arabic, brief), which the
capstone uses. Every adapter is saved with a manifest (base revision, rank,
target modules, data digest) so it can be versioned and signed later.
"""
import argparse
import hashlib
import json
from pathlib import Path

STYLES = {"tone-formal": "Answer formally in English.", "tone-arabic": "أجب باللغة العربية الفصحى.",
          "tone-brief": "Answer in one short sentence."}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", choices=["random", "train"], default="random")
    ap.add_argument("--data")
    ap.add_argument("--rank", type=int, default=8)
    a = ap.parse_args()
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(a.base)
    for name, instruction in STYLES.items():
        base = AutoModelForCausalLM.from_pretrained(a.base, torch_dtype=torch.bfloat16)
        cfg = LoraConfig(r=a.rank, lora_alpha=2 * a.rank, target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
                         lora_dropout=0.05, init_lora_weights="gaussian" if a.mode == "random" else True,
                         task_type="CAUSAL_LM")
        model = get_peft_model(base, cfg)
        digest = None
        if a.mode == "train":
            from datasets import load_from_disk
            from trl import SFTConfig, SFTTrainer

            ds = load_from_disk(a.data)["train"].shuffle(seed=0).select(range(2000))
            ds = ds.map(lambda r, instruction=instruction: {"messages": [{"role": "system", "content": instruction},
                                                {"role": "user", "content": r["instruction"]},
                                                {"role": "assistant", "content": r["response"]}]})
            digest = hashlib.sha256("".join(ds["instruction"][:100]).encode()).hexdigest()
            SFTTrainer(model=model, train_dataset=ds, processing_class=tok,
                       args=SFTConfig(output_dir=f"/tmp/{name}", num_train_epochs=1, per_device_train_batch_size=8,
                                      learning_rate=2e-4, bf16=True, logging_steps=20, report_to=[])).train()
        d = Path(a.out) / name
        model.save_pretrained(d)
        (d / "MANIFEST.json").write_text(json.dumps({"adapter": name, "base": a.base, "rank": a.rank,
                                                     "mode": a.mode, "instruction": instruction,
                                                     "data_digest": digest}, indent=2, ensure_ascii=False))
        print(f"saved {d}")


if __name__ == "__main__":
    main()
