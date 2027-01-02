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
| CPU | `llama-server` (llama.cpp) with a Q4 GGUF of Qwen3-0.6B: prompt caching (on by default) vs `--no-cache-prompt`, `--lora` for adapters | same; laptop numbers, not L4 numbers (on Apple Silicon add `-ngl 0` to stay on the CPU) |
| Rehearsal | `uvicorn mlopslab.mock_llm:app` (deterministic double, never a benchmark) | any name |

The benchmark client works against any OpenAI-compatible endpoint, including the Day 7 gateway.

## Day 7 quota and image setup

Run the GPU examples one at a time. In `team-a`, the instructor must reserve 4 CPUs,
one GPU and 16 GiB for Qwen3 or 24 GiB for ALLaM, in addition to any existing usage.
The Day 1 g6.xlarge has insufficient allocatable resources. Use the Day 7
g6.2xlarge single profile or g6.12xlarge multi profile in `platform/terraform/sandbox`.
Reserve one GPU node, export DAY7_NODE if several are ready, and stop competing
workloads. Use the preflight renderer with --render to pin to the selected node
in a multi-node pool. TP2 requests 4 CPUs, 16 GiB and two GPUs. DP2 needs
8 CPUs, 32 GiB and two GPUs in total, with `platform/day7-dp2-quota.yaml`.
From `Code/`, run `kubectl apply -f platform/day7-quota.yaml` only if the sandbox uses the supplied
Day 1 quota. Save any custom quota first. Release the previous model before switching
and restore the original quota at the end. The original sandbox configuration is
`labs/C01.1-gpu-container-isolation/manifests/10-quota.yaml`.

Export `VLLM_IMAGE` as the approved full repository name with `@sha256:` and its
64-digit digest for the vLLM version in `platform/versions.env`. Use an image that
runs as UID 10001 and readable assets on the course PVCs. Verify adapter access
for Qwen3. The renderer checks digest syntax. Verify provenance separately.
The staging image needs Python, tar, PyTorch, Transformers and PEFT. From `Code/`,
run `python scripts/fetch_assets.py --only qwen3-0.6b allam-7b` with approved access
or mirror the authorized models under `assets/`. Stage only the model being served.
Use the default storage class with a compatible zone and writable fsGroup 10001.
The loader reuses the 40 GiB course-assets claim and checks model file sizes.
Verify the locked revision before reusing a volume. A changed revision requires
a fresh claim or a separately reviewed migration. Never overwrite another lab's data.
For Qwen3, the CPU Job builds three rank-8 timing adapters on the 2 GiB
c071-adapters claim before rollout. Random adapters test scheduling only.
Keep the printed weight digests for the draft service. Inspect a failed Job
with `kubectl -n team-a logs job/day7-build` and remove the failed Job before retrying.
Use `kubectl describe node` access for preflight and check Pod events after applying.

## Step 1 - Layout from arithmetic (25 min, no hardware)

```bash
cd labs/C07.1-llm-serving
python plan/placement.py                          # Qwen3-32B, Llama-3.1-70B, DeepSeek-V3 x 4xH100, 8xA100-40, 2x8xH200
python plan/placement.py --models qwen3-0.6b allam-7b --hardware l4x1 l4x4 --max-model-len 4096
python plan/placement.py --record                 # records the DEFAULT model set (the first line), not the --models line above
```

`--record` writes only the first command's plan (Qwen3-32B, Llama-3.1-70B,
DeepSeek-V3); that is the `placement_plan` evidence. Run the second line to
learn, not to record. To record it instead, add `--record` to that line.

For each recommendation, say why: weights per GPU, KV per token, the smallest
TP that leaves room for at least 8 full-length sequences, and what DP buys.
Read the A100 line: no FP8 math, so W8A8 INT8. Read the DeepSeek line: MLA makes
KV tiny, so data-parallel attention plus expert parallelism, never TP across
nodes. Read ALLaM-7B (Arabic): no grouped-query attention, so its KV per token
is 4.5x Qwen3-0.6B's, so one L4 cannot hold 8 full-length sequences (the tool
prints `1x L4 24GB -> does not fit` for it at 4096 tokens). Which Kubernetes
object do you need when a layout dies as a unit if one node fails? (A
LeaderWorkerSet, not a Deployment.)

For slide 536, run `python plan/placement.py --models allam-7b --hardware l4x1 l4x4 --max-model-len 4096 --min-seqs 1`.
Repeat with `--hardware l4x1 --kv-cache-dtype fp8`, then `--hardware l4x4 --tp 2 --kv-cache-dtype fp8`.
Compare the FP8 rows. FP8 KV and weight precision are independent. For W8A8 or AWQ
supply `--checkpoint` with the matching quantized model. Launch each dense replica
separately and load balance across all listed ports. Multi-node expert parallelism
requires the serving runtime's distributed launcher and rank configuration.

## Step 2 - Prefix caching on and off (35 min)

Use the dedicated team sandbox with no active port-forward. OFF explicitly uses
`--no-enable-prefix-caching`. Verify the Ready Pod and server command line
with pods/exec access before collecting each pair. Check cache hit counters
as supporting evidence. A missing flag is not an OFF setting.


