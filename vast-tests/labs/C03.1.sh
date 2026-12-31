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
step 1c "DistilBERT with FSDP2, bf16" 400 <<'X'
mkdir -p out; docker rm -f fsdp2-test 2> /dev/null || true
in_gpu_image timeout -k 10 300 torchrun --standalone --nproc_per_node 2 train/train.py --strategy fsdp2 --model distilbert --model-path $CODE/assets/distilbert --bf16 --epochs 2 --summary out/bert-fsdp2.json
fact "DistilBERT fsdp2: $(jq -c '{device,val_macro_f1,samples_per_s,peak_mem_mb_rank0}' out/bert-fsdp2.json)"
X
step 1d "GPU image and model volume" 2400 <<'X'
docker build -f ../../Dockerfile.gpu -t $REGISTRY/mlops-labs-gpu:dev ../.. && docker push -q $REGISTRY/mlops-labs-gpu:dev
export COURSE_GPU_IMAGE=$(docker buildx imagetools inspect $REGISTRY/mlops-labs-gpu:dev --format '{{json .Manifest}}' \
    | jq -r '"'$REGISTRY'/mlops-labs-gpu@" + .digest')
pip install -q huggingface_hub && python ../../scripts/fetch_assets.py --only distilbert
kubectl -n team-a delete job --all; kubectl -n team-a delete pod --all; kubectl -n team-a delete pvc c031-ckpt --ignore-not-found
kubectl apply -f manifests/course-assets.yaml
kubectl -n team-a wait pod/assets-loader --for=condition=Ready --timeout=120s
kubectl -n team-a cp ../../assets/distilbert assets-loader:/assets/
kubectl -n team-a exec assets-loader -- ls /assets/distilbert
kubectl -n team-a delete pod assets-loader
X
step 1e "DistilBERT in the cluster, DDP and FSDP2" 2400 needs=1d <<'X'
mkdir -p out
for S in ddp fsdp2; do
  sed -e "s#COURSE_GPU_IMAGE#$COURSE_GPU_IMAGE#" -e "s/STRATEGY/$S/g" -e "s/KILL_AT/-1/" manifests/ddp-single-node.yaml | kubectl apply -f -
  wait_job team-a c031-train-$S 1100
  kubectl -n team-a logs job/c031-train-$S | grep '^{"run_id"' > out/$S.json
  fact "cluster $S: $(jq -c '{device,val_macro_f1,samples_per_s,peak_mem_mb_rank0,last_checkpoint}' out/$S.json)"
  expect cuda out/$S.json; jq -e '.last_checkpoint != null' out/$S.json
done
MLOPS_ROUTE=gpu python train/record.py compare --runs out/ddp.json out/fsdp2.json
X
step 2 "Parallel HPO, local" 1200 <<'X'
rm -f ../../data/work/optuna-journal.log
python train/hpo.py search --study c031 --trials 6 --worker 1 & A=$!
python train/hpo.py search --study c031 --trials 6 --worker 2 & B=$!
wait $A; wait $B
python train/hpo.py confirm --study c031 --seeds 1 2 3
X
step 2b "Parallel HPO in the cluster" 1200 <<'X'
kubectl -n team-a delete secret postgres-auth --ignore-not-found
for i in 1 2; do kubectl get secret postgres-auth -n mlops -o json | jq '.metadata = {name: "postgres-auth", namespace: "team-a"}' | kubectl apply -f -; done      # twice: a student may repeat it
kubectl -n team-a delete job --all
sed "s#COURSE_IMAGE#$COURSE_IMAGE#" manifests/hpo-workers.yaml | kubectl apply -f -
wait_job team-a c031-hpo 1000; kubectl -n team-a logs -l job-name=c031-hpo --tail=3
X
step 3 "Kill a worker, resume" 600 <<'X'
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
step 3c "Kill and resume in the cluster" 1200 needs=1e <<'X'
kubectl -n team-a delete job/c031-train-ddp job/c031-train-fsdp2 pvc/c031-ckpt
S=ddp; sed -e "s#COURSE_GPU_IMAGE#$COURSE_GPU_IMAGE#" -e "s/STRATEGY/$S/g" -e "s/KILL_AT/70/" manifests/ddp-single-node.yaml | kubectl apply -f -
wait_job team-a c031-train-ddp 1100; kubectl -n team-a logs job/c031-train-ddp > k.log; grep -E 'injected failure|resumed from' k.log
expect 'resumed from' k.log
X
step 4 "Freeze candidates" 600 needs=2 <<'X'
python train/hpo.py export --study c031
ls ../../artifacts/candidates/*/; [ -f ../../artifacts/candidates/baseline/model.onnx ]
X
