#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin X3 "PDPL controls" labs/X3-pdpl-compliance
require "the baseline model" "C03.1 step 4" '[ -f artifacts/candidates/baseline/model.onnx ]'

step 1 "Record of processing activities" 60 <<'X'
python pdpl_check.py
T=../../capstone/deploy/platform/kafka-topics.yaml; cp $T /tmp/topics.bak; sed -i '0,/retention.ms: 604800000/s//retention.ms: 2592000000/' $T
must_fail "FAIL|retention" python pdpl_check.py; cp /tmp/topics.bak $T; python pdpl_check.py > /dev/null
X
step 2 "No personal data in the logs" 60 known="needs the two logs of C09.1 step 2" <<'X'
python pdpl_check.py --logs ../C05.2-secure-serving/gateway.log ../../model.log
X
step 3 "Data subject request" 300 <<'X'
python ../../capstone/features/make_customer_features.py; make -C ../../capstone label-queue
python dsr_drill.py init; python dsr_drill.py access --customer C0042
python dsr_drill.py erase --customer C0042 --by vast-test
python dsr_drill.py access --customer C0042 --record-as dsr_access_after
jq -e .data.complete ../../evidence/X3/dsr_erasure.json
X
step 4 "Breach clock" 60 <<'X'
export INCIDENT_LOG=$PWD/incident-x3.jsonl; rm -f $INCIDENT_LOG; T=../C09.2-incident-response/incident/timeline.py
python $T inject --scenario S6 --by instructor; python $T declare --sev 2 --by incident-commander
python $T note --text "debug print wrote request bodies to gateway.log" --by scribe
python $T mitigate --action "removed the print, purged and rotated the logs" --by engineer; python $T resolve --by incident-commander
python breach_clock.py --incident-log $INCIDENT_LOG --personal-data --likely-harm --subjects 1200 --categories "message text" "phone number"
X
