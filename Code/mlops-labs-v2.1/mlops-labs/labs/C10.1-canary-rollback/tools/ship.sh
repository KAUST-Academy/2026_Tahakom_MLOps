#!/usr/bin/env bash
# Ship a new release by changing the Rollout's pod template (triggers the canary).
#   tools/ship.sh 2                 # clean version 2
#   tools/ship.sh 2 200 0.2         # version 2 that sleeps 200 ms on 20 % of requests
#   tools/ship.sh 2 0 0 0.3         # version 2 that is wrong on 30 % of requests
# In the capstone this is a PR to the deploy repository; here it is a direct patch.
set -euo pipefail
V=${1:?version}; LAT=${2:-0}; FRAC=${3:-0}; WRONG=${4:-0}; NS=${NS:-team-a-staging}
kubectl -n "$NS" patch rollout intent --type=json -p "[
 {\"op\":\"replace\",\"path\":\"/spec/template/spec/initContainers/0/command/6\",\"value\":\"$V\"},
 {\"op\":\"replace\",\"path\":\"/spec/template/spec/containers/0/env\",\"value\":[
   {\"name\":\"MODEL_PATH\",\"value\":\"/models/model.onnx\"},
   {\"name\":\"MODEL_VERSION\",\"value\":\"$V\"},
   {\"name\":\"INJECT_LATENCY_MS\",\"value\":\"$LAT\"},
   {\"name\":\"INJECT_LATENCY_FRACTION\",\"value\":\"$FRAC\"},
   {\"name\":\"INJECT_WRONG_RATE\",\"value\":\"$WRONG\"}]}]"
kubectl argo rollouts get rollout intent -n "$NS"
