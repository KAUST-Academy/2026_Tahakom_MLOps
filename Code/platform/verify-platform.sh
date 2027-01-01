#!/usr/bin/env bash
# Tahakom MLOps course v6.6
# Acceptance check for a team cluster (capstone M1 "make verify-platform").
# Prints PASS/FAIL per check and exits non-zero if any required check fails.
set -uo pipefail
fail=0
check() { # name, command...
  local name="$1"; shift
  if "$@" >/dev/null 2>&1; then printf 'PASS  %s\n' "$name"; else printf 'FAIL  %s\n' "$name"; fail=1; fi
}
optional() {
  local name="$1"; shift
  if "$@" >/dev/null 2>&1; then printf 'PASS  %s\n' "$name"; else printf 'SKIP  %s (optional on this route)\n' "$name"; fi
}

check "API server reachable"            kubectl version --request-timeout=10s
check "at least one Ready node"         bash -c "kubectl get nodes --no-headers | grep -q ' Ready'"
check "a node advertises nvidia.com/gpu" bash -c "kubectl get nodes -o jsonpath='{.items[*].status.allocatable.nvidia\.com/gpu}' | grep -Eq '[1-9]'"
optional "GPU Operator validator done"  bash -c "kubectl -n gpu-operator get pods -l app=nvidia-operator-validator --no-headers | grep -q Running"
optional "DCGM exporter running"        bash -c "kubectl -n gpu-operator get pods -l app=nvidia-dcgm-exporter --no-headers | grep -q Running"
check "Prometheus running"              bash -c "kubectl -n monitoring get pods -l app.kubernetes.io/name=prometheus --no-headers | grep -q Running"
check "Kueue controller running"        kubectl -n kueue-system rollout status deploy/kueue-controller-manager --timeout=5s
check "Kyverno admission running"       bash -c "kubectl -n kyverno get pods --no-headers | grep -q Running"
check "Argo CD running"                 kubectl -n argocd rollout status deploy/argocd-server --timeout=5s
check "Argo Rollouts running"           kubectl -n argo-rollouts rollout status deploy/argo-rollouts --timeout=5s
check "KEDA running"                    kubectl -n keda rollout status deploy/keda-operator --timeout=5s
check "KServe controller running"       kubectl -n kserve rollout status deploy/kserve-controller-manager --timeout=5s
check "MLflow healthy"                  kubectl -n mlops rollout status deploy/mlflow --timeout=5s
check "PostgreSQL ready"                kubectl -n mlops rollout status statefulset/postgres --timeout=5s
optional "Strimzi operator running"     bash -c "kubectl -n kafka get pods --no-headers | grep -q strimzi-cluster-operator"
optional "External Secrets running"     kubectl -n external-secrets rollout status deploy/external-secrets --timeout=5s

exit $fail
