#!/usr/bin/env bash
# Tahakom MLOps course v6.6
set -euo pipefail
exec python "$(dirname "$0")/release.py" "$@"
