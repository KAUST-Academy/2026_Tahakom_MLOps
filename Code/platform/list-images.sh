#!/usr/bin/env bash
# Tahakom MLOps course v6.6
# Print every container image the course needs, one per line, for mirroring
# into an internal registry (air-gapped or restricted-egress sites).
#
#   platform/list-images.sh                    # course manifests + versions.env
#   platform/list-images.sh --with-charts      # also images inside the Helm charts (needs helm)
#
# Course-built images (registry.example.com/...) are excluded: they are built
# inside the site from this repo's Dockerfiles.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck disable=SC1091
set -a; eval "$(grep -E '^[A-Z_]+=' "$ROOT/platform/versions.env" | sed 's/[[:space:]]*#.*$//')"; set +a

{
  # [[:space:]], not \s: BSD sed/grep on macOS do not understand \s. The class includes ':' and
  # '/' so a registry with a port (localhost:5001/x:1) is kept whole.
  grep -rhoE "^[[:space:]]*image:[[:space:]]*[\"']?[a-z0-9][a-z0-9._:/-]*(@sha256:[a-f0-9]+)?" \
    "$ROOT/labs" "$ROOT/capstone" "$ROOT/platform" | sed -E "s/^[[:space:]]*image:[[:space:]]*[\"']?//"
  grep -rhoE "^FROM[[:space:]]+[^ ]+" "$ROOT" --include='Dockerfile*' | awk '{print $2}' | grep -v '^\$'
  echo "nvcr.io/nvidia/tritonserver:${TRITON}-py3"
  echo "vllm/vllm-openai:${VLLM}"
  echo "nvcr.io/nvidia/deepstream:${DEEPSTREAM}-triton-multiarch"
  echo "nvidia/cuda:${CUDA}-cudnn-runtime-ubuntu24.04"
  echo "nvidia/cuda:${CUDA}-cudnn-devel-ubuntu24.04"
  echo "${POSTGRES_IMAGE}"
  echo "${PYTORCH_IMAGE}"
  echo "${AIRFLOW_IMAGE}"
  echo "${KIND_NODE_IMAGE}"
  if [[ "${1:-}" == "--with-charts" ]]; then
    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null
    helm repo add nvidia https://helm.ngc.nvidia.com/nvidia >/dev/null
    helm repo update >/dev/null
    helm template kps prometheus-community/kube-prometheus-stack --version "$KUBE_PROMETHEUS_STACK" | grep -oE 'image: .*' | awk '{print $2}' | tr -d '"'
    helm template gpu-operator nvidia/gpu-operator --version "$GPU_OPERATOR" | grep -oE 'image: .*' | awk '{print $2}' | tr -d '"'
  fi
} | grep -v 'registry.example.com' | grep -v 'AS ' | grep -v '${' | sort -u