```bash
set -eo pipefail
bash tools/stage.sh qwen3
U=http://localhost:8000/v1; M=http://localhost:8000/metrics
for state in on off; do
  # Release this lab's previous replica before checking remaining capacity.
  kubectl -n team-a delete deploy vllm-qwen3 --ignore-not-found --wait
  kubectl -n team-a wait --for=delete pod -l app=vllm-qwen3 --timeout=5m
  python tools/preflight.py single --cache "$state" --render | kubectl apply -f -
  kubectl -n team-a rollout status deploy/vllm-qwen3 --timeout=15m
  python tools/verify_cache.py "$state"
  kubectl -n team-a port-forward svc/vllm-qwen3 8000 &
  forward=$!
  trap 'kill "$forward" 2>/dev/null || true' EXIT
  for attempt in {1..30}; do curl -fsS http://localhost:8000/health && break; sleep 1; done
  kill -0 "$forward"
  curl -fsS http://localhost:8000/health
  for scenario in shared unique; do
    python bench/bench_llm.py --url "$U" --scenario "$scenario" --metrics-url "$M" --out "results/${scenario}_$state.json"
  done
  kill "$forward"
  wait "$forward" || true
  trap - EXIT
done
python bench/record.py prefix --shared-on results/shared_on.json --shared-off results/shared_off.json \
  --unique-on results/unique_on.json --unique-off results/unique_off.json --engine "vLLM <ver>, Qwen3-0.6B, 1x L4"
```

CPU route. You need `llama-server` and a Q4 GGUF first (neither is installed by `make venv`):

```bash
brew install llama.cpp        # macOS; Linux/Windows: a release tarball from github.com/ggml-org/llama.cpp/releases
mkdir -p models && curl -L -o models/Qwen3-0.6B-Q4_K_M.gguf \
  https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q4_K_M.gguf   # ~400 MB
# ON: prompt caching is llama.cpp's default. --metrics exposes /metrics
llama-server -m models/Qwen3-0.6B-Q4_K_M.gguf --port 8000 -c 16384 --metrics --cache-reuse 256 &
LLM_PID=$!
# ... run the two "_on" benchmarks (same commands, with U=http://localhost:8000/v1 M=http://localhost:8000/metrics)
kill $LLM_PID; sleep 2
# OFF: --cache-reuse does NOT turn caching off; --no-cache-prompt does
llama-server -m models/Qwen3-0.6B-Q4_K_M.gguf --port 8000 -c 16384 --metrics --no-cache-prompt &
LLM_PID=$!
# ... run the two "_off" benchmarks, then: kill $LLM_PID
```

Then record with an engine string that says what actually ran, for example
`--engine "llama.cpp b<build>, Qwen3-0.6B Q4_K_M, CPU"` (a `llama-server` run recorded
as "vLLM" is a false record). llama-server has 4 slots by default; at concurrency 8
queueing dominates TTFT on a laptop, so read the ratio, not the absolute ms. Its metrics are named
`llamacpp:*` (`bench_llm.py` scrapes both those and vLLM's `vllm:*`).

Expected shape: TTFT p95 several times better with caching on the shared
prompt, no gain on unique prompts. The unique run is the honesty check:
benchmark prompt design decided the result before the engine did. Why does the
OFF run's TTFT scale with the system prompt length, not the question length?

## Step 3 - TP2 versus DP2 (GPU, 20 min)

Follow `manifests/vllm-tp2-vs-dp2.md`. Record per-user tokens/s at concurrency
1 and aggregate tokens/s at concurrency 32 for both layouts.

## Step 4 - Multi-LoRA (25 min)

```bash
# Reconnect to the single replica from Step 2 with the adapters already mounted.
python bench/bench_llm.py --url $U --scenario lora --adapters tone-formal tone-arabic tone-brief \
  --mix 60 30 10 --requests 150 --concurrency 16 --out results/lora4.json
# redeploy with --max-loras=1, repeat -> results/lora1.json
python bench/record.py lora --max-loras-4 results/lora4.json --max-loras-1 results/lora1.json \
  --adapters tone-formal tone-arabic tone-brief
```

Run the benchmark separately for each server configuration. Each new LoRA run
has a unique `run_id`. The recorder rejects reused runs and checks that both
summaries report the LoRA scenario, the requested adapters, consistent request
counts and complete token counts for all successful requests. Each adapter
needs at least one successful request. If an adapter was never sampled,
rerun with more requests. For older results without IDs, use distinct files
with different results. The server setting itself must be verified at deployment.

CPU route: `llama-server --lora` loads GGUF adapters, not the PEFT safetensors that
`make_adapters.py` writes (conversion needs `convert_lora_to_gguf.py` from a llama.cpp
source checkout), and it does not select adapters by the `model` name that the
`lora` scenario sends. Treat Step 4 as a GPU-route step; on the CPU route read the
instructor's recorded `lora_mix` and say so in the evidence instead of recording a CPU run as it.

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
