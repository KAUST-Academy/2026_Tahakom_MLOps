#!/usr/bin/env bash
# Rehearse the air-gapped pull path on kind: a local registry on the kind network, and
# containerd on every node told to resolve upstream registries through it (hosts.toml).
# Images keep their upstream names and digests in the manifests; only the node config changes.
#
#   kind create cluster --name mlops-airgap --config platform/kind/cluster.yaml   (sets config_path)
#   platform/kind/airgap-registry.sh mlops-airgap
#   python platform/airgap/load.py --bundle <bundle> --registry localhost:5001 --insecure
#
# Pattern from the kind "local registry" guide; works with containerd 1.7 and 2.x.
set -euo pipefail
CLUSTER=${1:-mlops-airgap}
REG=kind-registry
PORT=5001
UPSTREAMS="docker.io registry.k8s.io ghcr.io nvcr.io quay.io"

if [ "$(docker inspect -f '{{.State.Running}}' "$REG" 2>/dev/null || true)" != "true" ]; then
  docker run -d --restart=always -p "127.0.0.1:${PORT}:5000" --network bridge --name "$REG" registry:2
fi
docker network connect kind "$REG" 2>/dev/null || true

for node in $(kind get nodes --name "$CLUSTER"); do
  for up in $UPSTREAMS; do
    dir="/etc/containerd/certs.d/${up}"
    docker exec "$node" mkdir -p "$dir"
    printf 'server = "https://%s"\n\n[host."http://%s:5000"]\n  capabilities = ["pull", "resolve"]\n' "$up" "$REG" |
      docker exec -i "$node" cp /dev/stdin "$dir/hosts.toml"
  done
done
# Advertise the registry to the cluster (KEP-1755 convention used by kind and tooling).
kubectl apply -f - <<YAML
apiVersion: v1
kind: ConfigMap
metadata: {name: local-registry-hosting, namespace: kube-public}
data:
  localRegistryHosting.v1: |
    host: "localhost:${PORT}"
    hostFromContainerRuntime: "${REG}:5000"
YAML
echo "mirror ready: upstream names resolve through ${REG}:5000 on every node"
