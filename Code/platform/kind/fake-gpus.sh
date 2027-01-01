#!/usr/bin/env bash
# Tahakom MLOps course v6.6
# CPU route: advertise 4 *fake* nvidia.com/gpu on the kind "gpu" worker so quota,
# Kueue admission, taints/tolerations and placement labs behave exactly as on a
# real GPU node. Pods are scheduled and counted but receive no device, so they
# must run CPU images. Re-run after the node restarts (the kubelet resets status).
set -euo pipefail
NODE=$(kubectl get nodes -l course.mlops/pool=gpu -o jsonpath='{.items[0].metadata.name}')
# Same mechanism as the Kubernetes "Advertise Extended Resources for a Node" task;
# the kubelet copies capacity into allocatable on its next status update.
kubectl patch node "$NODE" --subresource=status --type=json -p '[
  {"op":"add","path":"/status/capacity/nvidia.com~1gpu","value":"4"}]'
kubectl taint node "$NODE" nvidia.com/gpu=present:NoSchedule --overwrite
printf 'waiting for allocatable nvidia.com/gpu on %s ' "$NODE"
got=""
for _ in $(seq 1 60); do
  got=$(kubectl get node "$NODE" -o jsonpath='{.status.allocatable.nvidia\.com/gpu}' 2>/dev/null || true)
  [ "$got" = "4" ] && break
  printf '.'; sleep 2
done
echo
[ "$got" = "4" ] || { echo "allocatable still not 4 after 2 min; re-run this script"; exit 1; }
echo "$NODE now advertises 4 fake nvidia.com/gpu and carries the GPU taint"
