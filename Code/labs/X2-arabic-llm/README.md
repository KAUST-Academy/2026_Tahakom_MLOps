# Lab X2 - Arabic Language Models in Production (extension, 90 min)

**Extension to Day 7 - LLM Operations.** Run it in the Day 7 or Day 8 buffer,
or as part of the capstone integration hours.

Arabic is not "English with a different alphabet" for an ML platform. The
tokenizer decides what a message costs and how much KV memory it takes, the
way customers write (diacritics, tatweel, letter variants) decides whether
retrieval and caching work, and the reply must be in the customer's language
and correct. You measure all three and leave with an Arabic quality gate.

| Route | Tokenizers | Retrieval | LLM |
|---|---|---|---|
| CPU | two small BPE tokenizers trained here (same vocabulary size, different training mix) | BM25 over the course normalizer | mock LLM (mechanics only) or `llama-server` with a Qwen3 or ALLaM GGUF |
| GPU | the real Qwen3 and ALLaM tokenizers (`scripts/fetch_assets.py --only qwen3-0.6b allam-7b`) | same, or bge-m3 dense retrieval | vLLM: Qwen3-0.6B (C07.1) and ALLaM-7B (`manifests/vllm-allam-l4.yaml`) |

Model landscape (check current model cards before a delivery): ALLaM
(SDAIA, now published by HUMAIN; ALLaM-7B-Instruct-preview, 4k context),
Jais 2 (Inception, MBZUAI, Cerebras, 70B, open weights, December 2025),
Falcon-H1 Arabic (TII, 3B, 7B, 34B, hybrid Mamba-Transformer), Fanar (QCRI).
Compare models on the Open Arabic LLM Leaderboard v2 (native Arabic
benchmarks only) and, above all, on your own evaluation set.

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

From the X2 lab folder, deploy ALLaM after the Qwen3 exercises.

```bash
bash ../C07.1-llm-serving/tools/stage.sh allam || exit 1
python ../C07.1-llm-serving/tools/preflight.py allam --render | kubectl apply -f -
kubectl -n team-a rollout status deploy/vllm-allam --timeout=15m
```

## Step 1 - Tokens per word (20 min)

```bash
cd labs/X2-arabic-llm
python fertility.py                                          # CPU route
python fertility.py --hf ../../assets/qwen3-0.6b ../../assets/allam-7b # GPU route
```

Reference result (CPU route, labelled `demonstrated`): with the same 1,200-token
vocabulary, the English-only tokenizer needs about 9.6 tokens per Arabic word
and the mixed tokenizer about 1.4. English got a little worse (1.15 to 1.43):
vocabulary is a shared budget. Translate the Arabic number into money (tokens
billed per 1,000 messages), context (messages that fit in 4k tokens) and KV
memory (tokens x 512 KiB for ALLaM-7B in bf16, from the C07.1 placement tool).

## Step 2 - How customers actually write (25 min)

```bash
python arabic_robustness.py            # with the course normalizer
python arabic_robustness.py --raw      # without it
```

Each run is stored in the evidence record under its own key (`normalized`, `raw`, and for a
non-default analyzer `normalized_plain`, ...), so run order does not change the default result.

Reference result (39 Arabic questions, BM25 with Arabic light stemming, the v2
default): hit@3 stays at 0.87 for every variant with normalization; without it,
diacritics drop to 0.18, tatweel to 0.23 and letter variants to 0.69. Each rate
prints its 95 % interval computed over the 13 policies (0.72 to 1.00 for 0.87;
0.00 to 0.41 for raw diacritics): three phrasings of one policy are not three
independent trials. The same
normalizer runs in the classifier's tokenizer and in the C08.1 cache key: one
function, used everywhere, or the three disagree.

Then measure one retrieval lever yourself, the one v2 adopted:

