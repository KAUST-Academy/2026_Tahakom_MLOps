#!/usr/bin/env bash
# Tahakom MLOps course v6.7
# Render manifests with the image digest you pushed. Refuses tags: a tag is a
# moving pointer, and the evidence must name exactly what ran.
#   scripts/render.sh registry.example.com/team-a/gpu-probe@sha256:abc...  > /tmp/c011.yaml
set -euo pipefail
IMG="${1:?usage: render.sh <image@sha256:digest>}"
[[ "$IMG" == *@sha256:* ]] || { echo "refusing '$IMG': pin by digest (repo@sha256:...)" >&2; exit 2; }
HERE="$(cd "$(dirname "$0")/.." && pwd)"
for f in "$HERE"/manifests/*.yaml; do
  echo "---"
  echo "# source: $(basename "$f")"
  sed "s#IMAGE_DIGEST#${IMG}#g" "$f"
done
