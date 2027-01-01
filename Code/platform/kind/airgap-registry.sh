#!/usr/bin/env bash
# Tahakom MLOps course v6.6
# Rehearse the air-gapped pull path on kind: the course-wide local registry (kind-registry,
# localhost:5001, see local-registry.sh) plus containerd on every node told to resolve
# upstream registries through it (hosts.toml). Images keep their upstream names and
# digests in the manifests; only the node config changes.
#
#   kind create cluster --config platform/kind/cluster.yaml     (sets config_path)
#   platform/kind/airgap-registry.sh [cluster]                  # default: mlops
#   python platform/airgap/load.py --bundle <bundle> --registry localhost:5001 --insecure
#   platform/kind/airgap-registry.sh --remove [cluster]         # undo: pulls go upstream again
#
# Pattern from the kind "local registry" guide; works with containerd 1.7 and 2.x.
# While the mirror is on, pulls from docker.io, ghcr.io, ... go to the local registry first.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REMOVE=false
if [ "${1:-}" = "--remove" ]; then REMOVE=true; shift; fi
CLUSTER=${1:-mlops}
REG=kind-registry
UPSTREAMS="docker.io registry.k8s.io ghcr.io nvcr.io quay.io"

if $REMOVE; then
  for node in $(kind get nodes --name "$CLUSTER"); do
    for up in $UPSTREAMS; do docker exec "$node" rm -rf "/etc/containerd/certs.d/${up}"; done
  done
  echo "upstream mirrors removed from cluster ${CLUSTER}; localhost:5001 stays for REGISTRY=localhost:5001"
  exit 0
fi

"$HERE/local-registry.sh" "$CLUSTER"
for node in $(kind get nodes --name "$CLUSTER"); do
  for up in $UPSTREAMS; do
    dir="/etc/containerd/certs.d/${up}"
    docker exec "$node" mkdir -p "$dir"
    printf 'server = "https://%s"\n\n[host."http://%s:5000"]\n  capabilities = ["pull", "resolve"]\n' "$up" "$REG" |
      docker exec -i "$node" cp /dev/stdin "$dir/hosts.toml"
  done
done
echo "mirror ready: upstream names resolve through ${REG}:5000 on every node"
