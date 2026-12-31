#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C01.1 "GPU container isolation" labs/C01.1-gpu-container-isolation
require "the cluster" "setup.sh" 'kubectl get nodes'
cleanup() { . "$TESTS/step.sh"; kubectl -n team-a delete job --all; kubectl -n team-b delete job --all; kubectl -n team-a delete pod --all; kubectl -n team-b delete pod --all; }

step 1.1 "Build both stages" 1800 <<'X'
cd docker
docker build --target build   -t gpu-probe:build .
docker build --target runtime -t gpu-probe:runtime .
docker images | grep gpu-probe
fact "image sizes: build $(docker images --format '{{.Size}}' gpu-probe:build), runtime $(docker images --format '{{.Size}}' gpu-probe:runtime)"
X
step 1.2 "Push and pin by digest" 900 needs=1.1 <<'X'
export REG="$REGISTRY/team-a"
docker tag gpu-probe:runtime $REG/gpu-probe:c011 && docker push $REG/gpu-probe:c011
export IMG=$(docker buildx imagetools inspect $REG/gpu-probe:c011 --format '{{json .Manifest}}' | jq -r '"'$REG'/gpu-probe@" + .digest')
echo $IMG; [[ $IMG == *@sha256:* ]]
X
step 1.3 "CDI: run on GPU 0" 300 needs=1.2 <<'X'
cd docker
sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml
nvidia-ctk cdi list
docker run --rm --device nvidia.com/gpu=0 $IMG | tee probe.json
grep -E 'hostPath|containerPath' /etc/cdi/nvidia.yaml | head -20
expect '"route": "gpu"' probe.json; expect '"ok": true' probe.json
fact "GPUs seen with --device nvidia.com/gpu=0: $(tail -1 probe.json | jq '.gpus | length')"
X
step 1.4 "Driver and CUDA compatibility" 120 needs=1.2 <<'X'
cd docker
DRIVER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1)
python ../tools/cuda_compat.py --driver $DRIVER --cuda 12.8 | tee compat.json
python ../tools/cuda_compat.py --driver $DRIVER --cuda 13.0 || true
X
step 1.4b "Controlled failure, as in the README (--device)" 120 needs=1.3 known="With --device the NVIDIA_REQUIRE_CUDA check may be skipped: the README would need --gpus all" <<'X'
must_fail "unsatisfied condition" docker run --rm --device nvidia.com/gpu=0 -e NVIDIA_REQUIRE_CUDA="cuda>=99.0" $IMG
X
step 1.4c "Controlled failure with --gpus all" 120 needs=1.2 <<'X'
must_fail "unsatisfied condition" docker run --rm --gpus all -e NVIDIA_REQUIRE_CUDA="cuda>=99.0" $IMG
X
step 1.5 "Record the runtime evidence" 60 needs=1.3,1.4 <<'X'
cd docker
MLOPS_ROUTE=gpu python ../scripts/record_evidence.py runtime --probe-log probe.json --compat compat.json
X
step 2.1 "Two teams: quota, Kueue, priority, network" 120 <<'X'
kubectl apply -f manifests/00-namespaces.yaml -f manifests/10-quota.yaml \
              -f manifests/20-kueue.yaml -f manifests/30-priority.yaml -f manifests/40-networkpolicy.yaml
