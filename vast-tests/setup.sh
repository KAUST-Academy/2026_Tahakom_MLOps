#!/usr/bin/env bash
# Prepare the Vast.ai VM once: tools, Python, a cluster with the two real GPUs, images, models.
#   bash setup.sh                         safe to run again; finished parts are quick
#   STEPS="6 7" bash setup.sh             only these steps
. "$(dirname "$0")/lib.sh"
lab_begin SETUP "Vast.ai VM, 2 x RTX 4090" .
sync_code

step 1 "Check the VM" 60 <<'X'
nvidia-smi
D=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1); N=$(nvidia-smi -L | wc -l)
FREE=$(df -BG --output=avail / | tail -1 | tr -dc 0-9); RAM=$(free -g | awk '/Mem/{print $2}')
{ echo "| GPUs | Driver | CPUs | RAM | Free disk | Docker | OS |"; echo "|---|---|---|---|---|---|---|"
  echo "| $(nvidia-smi --query-gpu=name --format=csv,noheader | sort | uniq -c | xargs) | $D | $(nproc) | $RAM GB | $FREE GB | $(docker --version 2> /dev/null | tr -dc '0-9.,' | cut -d, -f1) | $(. /etc/os-release; echo "$PRETTY_NAME") |"; } > "$WORK/machine.txt"
cat "$WORK/machine.txt"
[ "$N" -ge 2 ] || { echo "error: $N GPU, the labs need 2"; exit 1; }
[ "$(printf '%s\n580.65.06\n' "$D" | sort -V | head -1)" = 580.65.06 ] || { echo "error: driver $D is older than 580.65.06"; exit 1; }
[ "$FREE" -ge 250 ] || { echo "error: $FREE GB free, the images and models need about 250"; exit 1; }
sudo -n true
X

step 2 "Packages and system limits" 900 needs=1 <<'X'
export DEBIAN_FRONTEND=noninteractive
sudo dpkg --configure -a                       # after an interrupted run
sudo apt-get update -q
sudo apt-get install -yq git jq make curl unzip tar sqlite3 kafkacat gettext-base time pciutils build-essential openssl iproute2 iptables
# Many pods in kind run out of file watches with the defaults.
printf 'fs.inotify.max_user_watches=1048576\nfs.inotify.max_user_instances=8192\n' | sudo tee /etc/sysctl.d/99-kind.conf > /dev/null
sudo sysctl -q --system
command -v docker > /dev/null || curl -fsSL https://get.docker.com | sudo sh
docker compose version || sudo apt-get install -yq docker-compose-plugin
docker info > /dev/null 2>&1 || { sudo usermod -aG docker "$USER"; echo "error: log out, log in again and rerun setup.sh (docker group)"; exit 1; }
docker --version
X

