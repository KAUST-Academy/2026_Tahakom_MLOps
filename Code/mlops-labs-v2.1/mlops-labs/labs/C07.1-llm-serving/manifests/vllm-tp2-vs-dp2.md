# TP2 versus DP2 on a two-GPU node (Step 3)

TP2: one replica spread over both GPUs. In `vllm-l4.yaml` set `nvidia.com/gpu: 2` and add
`--tensor-parallel-size=2`. One pod; it dies as a unit if either GPU fails.

DP2: two replicas, one GPU each, behind the same Service (the gateway alias stays
`Qwen/Qwen3-0.6B`). Set `replicas: 2`, keep `nvidia.com/gpu: 1`.

Measure both with:

    python bench/bench_llm.py --scenario shared --concurrency 1  --requests 30  --out results/tp2_c1.json
    python bench/bench_llm.py --scenario shared --concurrency 32 --requests 200 --out results/tp2_c32.json
    (repeat for dp2)

Expect TP2 to win per-user tokens/s at concurrency 1 and DP2 to win aggregate tokens/s
at concurrency 32, with twice the KV capacity. For multi-node TP or PP, a LeaderWorkerSet
(one leader, N workers, restarted together) is the Kubernetes object that matches
"dies as a unit"; see the Day 7 slides.
