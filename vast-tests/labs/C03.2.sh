#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin C03.2 "Candidate quality gates" labs/C03.2-candidate-evaluation
require "both candidates" "C03.1 step 4" '[ -f artifacts/candidates/baseline/meta.json ] && [ -f artifacts/candidates/selected/meta.json ]'
cleanup() { docker rm -f vllm-test; }

step 1 "Evaluate both candidates" 600 <<'X'
python eval/evaluate.py --out report; ls report
X
step 2 "Apply the rule" 60 needs=1 <<'X'
python gate/apply_gate.py --report report/report.json --rule gate/acceptance_rule.yaml | tee g.log || true
expect 'KEEP_BASELINE|PROMOTE' g.log; fact "gate: $(grep -oE 'KEEP_BASELINE|PROMOTE' g.log | head -1)"
X
step 3b "LLM judge (vLLM, Qwen3-0.6B)" 1500 <<'X'
vllm_up qwen3-0.6b Qwen/Qwen3-0.6B --max-model-len=8192
JUDGE_BASE_URL=http://localhost:8000/v1 JUDGE_MODEL=Qwen/Qwen3-0.6B python eval/judge.py --judge llm --out report/judge_llm.json --evidence-name judge_llm
fact "LLM judge: $(jq -c '{kappa,position_swap_consistency,accuracy_vs_reference}' report/judge_llm.json)"
JUDGE_THINK=1 JUDGE_BASE_URL=http://localhost:8000/v1 JUDGE_MODEL=Qwen/Qwen3-0.6B python eval/judge.py --judge llm --out report/judge_think.json --evidence-name judge_think
for f in llm think; do fact "$f: $(jq -c '{unparsed_answers,verdicts,kappa,position_swap_consistency,accuracy_vs_reference,accuracy_by_flaw,orders:([.items[]|.order_ab+"/"+.order_ba]|group_by(.)|map({(.[0]):length})|add)}' report/judge_$f.json)"; done
vllm_down; jq -e '.unparsed_answers == 0' report/judge_llm.json
X
step 3 "Heuristic judge" 60 <<'X'
python eval/judge.py --judge heuristic
X
step 4 "Active learning against random" 600 <<'X'
python active/al_round.py --budget 200 --record
X
step 5 "Model card" 60 needs=2 <<'X'
python eval/model_card.py --report report/report.json --decision ../../evidence/C03.2/gate_decision.json
X
manual 5b "Fill the TODOs in the model card" "written by a person; C10.1's gate blocks on it"
