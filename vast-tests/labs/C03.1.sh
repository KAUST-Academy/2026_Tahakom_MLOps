#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C03.1 "Training, HPO and recovery" labs/C03.1-training-hpo-recovery
require "the Python environment" "setup.sh step 5" '[ -x .venv/bin/python ] && [ -f data/fixtures/train.parquet ]'
cleanup() { . "$TESTS/step.sh"; kubectl -n team-a delete job --all; }

step 1 "DDP and FSDP2 on both GPUs, small model" 600 <<'X'
mkdir -p out
torchrun --standalone --nproc_per_node 2 train/train.py --strategy ddp   --epochs 3 --summary out/ddp.json
torchrun --standalone --nproc_per_node 2 train/train.py --strategy fsdp2 --epochs 3 --summary out/fsdp2.json
MLOPS_ROUTE=gpu python train/record.py compare --runs out/ddp.json out/fsdp2.json
expect 'cuda' out/ddp.json
for s in ddp fsdp2; do fact "small model $s: $(jq -c '{device,val_macro_f1,samples_per_s,peak_mem_mb_rank0}' out/$s.json)"; done
X
step 1b "DistilBERT with DDP, bf16" 900 <<'X'
mkdir -p out
in_gpu_image torchrun --standalone --nproc_per_node 2 train/train.py --strategy ddp --model distilbert --model-path $CODE/assets/distilbert --bf16 --epochs 2 --summary out/bert-ddp.json
fact "DistilBERT ddp: $(jq -c '{device,val_macro_f1,samples_per_s,peak_mem_mb_rank0}' out/bert-ddp.json)"
X
step 1c "DistilBERT with FSDP2, bf16" 400 known="rank 0 evaluates a sharded model alone and waits for rank 1 forever" <<'X'
mkdir -p out; docker rm -f fsdp2-test 2> /dev/null || true
in_gpu_image timeout -k 10 300 torchrun --standalone --nproc_per_node 2 train/train.py --strategy fsdp2 --model distilbert --model-path $CODE/assets/distilbert --bf16 --epochs 2 --summary out/bert-fsdp2.json
fact "DistilBERT fsdp2: $(jq -c '{device,val_macro_f1,samples_per_s,peak_mem_mb_rank0}' out/bert-fsdp2.json)"
X
step 1d "The cluster Job, as in the README" 300 known="asks 8 CPU and 32Gi, team-a's quota is 4 CPU and 16Gi; the course-assets volume is not in the repo" <<'X'
kubectl apply -f "$TESTS/k8s/assets.yaml"
kubectl -n team-a delete job c031-train-ddp --ignore-not-found
sed -e "s#COURSE_GPU_IMAGE#$COURSE_GPU_IMAGE#" -e 's/STRATEGY/ddp/g' -e 's/"KILL_AT"/"-1"/' manifests/ddp-single-node.yaml | kubectl apply -f -
wait_job team-a c031-train-ddp 200
X
step 1e "The cluster Job inside the quota" 1200 <<'X'
kubectl apply -f "$TESTS/k8s/assets.yaml"
kubectl -n team-a delete job --all; kubectl -n team-a delete pod --all
sed -e "s#COURSE_GPU_IMAGE#$COURSE_GPU_IMAGE#" -e 's/STRATEGY/ddp/g' -e 's/"KILL_AT"/"-1"/' -e 's/cpu: "8", memory: 32Gi/cpu: "4", memory: 16Gi/' manifests/ddp-single-node.yaml | kubectl apply -f -
wait_job team-a c031-train-ddp 1000; kubectl -n team-a logs job/c031-train-ddp | tail -3
X
step 2 "Parallel HPO, local" 1200 <<'X'
rm -f ../../data/work/optuna-journal.log
python train/hpo.py search --study c031 --trials 6 --worker 1 & A=$!
python train/hpo.py search --study c031 --trials 6 --worker 2 & B=$!
wait $A; wait $B
python train/hpo.py confirm --study c031 --seeds 1 2 3
X
step 2b "Parallel HPO in the cluster" 1200 <<'X'
kubectl get secret postgres-auth -n mlops -o yaml | sed 's/namespace: mlops/namespace: team-a/' | kubectl apply -f -
kubectl -n team-a delete job --all
sed "s#COURSE_IMAGE#$COURSE_IMAGE#" manifests/hpo-workers.yaml | kubectl apply -f -
wait_job team-a c031-hpo 1000; kubectl -n team-a logs -l job-name=c031-hpo --tail=3
X
step 3 "Kill a worker, resume" 600 known="failed in a sandbox with torch 2.16: Gloo connectFullMesh failed after the restart" <<'X'
rm -rf ckpt/run1
torchrun --standalone --nproc_per_node 2 train/train.py --strategy ddp --epochs 3 --summary out/base.json
torchrun --standalone --nproc_per_node 2 --max-restarts 1 train/train.py --strategy ddp --epochs 3 \
  --ckpt-dir ckpt/run1 --ckpt-every 20 --kill-at-step 70 --summary out/recovered.json
cat ckpt/run1/latest; echo
MLOPS_ROUTE=gpu python train/record.py recovery --baseline out/base.json --recovered out/recovered.json --tolerance 0.01
X
step 3b "Kill and resume in the GPU image (torch 2.7.1)" 600 <<'X'
rm -rf ckpt/run2; mkdir -p out
in_gpu_image torchrun --standalone --nproc_per_node 2 --max-restarts 1 train/train.py --strategy ddp --epochs 3 \
  --ckpt-dir ckpt/run2 --ckpt-every 20 --kill-at-step 70 --summary out/recovered2.json
fact "recovery in the GPU image resumed from $(jq -r .resumed_from out/recovered2.json)"; [ "$(jq -r .resumed_from out/recovered2.json)" != null ]
X
step 3c "Does the cluster Job save a checkpoint?" 120 needs=1e known="92 steps in total, --ckpt-every 100: none is ever saved" <<'X'
kubectl -n team-a logs job/c031-train-ddp | grep '"last_checkpoint"' | grep -v '"last_checkpoint": null'
X
step 4 "Freeze candidates" 600 needs=2 <<'X'
python train/hpo.py export --study c031
ls ../../artifacts/candidates/*/; [ -f ../../artifacts/candidates/baseline/model.onnx ]
X
