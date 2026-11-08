# Lab C07.1 - Distributed LLM Serving

**Day 7 - LLM Operations - 120 min + 30 min capstone thread**

You defend a GPU layout from arithmetic before you touch a GPU, then measure
the two serving levers that matter most for the capstone's agent-assist LLM:
prefix caching (one long policy system prompt shared by every request) and
multi-LoRA (three response styles on one base model). Each lever is taken away
with one flag and the difference is measured, not assumed.

| Route | Engine | Model |
|---|---|---|
| GPU | vLLM (`vllm/vllm-openai`, pinned in `platform/versions.env`) on one L4 (`manifests/vllm-l4.yaml`); two GPUs for Step 3 | Qwen3-0.6B + three rank-8 adapters |
| CPU | `llama-server` (llama.cpp) with a Q4 GGUF of Qwen3-0.6B: `--cache-reuse 256` for prefix reuse, `--lora` for adapters | same; numbers are CPU numbers |
| Rehearsal | `uvicorn mlopslab.mock_llm:app` (deterministic double, never a benchmark) | any name |

The benchmark client works against any OpenAI-compatible endpoint, including the Day 7 gateway.

## Step 1 - Layout from arithmetic (25 min, no hardware)

```bash
cd labs/C07.1-llm-serving
python plan/placement.py                          # Qwen3-32B, Llama-3.1-70B, DeepSeek-V3 x 4xH100, 8xA100-40, 2x8xH200
python plan/placement.py --models qwen3-0.6b allam-7b --hardware l4x1 l4x4 --max-model-len 4096
python plan/placement.py --record
```

For each recommendation, say why: weights per GPU, KV per token, the smallest
TP that leaves room for at least 8 full-length sequences, and what DP buys.
Read the A100 line: no FP8 math, so W8A8 INT8. Read the DeepSeek line: MLA makes
KV tiny, so data-parallel attention plus expert parallelism, never TP across
nodes. Read ALLaM-7B (Arabic): no grouped-query attention, so its KV per token
is 4.5x Qwen3-0.6B's and one L4 holds few long sequences. Which Kubernetes
object do you need when a layout dies as a unit if one node fails? (A
LeaderWorkerSet, not a Deployment.)

## Step 2 - Prefix caching on and off (35 min)

```bash
kubectl apply -f manifests/vllm-l4.yaml && kubectl -n team-a rollout status deploy/vllm-qwen3 --timeout=15m
kubectl -n team-a port-forward svc/vllm-qwen3 8000 &
U=http://localhost:8000/v1; M=http://localhost:8000/metrics
python bench/bench_llm.py --url $U --scenario shared --metrics-url $M --out results/shared_on.json
python bench/bench_llm.py --url $U --scenario unique --metrics-url $M --out results/unique_on.json
# remove --enable-prefix-caching (vLLM: add --no-enable-prefix-caching), roll out, repeat both -> *_off.json
python bench/record.py prefix --shared-on results/shared_on.json --shared-off results/shared_off.json \
  --unique-on results/unique_on.json --unique-off results/unique_off.json --engine "vLLM <ver>, Qwen3-0.6B, 1x L4"
```

CPU route: `llama-server -m qwen3-0.6b-q4_k_m.gguf --port 8000 -c 16384 --cache-reuse 256` and
without `--cache-reuse`; same commands.

Expected shape: TTFT p95 several times better with caching on the shared
prompt, no gain on unique prompts. The unique run is the honesty check:
benchmark prompt design decided the result before the engine did. Why does the
OFF run's TTFT scale with the system prompt length, not the question length?

## Step 3 - TP2 versus DP2 (GPU, 20 min)

Follow `manifests/vllm-tp2-vs-dp2.md`. Record per-user tokens/s at concurrency
1 and aggregate tokens/s at concurrency 32 for both layouts.

## Step 4 - Multi-LoRA (25 min)

```bash
python lora/make_adapters.py --base /assets/qwen3-0.6b --out /adapters --mode random      # GPU node or a job
python bench/bench_llm.py --url $U --scenario lora --adapters tone-formal tone-arabic tone-brief \
  --mix 60 30 10 --requests 150 --concurrency 16 --out results/lora4.json
# redeploy with --max-loras=1, repeat -> results/lora1.json
python bench/record.py lora --max-loras-4 results/lora4.json --max-loras-1 results/lora1.json \
  --adapters tone-formal tone-arabic tone-brief
```

With `--max-loras 1` a batch can hold one adapter at a time: requests for the
others wait, so the 10 % adapter's TTFT p95 explodes. Which two flags together
bound the GPU memory reserved for adapters? (`--max-loras` and `--max-lora-rank`.)

## Evidence

`placement_plan`, `prefix_cache`, `lora_mix` in `evidence/C07.1/`.

```bash
make -C ../.. evidence-check LAB=C07.1
```

## Capstone thread (30 min, M4)

Your capstone LLM path is this deployment. Put the policy system prompt in the
MLflow prompt registry (C07.2 reads it from there) and record the prompt version
in every served response header.