step 3 "Command-line tools" 1800 needs=2 <<'X'
B=$WORK/bin; cd "$(mktemp -d)"; G=https://github.com
# All downloads at once. One that stalls for 30 s is started again; one that keeps failing is named.
dl() { curl -fsSL --connect-timeout 20 --speed-limit 20000 --speed-time 30 --retry 4 --retry-delay 3 --retry-all-errors -o "$1" "$2"; }
fetch() {                                      # fetch NAME URL [path inside the archive]
  local n=$1 u=$2 f=$1.d/file; mkdir -p "$n.d"
  dl "$f" "$u" || { echo "error: $n: cannot download $u"; return 1; }
  case $u in *.tar.gz) tar xzf "$f" -C "$n.d"; f=$n.d/${3:-$n};; *.zip) unzip -oq "$f" -d "$n.d"; f=$n.d/$n;; esac
  install -m 755 "$f" "$B/$n" && echo "$n: installed"
}
get() { [ -x "$B/$1" ] && return 0; touch "$1.run"; { fetch "$@" || true; rm -f "$1.run"; } & }
build_nvkind() {                               # compiled here; a stalled module download is tried again
  dl go.tgz https://go.dev/dl/go1.26.12.linux-amd64.tar.gz && echo "625e6b3f7170876645a980a9c5813c1bba8b3182ba2d06f002b8dcbb599b9f1f  go.tgz" | sha256sum -c && mkdir go.d && tar xzf go.tgz -C go.d || { echo "error: nvkind: no Go compiler"; return 0; }
  local i; for i in 1 2 3 4; do
    echo "nvkind: compiling (try $i)"
    GOTOOLCHAIN=local GOBIN=$B timeout 240 go.d/go/bin/go install github.com/NVIDIA/nvkind/cmd/nvkind@b2a7778f014079daefdd81c13257540cf399fe45 && { echo "nvkind: installed"; return 0; }
  done; echo "error: nvkind: build failed"
}
[ -d ~/.ct ] || rm -f "$B/ct"
get kind $G/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-amd64
get kubectl https://dl.k8s.io/release/v1.34.0/bin/linux/amd64/kubectl
get yq $G/mikefarah/yq/releases/download/v4.47.1/yq_linux_amd64
get helm https://get.helm.sh/helm-v3.19.0-linux-amd64.tar.gz linux-amd64/helm
get k6 $G/grafana/k6/releases/download/v1.3.0/k6-v1.3.0-linux-amd64.tar.gz k6-v1.3.0-linux-amd64/k6
get argocd $G/argoproj/argo-cd/releases/download/v3.5.0/argocd-linux-amd64
get kyverno $G/kyverno/kyverno/releases/download/v1.18.0/kyverno-cli_v1.18.0_linux_x86_64.tar.gz
get kubectl-argo-rollouts $G/argoproj/argo-rollouts/releases/download/v1.9.0/kubectl-argo-rollouts-linux-amd64
get crane $G/google/go-containerregistry/releases/download/v0.20.6/go-containerregistry_Linux_x86_64.tar.gz
get cosign $G/sigstore/cosign/releases/download/v3.1.1/cosign-linux-amd64
get trivy $G/aquasecurity/trivy/releases/download/v0.76.0/trivy_0.76.0_Linux-64bit.tar.gz
get ct $G/helm/chart-testing/releases/download/v3.15.0/chart-testing_3.15.0_linux_amd64.tar.gz
get act $G/nektos/act/releases/latest/download/act_Linux_x86_64.tar.gz
get terraform https://releases.hashicorp.com/terraform/1.13.0/terraform_1.13.0_linux_amd64.zip
get uv $G/astral-sh/uv/releases/latest/download/uv-x86_64-unknown-linux-gnu.tar.gz uv-x86_64-unknown-linux-gnu/uv
[ -x "$B/nvkind" ] || { touch nvkind.run; { build_nvkind; rm -f nvkind.run; } & }
while ls ./*.run > /dev/null 2>&1; do
  L=; for r in ./*.run; do n=$(basename "$r" .run); [ -f "$r" ] && L+=" $n($(du -sm "$n.d/file" 2> /dev/null | cut -f1 || true) MB)"; done
  echo "still running:${L//( MB)/}"; sleep 3
done
wait
[ -d ~/.ct ] || { mkdir -p ~/.ct; cp ct.d/etc/chart_schema.yaml ct.d/etc/lintconf.yaml ~/.ct/; }
mkdir -p ~/.config/act; [ -f ~/.config/act/actrc ] || echo "-P ubuntu-24.04=catthehacker/ubuntu:act-24.04" > ~/.config/act/actrc     # no first-run question
M=; for t in kind kubectl yq helm k6 argocd kyverno kubectl-argo-rollouts crane cosign trivy ct act terraform uv nvkind; do [ -x "$B/$t" ] || M+=" $t"; done
[ -z "$M" ] || { echo "error: missing:$M"; exit 1; }
kind version; helm version --short; terraform version | head -1
X

step 4 "Docker sees both GPUs" 900 needs=2 <<'X'
command -v nvidia-ctk > /dev/null || {
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --batch --yes --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
  curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list > /dev/null
  sudo apt-get update -q; sudo apt-get install -yq nvidia-container-toolkit; }
if [ ! -f "$WORK/.docker-gpu" ]; then
  sudo nvidia-ctk runtime configure --runtime=docker --set-as-default --cdi.enabled
  sudo nvidia-ctk config --set accept-nvidia-visible-devices-as-volume-mounts=true --in-place
  sudo systemctl restart docker; touch "$WORK/.docker-gpu"
fi
fact "NVIDIA Container Toolkit: $(nvidia-ctk --version | head -1)"
docker run --rm --gpus all ubuntu:24.04 nvidia-smi -L | tee gpus.txt; [ "$(grep -c '^GPU' gpus.txt)" -ge 2 ]
docker run --rm -v /dev/null:/var/run/nvidia-container-devices/all ubuntu:24.04 nvidia-smi -L        # how nvkind passes the GPUs
X

step 5 "Course code, Python environment, fixtures" 3600 needs=3 <<'X'
mkdir -p "$CODE/assets" "$CODE/adapters"
cd "$CODE"
# The labs run in this scratch copy with its own git history: C04.1 and C04.2 commit into it, never into your clone.
[ -d .git ] || { git init -q -b main; printf "%s\n" adapters/ .source-commit out/ ckpt/ mr/ "model_repository*/" "*.log" >> .git/info/exclude; git config user.email vast@course.local; git config user.name vast-test; git add -A; git commit -qm "course code"; }
uv python install 3.12
[ -x .venv/bin/python ] || make venv PY="$(uv python find 3.12)"
make fixtures
.venv/bin/python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.device_count()); assert torch.cuda.device_count() >= 2"
fact "torch in .venv: $(.venv/bin/python -c 'import torch; print(torch.__version__)')"
make check-env
X

