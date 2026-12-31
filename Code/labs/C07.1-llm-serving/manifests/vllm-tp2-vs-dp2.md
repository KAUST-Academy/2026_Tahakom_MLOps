# Comparing TP2 and DP2

Use one reserved g6.12xlarge. Stage Qwen3 on that node as in the lab README.
Stop the single replica first and wait for its Pod to terminate. Run the
following from the C07.1 folder, first with tp2 and then with dp2.

```bash
set -eo pipefail
mode=tp2
kubectl -n team-a delete deploy vllm-qwen3 --ignore-not-found --wait
kubectl -n team-a wait --for=delete pod -l app=vllm-qwen3 --timeout=5m
quota=day7-quota
if [ "$mode" = dp2 ]; then quota=day7-dp2-quota; fi
kubectl apply -f "../../platform/$quota.yaml"
python tools/preflight.py "$mode" --render | kubectl apply -f -
kubectl -n team-a rollout status deploy/vllm-qwen3 --timeout=15m
```

TP2 runs one four-CPU, 16 GiB Pod with two GPUs. DP2 runs two independent
four-CPU, 16 GiB Pods with one GPU each. Memory figures are requests.
Both share read-only model and adapter mounts on the same node.
Set U to the in-cluster Service URL http://vllm-qwen3.team-a.svc:8000/v1
from a permitted benchmark client or use a load-balancing gateway. A Service
port-forward selects just one Pod. Verify both DP replicas receive traffic
using per-Pod counters. Persistent connections can skew the distribution.

```bash
mkdir -p results
python bench/bench_llm.py --url "$U" --scenario shared --concurrency 1 --requests 30 --out "results/$mode-c1.json"
python bench/bench_llm.py --url "$U" --scenario shared --concurrency 32 --requests 200 --out "results/$mode-c32.json"
```

Compare per-user throughput at concurrency 1 and total throughput at 32.
Report the measurements, including communication overhead and traffic skew.
Stop DP2 and restore the single profile before Step 4.
