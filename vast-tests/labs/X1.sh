#!/usr/bin/env bash
. "$(dirname "$0")/../lib.sh"
lab_begin X1 "Air-gapped delivery" .
require "the cluster" "setup.sh step 6" 'kubectl get nodes'
cleanup() { . "$TESTS/step.sh"; platform/kind/airgap-registry.sh --remove mlops; }

step 1 "Inventory" 60 <<'X'
platform/list-images.sh | tee "$LOGS/images.txt"; fact "$(wc -l < "$LOGS/images.txt") images listed"
X
step 2 "Build the bundle" 300 <<'X'
rm -rf data/work/x1; mkdir -p data/work/x1; bg upstream crane registry serve --address localhost:5011; sleep 3
echo hello > data/work/x1/a.txt && tar -C data/work/x1 -cf data/work/x1/a.tar a.txt
crane append -f data/work/x1/a.tar -t localhost:5011/team-a/intent:1 --insecure
echo localhost:5011/team-a/intent:1 > data/work/x1/images.txt
python platform/airgap/bundle.py --out data/work/x1/bundle --images-file data/work/x1/images.txt --insecure --skip-charts --skip-wheels
X
step 3 "Verify and catch tampering" 60 needs=2 <<'X'
python platform/airgap/load.py --bundle data/work/x1/bundle --verify-only
cp data/work/x1/bundle/versions.env /tmp/v.bak; echo x >> data/work/x1/bundle/versions.env
must_fail "MISMATCH" python platform/airgap/load.py --bundle data/work/x1/bundle --verify-only; cp /tmp/v.bak data/work/x1/bundle/versions.env
X
step 4 "Load, pull through the mirror" 300 needs=3 <<'X'
platform/kind/local-registry.sh
python platform/airgap/load.py --bundle data/work/x1/bundle --registry localhost:5001 --insecure --record
platform/kind/airgap-registry.sh mlops
D=$(jq -r '.images[0].digest' data/work/x1/bundle/BUNDLE.json)
docker exec mlops-worker crictl pull docker.io/team-a/intent@$D
platform/kind/airgap-registry.sh --remove mlops
X
