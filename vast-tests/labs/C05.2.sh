#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C05.2 "Secure serving" labs/C05.2-secure-serving
require "the baseline model" "C03.1 step 4" '[ -f artifacts/candidates/baseline/model.onnx ]'
cleanup() { docker rm -f triton-prio; pkill -f 'uvicorn gateway.app:app'; pkill -f 'uvicorn mlopslab.serve:app --port 8080'; }

step 1 "Batching under 50 ms p99" 600 <<'X'
python tools/batching_sweep.py --slo-ms 50 --concurrency 16 | tee s.log; fact "$(tail -1 s.log)"
X
step 1a "Triton Model Analyzer, as in the README" 900 known="the sdk image has no server, ma.yaml asks for local launch mode" <<'X'
export TRITON=$(sed -n 's/^TRITON=\([^ ]*\).*/\1/p' ../../platform/versions.env)
python ../C05.1-serving-platforms/build_repository.py --model ../../artifacts/candidates/baseline/model.onnx --device gpu --out ../C05.1-serving-platforms/model_repository_gpu
docker run --rm --gpus device=0 -v $PWD/../C05.1-serving-platforms/model_repository_gpu:/models -v $PWD:/lab -w /lab nvcr.io/nvidia/tritonserver:${TRITON}-py3-sdk \
  sh -c 'model-analyzer profile -f triton/ma.yaml && model-analyzer report -f triton/ma.yaml'
X
step 1b "Model Analyzer in docker launch mode" 3000 <<'X'
export TRITON=$(sed -n 's/^TRITON=\([^ ]*\).*/\1/p' ../../platform/versions.env); M=$(cd ../C05.1-serving-platforms && pwd)/model_repository_gpu
rm -rf "$WORK/ma"; mkdir -p "$WORK/ma/repo"
sed -e "s#^model_repository:.*#model_repository: $M#" -e "s#/tmp/ma-output#$WORK/ma/repo#" -e "s#/tmp/ma-results#$WORK/ma#" -e 's/triton_launch_mode: local/triton_launch_mode: docker/' triton/ma.yaml > "$WORK/ma/ma.yaml"
echo "triton_docker_image: nvcr.io/nvidia/tritonserver:${TRITON}-py3" >> "$WORK/ma/ma.yaml"
docker run --rm --gpus device=0 --network host -v /var/run/docker.sock:/var/run/docker.sock -v $M:$M -v $WORK/ma:$WORK/ma -w $WORK/ma nvcr.io/nvidia/tritonserver:${TRITON}-py3-sdk \
  sh -c 'model-analyzer profile -f ma.yaml && model-analyzer report -f ma.yaml'
X
step 2 "Gateway and security matrix" 200 <<'X'
python tools/issue_token.py keys
(cd ../.. && MODEL_PATH=artifacts/candidates/baseline/model.onnx MODEL_VERSION=1 bg model uvicorn mlopslab.serve:app --port 8080)
GATEWAY_PUBLIC_KEY=keys/public.pem GATEWAY_POLICY=gateway/policy.yaml setsid nohup uvicorn gateway.app:app --port 9000 > gateway.log 2>&1 < /dev/null & echo "gateway $!" >> "$LOGS/pids"
wait_http http://localhost:8080/readyz 60; wait_http http://localhost:9000/healthz 30
python tools/security_matrix.py --gateway http://localhost:9000 --audit-log gateway.log
X
step 3 "Overload and recovery" 200 needs=2 <<'X'
python tools/overload.py --gateway http://localhost:9000 --seconds 20 --t2-concurrency 120 --t1-concurrency 4 | tee o.log
fact "$(grep '^tier 1' o.log)"; expect 'recovery request after burst: 200' o.log
X
step 3g "Priority inside Triton: REJECT and DELAY" 900 <<'X'
export TRITON=$(sed -n 's/^TRITON=\([^ ]*\).*/\1/p' ../../platform/versions.env)
python ../C05.1-serving-platforms/build_repository.py --model ../../artifacts/candidates/baseline/model.onnx \
  --device gpu --instances 1 --batching triton/priority.pbtxt --out model_repository
docker rm -f triton-prio 2> /dev/null || true
docker run -d --name triton-prio --gpus device=0 -p 8000:8000 -v $PWD/model_repository:/models \
  nvcr.io/nvidia/tritonserver:${TRITON}-py3 tritonserver --model-repository=/models --strict-model-config=true
wait_http http://localhost:8000/v2/health/ready 240 || { docker logs --tail 40 triton-prio; exit 1; }
python tools/triton_priority.py --label REJECT | tee pr.log
sed -i 's/timeout_action: REJECT/timeout_action: DELAY/' model_repository/icop_intent_onnx/config.pbtxt
docker restart triton-prio; sleep 5; wait_http http://localhost:8000/v2/health/ready 240
python tools/triton_priority.py --label DELAY | tee pd.log
while read -r l; do fact "REJECT $l"; done < pr.log; while read -r l; do fact "DELAY $l"; done < pd.log
docker rm -f triton-prio; expect "tier 1 overload.*200: [1-9]" pr.log
X
step 4 "Envoy Gateway route" 900 needs=2 <<'X'
[ -n "$(kubectl -n team-a-staging get svc team-a-intent-staging-intent -o name)" ] || (cd ../.. && scripts/staging_release.sh)
kubectl -n team-a-staging delete configmap jwks --ignore-not-found; kubectl -n team-a-staging create configmap jwks --from-file=jwks=keys/jwks.json
kubectl apply -f envoy-gateway/gateway.yaml -f envoy-gateway/model-server-netpol.yaml
kubectl -n gateway wait gateway/inference --for=condition=Accepted --timeout=2m
kubectl -n envoy-gateway-system wait deploy --all --for=condition=Available --timeout=5m
kubectl -n team-a-staging get securitypolicy,backendtrafficpolicy,httproute -o json | jq -c '.items[] | [.kind, .metadata.name, (.status | .. | .conditions? // empty | .[] | [.type, .status, .message])]'
bg envoy kubectl -n envoy-gateway-system port-forward "$(kubectl -n envoy-gateway-system get svc -o name -l gateway.envoyproxy.io/owning-gateway-name=inference)" 9100:80
sleep 5; python tools/security_matrix.py --gateway http://localhost:9100 --envoy | tee e.log; stop envoy
[ "$(grep -c '^FAIL' e.log || true)" = 0 ]
kubectl -n team-b delete pod direct-call --ignore-not-found; sed "s#COURSE_IMAGE#$COURSE_IMAGE#" envoy-gateway/direct-call.yaml | kubectl apply -f -
wait_pod team-b direct-call 120; kubectl -n team-b logs direct-call; kubectl -n team-b delete pod direct-call
X
