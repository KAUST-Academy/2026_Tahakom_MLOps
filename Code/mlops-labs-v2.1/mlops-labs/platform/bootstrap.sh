#!/usr/bin/env bash
# Install the course add-ons into the current kubectl context.
#
#   platform/bootstrap.sh                 # everything for the GPU cloud sandbox
#   platform/bootstrap.sh --cpu           # kind / CPU route (no GPU Operator)
#   platform/bootstrap.sh --only kueue,kyverno
#
# Idempotent: re-running upgrades in place. Versions come from platform/versions.env.
# Air-gapped sites: mirror the images listed by `platform/list-images.sh` and the
# charts, wheels and assets in platform/AIRGAP.md, then run this script unchanged.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
# shellcheck disable=SC1091
set -a; source <(grep -E '^[A-Z_]+=' "$HERE/versions.env" | sed 's/[[:space:]]*#.*$//'); set +a

CPU_ONLY=false
ONLY=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --cpu) CPU_ONLY=true ;;
    --only) ONLY="$2"; shift ;;
    *) echo "unknown arg $1"; exit 2 ;;
  esac
  shift
done

want() { [[ -z "$ONLY" || ",$ONLY," == *",$1,"* ]]; }
gh_release() { echo "https://github.com/$1/releases/download/$2/$3"; }
log() { printf '\n== %s\n' "$*"; }

if want cert-manager; then
  log "cert-manager $CERT_MANAGER (needed by KServe and Kueue webhooks)"
  kubectl apply -f "$(gh_release cert-manager/cert-manager "$CERT_MANAGER" cert-manager.yaml)"
  kubectl -n cert-manager rollout status deploy/cert-manager-webhook --timeout=180s
fi

if want monitoring; then
  log "kube-prometheus-stack $KUBE_PROMETHEUS_STACK"
  helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null
  helm upgrade --install kps prometheus-community/kube-prometheus-stack --version "$KUBE_PROMETHEUS_STACK" \
    -n monitoring --create-namespace -f "$HERE/helm-values/kube-prometheus-stack.yaml" --wait
fi

if ! $CPU_ONLY && want gpu-operator; then
  log "NVIDIA GPU Operator $GPU_OPERATOR"
  helm repo add nvidia https://helm.ngc.nvidia.com/nvidia >/dev/null
  helm upgrade --install gpu-operator nvidia/gpu-operator --version "$GPU_OPERATOR" \
    -n gpu-operator --create-namespace -f "$HERE/helm-values/gpu-operator.yaml" --wait --timeout 15m
fi

if want kueue; then
  log "Kueue $KUEUE"
  kubectl apply --server-side -f "$(gh_release kubernetes-sigs/kueue "$KUEUE" manifests.yaml)"
  kubectl -n kueue-system rollout status deploy/kueue-controller-manager --timeout=180s
fi

if want kyverno; then
  log "Kyverno $KYVERNO"
  kubectl create -f "$(gh_release kyverno/kyverno "$KYVERNO" install.yaml)" 2>/dev/null || \
    kubectl apply --server-side --force-conflicts -f "$(gh_release kyverno/kyverno "$KYVERNO" install.yaml)"
fi

if want argocd; then
  log "Argo CD $ARGOCD"
  kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
  kubectl apply --server-side -n argocd -f "https://raw.githubusercontent.com/argoproj/argo-cd/$ARGOCD/manifests/install.yaml"
fi

if want rollouts; then
  log "Argo Rollouts $ARGO_ROLLOUTS"
  kubectl create namespace argo-rollouts --dry-run=client -o yaml | kubectl apply -f -
  kubectl apply -n argo-rollouts -f "$(gh_release argoproj/argo-rollouts "$ARGO_ROLLOUTS" install.yaml)"
fi

if want keda; then
  log "KEDA $KEDA"
  kubectl apply --server-side -f "$(gh_release kedacore/keda "$KEDA" "keda-${KEDA#v}.yaml")"
fi

if want kserve; then
  log "KServe $KSERVE (Standard / raw deployment mode, no Knative)"
  kubectl apply --server-side -f "$(gh_release kserve/kserve "$KSERVE" kserve.yaml)"
  kubectl -n kserve rollout status deploy/kserve-controller-manager --timeout=300s
  kubectl apply --server-side -f "$(gh_release kserve/kserve "$KSERVE" kserve-cluster-resources.yaml)"
  kubectl patch configmap inferenceservice-config -n kserve --type merge \
    -p '{"data":{"deploy":"{\"defaultDeploymentMode\":\"RawDeployment\"}"}}'
fi

if want strimzi; then
  log "Strimzi $STRIMZI"
  helm upgrade --install strimzi oci://quay.io/strimzi-helm/strimzi-kafka-operator --version "$STRIMZI" \
    -n kafka --create-namespace --set watchAnyNamespace=true --wait
fi

if want eso; then
  log "External Secrets Operator $EXTERNAL_SECRETS"
  helm repo add external-secrets https://charts.external-secrets.io >/dev/null
  helm upgrade --install external-secrets external-secrets/external-secrets --version "${EXTERNAL_SECRETS#v}" \
    -n external-secrets --create-namespace --wait
fi

if want envoy-gateway; then
  log "Envoy Gateway $ENVOY_GATEWAY"
  helm upgrade --install eg oci://docker.io/envoyproxy/gateway-helm --version "$ENVOY_GATEWAY" \
    -n envoy-gateway-system --create-namespace --wait
fi

if want kfp; then
  log "Kubeflow Pipelines standalone $KFP (C02.1 KFP route)"
  kubectl apply -k "github.com/kubeflow/pipelines/manifests/kustomize/cluster-scoped-resources?ref=$KFP"
  kubectl wait --for condition=established --timeout=60s crd/applications.app.k8s.io
  kubectl apply -k "github.com/kubeflow/pipelines/manifests/kustomize/env/platform-agnostic?ref=$KFP"
fi

if want shared; then
  log "Shared course services: MLflow, PostgreSQL, MinIO-free artifact PVC"
  kubectl apply -k "$HERE/addons"
fi

log "done. Verify with: platform/verify-platform.sh"
