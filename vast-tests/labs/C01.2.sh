#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C01.2 "GPU platform evidence" labs/C01.2-gpu-platform-evidence
require "namespaces team-a and team-b" "C01.1 step 2.1" 'kubectl -n team-a get localqueue gpu'
cleanup() { . "$TESTS/step.sh"; kubectl -n team-a delete job --all; kubectl -n team-a delete pvc bench-data; for n in $(kubectl get nodes -o name); do kubectl uncordon $n; kubectl taint $n course.mlops/gpu-unhealthy-; done; }

step 0 "Prometheus port-forward" 60 <<'X'
bg prom kubectl -n monitoring port-forward svc/kps-kube-prometheus-stack-prometheus 9090
wait_http http://localhost:9090/-/ready 30; export PROM_URL=http://localhost:9090
X
step 1 "Load Jobs, as in the README" 1500 known="util-pods.yaml overwrites the gpu-load ConfigMap with a comment, so the Jobs run an empty script" <<'X'
kubectl -n team-a delete job load-matmul load-tiny --ignore-not-found
kubectl -n team-a create configmap gpu-load --from-file=workloads/gpu_load.py --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f workloads/util-pods.yaml
wait_job team-a load-matmul 1000; kubectl -n team-a logs job/load-matmul | tee m.log; expect iterations m.log
X
step 1b "Load Jobs, ConfigMap applied last" 1800 <<'X'
kubectl -n team-a delete job load-matmul load-tiny --ignore-not-found
kubectl apply -f workloads/util-pods.yaml
kubectl -n team-a delete job load-matmul load-tiny
kubectl -n team-a create configmap gpu-load --from-file=workloads/gpu_load.py --dry-run=client -o yaml | kubectl apply -f -
yq 'select(.kind == "Job")' workloads/util-pods.yaml | kubectl apply -f -
wait_job team-a load-matmul 1200; wait_job team-a load-tiny 600
kubectl -n team-a logs job/load-matmul | tee m.log; kubectl -n team-a logs job/load-tiny | tee -a m.log; [ "$(grep -c iterations m.log)" = 2 ]
X
step 1c "Live report from DCGM" 120 needs=0,1b known="SM_ACTIVE is documented for data center GPUs only" <<'X'
for m in DCGM_FI_DEV_GPU_UTIL DCGM_FI_DEV_POWER_USAGE DCGM_FI_PROF_SM_ACTIVE; do
  fact "$m series in Prometheus: $(curl -s "$PROM_URL/api/v1/query" --data-urlencode "query=count(last_over_time($m[15m]))" | jq -r '.data.result[0].value[1] // 0')"; done
python tools/util_report.py --live --window 5m
X
step 1d "Power draw instead of SM_ACTIVE" 400 <<'X'
CUDA_VISIBLE_DEVICES=0 python tools/own_gpu_util.py
X
step 1e "Recorded trace, for the evidence check" 60 <<'X'
python tools/util_report.py --csv fixtures/recorded_dcgm.csv
X
step 2.1 "Node Problem Detector" 300 <<'X'
kubectl apply -f manifests/npd-gpu-xid.yaml
kubectl -n kube-system rollout status ds/node-problem-detector --timeout=240s
export NODE=$(kubectl get nodes -l course.mlops/pool=gpu -o jsonpath='{.items[0].metadata.name}')
sleep 15; kubectl get node $NODE -o jsonpath='{.status.conditions[?(@.type=="GPUXidError")]}'; echo
X
step 2.2 "Inject a fatal Xid" 200 needs=2.1 <<'X'
kubectl debug node/$NODE -it --profile=sysadmin --image=busybox:1.37 -- \
  sh -c 'echo "NVRM: Xid (PCI:0000:00:1e): 79, pid=4242, GPU has fallen off the bus." > /dev/kmsg'
for i in $(seq 1 12); do S=$(kubectl get node $NODE -o jsonpath='{.status.conditions[?(@.type=="GPUXidError")].status}'); [ "$S" = True ] && break; sleep 5; done
echo "GPUXidError=$S"; [ "$S" = True ]
fact "nodes with the Xid condition: $(kubectl get nodes -o json | jq '[.items[] | select(any(.status.conditions[]; .type=="GPUXidError" and .status=="True"))] | length') of 3 (kind nodes share one kernel)"
X
step 2.3 "Remediate the real condition" 500 needs=2.2 <<'X'
python tools/remediate.py --node $NODE | tee r.log; expect returned-to-service r.log
X
step 2.3b "Remediate, simulated Xid" 500 needs=2.1 <<'X'
sleep 45; kubectl -n kube-system delete pod -l app=node-problem-detector; kubectl -n kube-system rollout status ds/node-problem-detector --timeout=120s
python tools/remediate.py --node $NODE --simulate-xid | tee r.log; expect returned-to-service r.log; kubectl get nodes
X
step 3 "Storage Job, as in the README" 200 known="storage class gp3 exists only on AWS" <<'X'
sed "s#COURSE_IMAGE#$COURSE_IMAGE#" manifests/io-bench-job.yaml | kubectl apply -f -
wait_job team-a io-bench 100
X
step 3b "Storage Job on the cluster's own class" 900 <<'X'
kubectl -n team-a delete job io-bench --ignore-not-found; kubectl -n team-a delete pvc bench-data --ignore-not-found
sed -e "s#COURSE_IMAGE#$COURSE_IMAGE#" -e 's/gp3/standard/g' manifests/io-bench-job.yaml | kubectl apply -f -
wait_job team-a io-bench 700; kubectl -n team-a logs job/io-bench | tail -30
X
step 3c "Local benchmark and stall budget" 600 <<'X'
python tools/io_bench.py --dir ../../data/work/c012-bench --shards 8 --shard-mb 64 --ckpt-mb 512
python tools/stall_budget.py --params 66e6 --from-evidence --interval-min 10
python tools/stall_budget.py --params 7e9  --from-evidence --interval-min 30
X
step 4 "Showback, live" 120 needs=0 known="busy GPU hours need SM_ACTIVE" <<'X'
python tools/showback.py --range 1d | tee s.log; expect team-a s.log
X
step 4b "Showback, recorded trace" 60 <<'X'
python tools/showback.py --csv fixtures/recorded_dcgm.csv
X