step 6 "Cluster with the real GPUs, registry" 1200 needs=3,4,5 <<'X'
cd "$CODE"
if ! kind get clusters | has '^mlops$'; then
  sed "s#CODE_FOLDER#$CODE#" "$TESTS/k8s/cluster.yaml.tmpl" > "$WORK/cluster.yaml.tmpl"
  nvkind cluster create --name mlops --config-template "$WORK/cluster.yaml.tmpl" --retain
fi
kubectl config use-context kind-mlops
platform/kind/local-registry.sh
# kubelet downloads one image at a time by default: one slow image would block all the others.
for n in $(kind get nodes --name mlops); do
  docker exec "$n" sh -c 'grep -q "^serializeImagePulls: false" /var/lib/kubelet/config.yaml || { sed -i "/^serializeImagePulls:/d" /var/lib/kubelet/config.yaml; printf "serializeImagePulls: false\nmaxParallelImagePulls: 8\n" >> /var/lib/kubelet/config.yaml; systemctl restart kubelet; }'
done
sleep 5; kubectl wait --for=condition=Ready node --all --timeout=180s
# All kind nodes show the VM's PCI devices, so the GPU Operator takes every node for a GPU node: keep it on the real one.
kubectl label node -l 'course.mlops/pool!=gpu' nvidia.com/gpu.deploy.operands=false --overwrite
NODE=$(kubectl get nodes -l course.mlops/pool=gpu -o jsonpath='{.items[0].metadata.name}')
kubectl taint node "$NODE" nvidia.com/gpu=present:NoSchedule --overwrite
docker exec "$NODE" nvidia-smi -L
curl -sf localhost:5001/v2/
grep -qs "REGISTRY=" "$WORK/env.sh" || echo "export REGISTRY=localhost:5001" >> "$WORK/env.sh"
X

step 7 "Course image (CPU)" 3600 needs=6 <<'X'
cd "$CODE"
docker build -t $REGISTRY/mlops-labs:dev . && docker push -q $REGISTRY/mlops-labs:dev
D=$(crane digest --insecure $REGISTRY/mlops-labs:dev)
sed -i '/COURSE_IMAGE=/d' "$WORK/env.sh"; echo "export COURSE_IMAGE=$REGISTRY/mlops-labs@$D" >> "$WORK/env.sh"
fact "course image $(docker images --format '{{.Size}}' $REGISTRY/mlops-labs:dev)"
X

step 8 "Platform: bootstrap.sh (GPU route)" 7200 needs=6 <<'X'
cd "$CODE"
# The GPU Operator chart starts its pods on the tainted node only with its own tolerations; values are the repo's.
platform/bootstrap.sh || { fact "bootstrap.sh needed a second run (see the log)"; platform/bootstrap.sh; }
X

