#!/usr/bin/env bash
# Tahakom MLOps course v6.4
# Course-wide local registry for the kind / CPU route (the standard kind "local registry" pattern).
#
#   platform/kind/local-registry.sh [cluster]        # default cluster: mlops
#   export REGISTRY=localhost:5001                   # what the labs read on the CPU route
#
# One container, `kind-registry`, listens on 127.0.0.1:5001 on your machine. Inside the
# cluster, containerd on every node resolves `localhost:5001/...` to that container, so
# `docker push localhost:5001/team-a/x:1` on the laptop and an image reference
# `localhost:5001/team-a/x@sha256:...` in a manifest both work. Used by C01.1, C02.1, C04.2,
# C08.2, C10.1 and X1. Idempotent. platform/kind/airgap-registry.sh builds on this script.
#
# If port 5001 is taken, free it, or run `PORT=5002 platform/kind/local-registry.sh` and
# export REGISTRY=localhost:5002 to match.
set -euo pipefail
CLUSTER=${1:-mlops}
REG=kind-registry
PORT=${PORT:-5001}

if [ "$(docker inspect -f '{{.State.Running}}' "$REG" 2>/dev/null || true)" != "true" ]; then
  docker rm -f "$REG" >/dev/null 2>&1 || true
  docker run -d --restart=always -p "127.0.0.1:${PORT}:5000" --network bridge --name "$REG" registry:2 >/dev/null
fi
docker network connect kind "$REG" 2>/dev/null || true

nodes=$(kind get nodes --name "$CLUSTER")
[ -n "$nodes" ] || { echo "no kind nodes for cluster '$CLUSTER' (kind get clusters)"; exit 1; }
for node in $nodes; do
  dir="/etc/containerd/certs.d/localhost:${PORT}"
  docker exec "$node" mkdir -p "$dir"
  printf '[host."http://%s:5000"]\n' "$REG" | docker exec -i "$node" cp /dev/stdin "$dir/hosts.toml"
done

# Advertise the registry to the cluster (KEP-1755 convention used by kind and tooling).
kubectl --context "kind-${CLUSTER}" apply -f - >/dev/null <<YAML
apiVersion: v1
kind: ConfigMap
metadata: {name: local-registry-hosting, namespace: kube-public}
data:
  localRegistryHosting.v1: |
    host: "localhost:${PORT}"
    hostFromContainerRuntime: "${REG}:5000"
YAML
echo "local registry ready: push to localhost:${PORT}, pull inside the cluster by the same name"
echo "  export REGISTRY=localhost:${PORT}"