kubectl get clusterqueues,localqueues -A
X
step 2.2 "First admitted Job on a real GPU" 900 needs=1.2,2.1 <<'X'
kubectl -n team-a delete job gpu-probe gpu-probe-2 --ignore-not-found
scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe")' | kubectl apply -f -
until kubectl -n team-a get pod -l job-name=gpu-probe -o name | has .; do sleep 2; done
kubectl -n team-a wait --for=condition=Ready pod -l job-name=gpu-probe --timeout=800s
sleep 3; kubectl -n team-a get workloads
kubectl -n team-a logs job/gpu-probe | tail -1 > before.json; cat before.json
expect '"route": "gpu"' before.json; expect '"ok": true' before.json
python scripts/record_evidence.py placement --job gpu-probe --namespace team-a
X
step 2.3 "Borrow a GPU, then give it back" 300 needs=2.2 <<'X'
probe() { scripts/render.sh $IMG | yq "select(.metadata.name == \"gpu-probe\") | .metadata.name = \"$1\" | .metadata.namespace = \"$2\"" | kubectl apply -f -; }
kubectl -n team-a delete job gpu-probe gpu-probe-2 --ignore-not-found; kubectl -n team-b delete job gpu-probe-b --ignore-not-found
probe gpu-probe team-a; probe gpu-probe-2 team-a; sleep 20; kubectl get workloads -A
[ "$(kubectl -n team-a get workloads -o json | jq '[.items[] | select(any(.status.conditions[]?; .type=="Admitted" and .status=="True"))] | length')" = 2 ]
probe gpu-probe-b team-b; sleep 20; kubectl get workloads -A
kubectl get events -n team-a --field-selector reason=Preempted | tee ev.txt; expect reclamation ev.txt
X
step 2.4 "Refusals D1 to D5" 400 needs=2.1,1.2 <<'X'
scripts/denial_tests.sh $IMG
python scripts/record_evidence.py denials --results denials.json
X
step 3 "Restart keeps the pod and /scratch" 900 needs=2.2 <<'X'
kubectl -n team-a delete job gpu-probe gpu-probe-2 --ignore-not-found; kubectl -n team-b delete job gpu-probe-b --ignore-not-found; sleep 5
scripts/render.sh $IMG | yq 'select(.metadata.name == "gpu-probe")' | kubectl apply -f -
until kubectl -n team-a get pod -l job-name=gpu-probe -o name | has .; do sleep 2; done
kubectl -n team-a wait --for=condition=Ready pod -l job-name=gpu-probe --timeout=300s
POD=$(kubectl -n team-a get pod -l job-name=gpu-probe -o name | head -1); sleep 3
kubectl -n team-a logs $POD | tail -1 > before.json
kubectl -n team-a exec $POD -- sh -c 'kill 1' || true
sleep 20; kubectl -n team-a get $POD
kubectl -n team-a logs $POD | tail -1 > after.json
expect '"restart_marker": true' after.json
python scripts/record_evidence.py restart --before before.json --after after.json
X
step 4 "Time slicing: 4 shares of each GPU" 900 needs=1.2,2.1 known="Written for one GPU: with two, allocatable goes 2 -> 8 and the pods may show two UUIDs" <<'X'
kubectl -n team-a delete job --all; kubectl -n team-b delete job --all
NODE=$(kubectl get nodes -l course.mlops/pool=gpu -o name | head -1)
alloc() { kubectl get $NODE -o jsonpath='{.status.allocatable.nvidia\.com/gpu}'; }
A=$(alloc); kubectl label $NODE nvidia.com/device-plugin.config=time-sliced-4 --overwrite
for i in $(seq 1 30); do [ "$(alloc)" != "$A" ] && [ "$(alloc)" != 0 ] && break; sleep 5; done
fact "time slicing: allocatable $A -> $(alloc)"; [ "$(alloc)" = 8 ]
scripts/render.sh $IMG | yq 'select(.metadata.name == "shared-probe")' | kubectl apply -f -
wait_job team-a shared-probe 180
kubectl -n team-a logs -l job-name=shared-probe | jq -r '.gpus[0].uuid' | sort | uniq -c | tee uuids.txt
fact "4 pods on $(wc -l < uuids.txt) physical GPU(s)"
X
step 4b "Back to exclusive GPUs" 400 <<'X'
NODE=$(kubectl get nodes -l course.mlops/pool=gpu -o name | head -1)
kubectl label $NODE nvidia.com/device-plugin.config=exclusive --overwrite
for i in $(seq 1 60); do [ "$(kubectl get $NODE -o jsonpath='{.status.allocatable.nvidia\.com/gpu}')" = 2 ] && exit 0; sleep 5; done; exit 1
X
step 5 "Record the manifests" 60 <<'X'
python scripts/record_evidence.py manifests --dir manifests
X