```bash
BM25_ANALYZER=plain python arabic_robustness.py     # v1 analyzer, no stemming: 0.74
python ../../capstone/eval/rag_eval.py --retrieval-only --out results/rag_light.json
BM25_ANALYZER=plain python ../../capstone/eval/rag_eval.py --retrieval-only --out results/rag_plain.json
```

Light stemming (one article or conjunction prefix and one suffix removed,
`mlopslab.text.light_stem`) lifts Arabic hit@3 from 0.74 to 0.87 and leaves
English at 1.00; only the light analyzer passes the capstone's Arabic gate
(0.85). Then read `uncertainty_by_policy` and `ar_misses` in both files. The 39
questions are three phrasings of 13 policies, so they fail together: the light
analyzer's five misses fall on three policies (two of them, refund time and line
closure, lose 2 of 3 phrasings), its design effect is about 1.8 and the 95 %
interval computed over policies runs from 0.72 to 1.00. Why is that interval
the honest one, and why does it make 0.87 "passes, not proven"? Which
change would you test next: dense retrieval with bge-m3, an Arabic FAQ document
per policy (English has three documents per policy, Arabic one), or dialect
handling? How would you keep the test questions out of the corpus?

## Step 3 - Is the reply Arabic and correct? (30 min)

```bash
# terminal 1: an LLM (vLLM, llama-server, or for mechanics the mock)
uvicorn mlopslab.mock_llm:app --port 8000
# terminal 2: for named adapters export ADAPTER_DIGESTS from the verified C07.1 staging output first.
cd ../.. && LLM_URL=http://localhost:8000/v1 uvicorn capstone.services.assist:app --port 8200
# terminal 3 (from the Code/ folder, where terminal 2 is)
python labs/X2-arabic-llm/arabic_llm_eval.py --adapters Qwen/Qwen3-0.6B
# For a real Qwen3 server with registered adapter weights only:
python labs/X2-arabic-llm/arabic_llm_eval.py --adapters Qwen/Qwen3-0.6B tone-arabic
```

GPU route: deploy `manifests/vllm-allam-l4.yaml` (read its header: why FP8
weights and FP8 KV on one L4?), point a second assist instance at it with
`LLM_MODEL=ALLaM-7B`, and compare. Run each model three times.

The metrics: Arabic reply rate (at least 80 % of letters Arabic), fact
correctness (the policy number, Western or Arabic-Indic digits), fallback rate
(the guardrail replaced the draft). With the mock LLM the reply rate is 1.0, the fallback rate 0 and fact
correctness about 0.74: the mock is grounded, it quotes the policy line of the
top-ranked document in the question's language, so its fact correctness is
Arabic top-1 retrieval precision (below the capstone's 0.80 Arabic gate: a
mock-route team passes that gate only as `demonstrated`). It ignores the model
name, so use only the base model for this rehearsal. The record is labelled `demonstrated`
automatically when the LLM at `LLM_URL` is the mock. To see the guardrail work,
point the assist service at a model that answers in English: the draft is
replaced by the Arabic safe template and the fallback rate rises.

Found by this evaluation: an earlier guardrail accepted any draft containing an
Arabic character, so an English reply that quoted the Arabic question passed.
The assist service now compares the share of Arabic letters.

## Step 4 - Write the gate (15 min)

Add an Arabic block to `labs/C03.2-candidate-evaluation/gate/acceptance_rule.yaml`
for the LLM path: minimum Arabic reply rate, minimum fact correctness, maximum
fallback rate, and the same thresholds on the diacritized variant. Which
threshold would block a release of a model that is better in English?

## Evidence

`fertility`, `arabic_robustness`, `arabic_llm_eval` in `evidence/X2/`.

```bash
make -C ../.. evidence-check LAB=X2
```

## Capstone thread

The capstone acceptance targets include RAG hit@3 >= 0.9 overall and an Arabic gate (hit@3 >= 0.85, fact correctness >= 0.80); the Arabic slice is
the gap. Record your Step 2 decision in `docs/decisions/` with the measurement
that supports it.
