# Loaded at the top of every step.
set -a; [ -f "$WORK/env.sh" ] && . "$WORK/env.sh"; . "$STATE"; set +a
export PATH="$WORK/bin:$PATH" MLFLOW_DISABLE_AGENT_HINT=1 MLFLOW_DISABLE_TELEMETRY=true GIT_TERMINAL_PROMPT=0
[ -f "$CODE/.venv/bin/activate" ] && . "$CODE/.venv/bin/activate"
cd "$LABDIR" 2> /dev/null || cd "$CODE" 2> /dev/null || cd "$WORK"
# Exported variables are carried to the next step.
trap 'rc=$?; export -p | grep -vE "^declare -x (PWD|OLDPWD|SHLVL|LOGS|STATE|LAB|LABDIR|OUT|RUN_ID|TESTS)=" > "$STATE.new" && mv "$STATE.new" "$STATE"; exit $rc' EXIT
trap 'echo "[failed] line $((LINENO - 1)): $BASH_COMMAND (exit $?)"' ERR
set -eE -o pipefail

fact() { echo "- $*" >> "$LOGS/facts"; echo "[result] $*"; }    # a number worth keeping in the report
expect() { grep -qE -- "$1" "$2" || { echo "[check] expected '$1' in $2, got:"; tail -5 "$2"; return 1; }; }
has() { local n; n=$(grep -cE -- "$1" || true); [ "$n" -gt 0 ]; }    # like grep -q, but safe behind a pipe
must_fail() {                                  # must_fail "text in the message" command... : passes only if it is refused
  local want=$1 out; shift
  if out=$("$@" 2>&1); then echo "$out" | tail -20; echo "[check] this should have been refused, but it succeeded: $*"; return 1; fi
  echo "$out" | tail -20; grep -qEi -- "$want" <<< "$out" || { echo "[check] refused, but without '$want'"; return 1; }
}
bg() { local n=$1; shift; setsid nohup "$@" > "$LOGS/$n.out" 2>&1 < /dev/null & echo "$n $!" >> "$LOGS/pids"; }
stop() { local n p; while read -r n p; do [ "$n" = "$1" ] && kill -- "-$p" 2> /dev/null; done < "$LOGS/pids"; sleep 1; true; }
wait_http() {                                  # wait_http URL SECONDS
  local i; for ((i = 0; i < $2; i += 2)); do curl -sf -o /dev/null --max-time 3 "$1" && return 0; sleep 2; done
  echo "[check] no answer from $1 after $2 s"; for f in "$LOGS"/*.out; do [ -f "$f" ] && { echo "--- $(basename "$f")"; tail -15 "$f"; }; done; return 1
}
wait_job() {                                   # wait_job NAMESPACE NAME SECONDS : succeeds only if the Job completes
  local i s; for ((i = 0; i < $3; i += 5)); do
    s=$(kubectl -n "$1" get job "$2" -o jsonpath='{.status.conditions[?(@.status=="True")].type}' 2> /dev/null || true)
    case $s in *Complete*) return 0;; *Failed*) break;; esac; sleep 5; done
  echo "[check] Job $1/$2 did not complete (state: ${s:-none})"
  kubectl -n "$1" describe job "$2" | tail -15; kubectl -n "$1" get workloads 2> /dev/null; kubectl -n "$1" logs "job/$2" --tail=40 || true; return 1
}
wait_pod() {                                   # wait_pod NAMESPACE NAME SECONDS : waits for Succeeded
  kubectl -n "$1" wait "pod/$2" --for=jsonpath='{.status.phase}'=Succeeded --timeout="$3s" || { kubectl -n "$1" describe pod "$2" | tail -20; kubectl -n "$1" logs "$2" --tail=30; return 1; }
}
pull() {                                       # pull IMAGE : a large image with crane, started again if a connection hangs
  docker image inspect "$1" > /dev/null 2>&1 && return 0
  local i t; for i in 1 2 3 4 5; do
    echo "pull $1 (try $i)"; rm -f "$WORK/pull.tar"
    if timeout 240 crane pull --platform linux/amd64 "$1" "$WORK/pull.tar"; then
      t=$(docker load -i "$WORK/pull.tar" | sed -n 's/^Loaded image: //p' | head -1); rm -f "$WORK/pull.tar"
      [ "$t" = "$1" ] || docker tag "$t" "$1"; return 0
    fi
  done; echo "error: cannot pull $1"; return 1
}
in_gpu_image() {                               # run a command in the course GPU image, with the lab folder mounted
  docker run --rm --gpus "${GPUS:-all}" --ipc=host --network host -u "$(id -u):$(id -g)" -e HOME=/tmp -e PYTHONPATH="$CODE/src" -e MLFLOW_DISABLE_AGENT_HINT=1 \
    -e MLOPS_ROUTE=gpu -v "$CODE:$CODE" -w "$PWD" "$COURSE_GPU_IMAGE" "$@"
}
vllm_up() {                                    # vllm_up MODEL_FOLDER SERVED_NAME [vLLM flags] : on port 8000
  local m=$1 n=$2; shift 2; docker rm -f vllm-test > /dev/null 2>&1 || true
  docker run -d --name vllm-test --gpus "${GPUS:-device=0}" --ipc=host -p 8000:8000 -e HF_HUB_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 \
    -v "$CODE/assets:/assets:ro" -v "$CODE/adapters:/adapters:ro" "$VLLM_IMAGE" --model="/assets/$m" --served-model-name="$n" "$@"
  local i; for ((i = 0; i < 900; i += 5)); do curl -sf -o /dev/null localhost:8000/health && return 0
    [ "$(docker inspect -f '{{.State.Running}}' vllm-test)" = true ] || break; sleep 5; done
  docker logs --tail 60 vllm-test; echo "[check] vLLM did not start"; return 1
}
vllm_down() { docker rm -f vllm-test > /dev/null 2>&1 || true; }
kafka_up() {                                   # one broker on localhost:9092 (the repo has topics but no Kafka cluster)
  docker rm -f kafka-test > /dev/null 2>&1 || true
  docker run -d --name kafka-test -p 9092:9092 apache/kafka:4.1.0 > /dev/null
  local i; for ((i = 0; i < 90; i += 3)); do docker exec kafka-test /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --list > /dev/null 2>&1 && return 0; sleep 3; done
  docker logs --tail 30 kafka-test; return 1
}