step 9 "Kubernetes sees 2 GPUs, platform check" 3000 needs=8 <<'X'
cd "$CODE"
NODE=$(kubectl get nodes -l course.mlops/pool=gpu -o jsonpath='{.items[0].metadata.name}')
for i in $(seq 1 60); do N=$(kubectl get node "$NODE" -o jsonpath='{.status.allocatable.nvidia\.com/gpu}'); [ "${N:-0}" = 2 ] && break; sleep 10; done
kubectl -n gpu-operator get pods -o wide; echo "allocatable GPUs: ${N:-0}"
for p in $(kubectl -n gpu-operator get pods --no-headers | awk '$3 !~ /^(Running|Completed)$/ {print $1}'); do
  echo "--- $p"; kubectl -n gpu-operator describe pod "$p" | tail -8
  kubectl -n gpu-operator logs "$p" --all-containers --prefix --tail=15 || true; kubectl -n gpu-operator logs "$p" --previous --tail=25 || true
done
[ "${N:-0}" = 2 ]
fact "GPU label: $(kubectl get node "$NODE" -o jsonpath='{.metadata.labels.nvidia\.com/gpu\.product}')"
for n in argocd argo-rollouts keda kserve kubeflow mlops; do kubectl -n $n wait --for=condition=Available deploy --all --timeout=600s || true; done     # still pulling images
platform/verify-platform.sh
X

step 10 "Course GPU image" 5400 needs=6 <<'X'
cd "$CODE"
pull "$(sed -n 's/^FROM //p' Dockerfile.gpu | tr -d '\r')"
docker build -f Dockerfile.gpu -t $REGISTRY/mlops-labs-gpu:dev . && docker push -q $REGISTRY/mlops-labs-gpu:dev
D=$(crane digest --insecure $REGISTRY/mlops-labs-gpu:dev)
sed -i '/COURSE_GPU_IMAGE=/d' "$WORK/env.sh"; echo "export COURSE_GPU_IMAGE=$REGISTRY/mlops-labs-gpu@$D" >> "$WORK/env.sh"
docker run --rm --gpus all $REGISTRY/mlops-labs-gpu:dev python -c "import torch, onnxruntime as o; print('torch', torch.__version__, torch.version.cuda, torch.cuda.device_count(), 'onnxruntime', o.__version__, o.get_available_providers())" | tee v.txt
fact "GPU image: $(tail -1 v.txt), $(docker images --format '{{.Size}}' $REGISTRY/mlops-labs-gpu:dev)"
X

step 11 "Large images: vLLM, Triton, DeepStream" 5400 needs=6 <<'X'
set -a; eval "$(grep -E '^[A-Z_]+=' "$CODE/platform/versions.env" | sed 's/[[:space:]]*#.*$//')"; set +a
ok=0
for i in vllm/vllm-openai:$VLLM nvcr.io/nvidia/tritonserver:$TRITON-py3 nvcr.io/nvidia/tritonserver:$TRITON-py3-sdk nvcr.io/nvidia/deepstream:$DEEPSTREAM-triton-multiarch; do
  if docker pull -q "$i"; then fact "$i: $(docker images --format '{{.Size}}' "$i")"; else echo "error: cannot pull $i"; ok=1; fi
done
sed -i '/VLLM_IMAGE=/d' "$WORK/env.sh"; echo "export VLLM_IMAGE=$(docker inspect -f '{{index .RepoDigests 0}}' vllm/vllm-openai:$VLLM)" >> "$WORK/env.sh"
exit $ok
X

step 12 "Models: DistilBERT, Qwen3-0.6B" 3600 needs=5 <<'X'
cd "$CODE"; pip install -q huggingface_hub
python scripts/fetch_assets.py --only distilbert qwen3-0.6b
chmod -R a+rX assets; du -sh assets/*
X

step 13 "Model: ALLaM-7B" 3600 needs=5 <<'X'
cd "$CODE"; pip install -q huggingface_hub
python scripts/fetch_assets.py --only allam-7b
chmod -R a+rX assets; du -sh assets/allam-7b
X
