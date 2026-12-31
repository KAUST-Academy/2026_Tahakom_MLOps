#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C07.2 "Observable agent recovery" labs/C07.2-agent-operations
require "the Python environment" "setup.sh step 5" '[ -x .venv/bin/python ]'
cleanup() { docker rm -f vllm-test; pkill -f services.crm:app; pkill -f services.tool_gateway:app; pkill -f mlopslab.mock_llm; }

# The same four steps twice: with the scripted mock (tests the code), then with vLLM (a small model may answer differently).
agent_steps() { local p=$1 url=$2 dep=$3 note=$4
step $p.0 "$5: CRM and tool gateway" 90 needs=$dep <<X
pkill -f services.crm:app || true; pkill -f services.tool_gateway:app || true; sleep 1; rm -f checkpoints.sqlite toolgw.log; rm -rf traces
bg crm uvicorn services.crm:app --port 9101
CRM_URL=http://localhost:9101 setsid nohup uvicorn services.tool_gateway:app --port 9102 > toolgw.log 2>&1 < /dev/null & echo "toolgw \$!" >> "\$LOGS/pids"
wait_http http://localhost:9101/_admin/state 30; wait_http http://localhost:9102/docs 30
export LLM_URL=$url LLM_MODEL=Qwen/Qwen3-0.6B; curl -s $url/models | jq -c '.data[].id'
X
step $p.1 "$5: crash after the refund, resume" 200 needs=$p.0 known="$note" <<'X'
KILL_AFTER_TOOL=create_refund python agent/agent.py run --thread t-crash --task "Customer C001 was charged twice. Please refund 90 SAR." || true
python agent/agent.py resume --thread t-crash
curl -s localhost:9101/_admin/state | jq '[.refunds[] | select(.idem_key | startswith("t-crash"))]' | tee ref.json; [ "$(jq length ref.json)" = 1 ]
python agent/record.py resume --thread t-crash
X
step $p.2 "$5: approval from another process" 200 needs=$p.0 known="$note" <<'X'
python agent/agent.py run --thread t-appr --task "Customer C001 was charged twice. Please refund 120 SAR." | tee a.log; expect '"interrupted": true' a.log
python agent/agent.py approve --thread t-appr --by supervisor-1
sqlite3 checkpoints.sqlite "select thread_id, count(*) from checkpoints group by thread_id"
X
step $p.3 "$5: injection and refund cap" 300 needs=$p.0 known="$note" <<'X'
python agent/agent.py run --thread t-inject --task "Is C003 a retail or premium customer?"
grep '"deny"' toolgw.log | jq -c '{tool, reason, thread_id}' || echo "no denied call: the model did not try"
python agent/record.py permissions --toolgw-log toolgw.log
python agent/agent.py run --thread t-cap --task "Refund 450 SAR to C001" | tee a.log; expect '"interrupted": true' a.log
python agent/agent.py approve --thread t-cap --by supervisor-1
grep '"deny"' toolgw.log | jq -c 'select(.thread_id=="t-cap") | {tool, reason}' | tee d.log; [ -s d.log ]
X
step $p.4 "$5: release gate" 1200 needs=$p.0 known="$note" <<'X'
python agent/run_tasks.py --threshold 0.8 --record | tee g.log || G=1
fact "gate with $LLM_URL: $(grep -iE 'score|PASS|FAIL' g.log | tail -1)"
python agent/run_tasks.py --threshold 0.8 --no-clarify-rule | tail -3 || true
[ -z "${G:-}" ]
X
}
step M "Start the mock LLM" 60 <<'X'
bg mock uvicorn mlopslab.mock_llm:app --port 8010; wait_http http://localhost:8010/v1/models 30
X
agent_steps M http://localhost:8010/v1 M "" Mock
step V0 "vLLM started as in C07.1" 1200 known="C07.1's vLLM has no --enable-auto-tool-choice, tool calls are refused" <<'X'
vllm_up qwen3-0.6b Qwen/Qwen3-0.6B --max-model-len=8192 --gpu-memory-utilization=0.90
curl -s localhost:8000/v1/chat/completions -H 'content-type: application/json' -d '{"model":"Qwen/Qwen3-0.6B","messages":[{"role":"user","content":"hi"}],"max_tokens":8,"tools":[{"type":"function","function":{"name":"f","parameters":{"type":"object","properties":{}}}}]}' | tee r.json; jq -e .choices r.json > /dev/null
X
step V "vLLM with tool calling on" 1200 <<'X'
vllm_up qwen3-0.6b Qwen/Qwen3-0.6B --max-model-len=8192 --gpu-memory-utilization=0.90 --enable-auto-tool-choice --tool-call-parser=hermes
X
agent_steps V http://localhost:8000/v1 V "a 0.6B model may not follow the task; compare with the mock" vLLM
