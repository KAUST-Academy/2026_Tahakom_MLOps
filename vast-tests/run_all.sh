#!/usr/bin/env bash
# Run every lab, one after the other. A failed lab never stops the next one; a lab that needs
# something a failed step should have made is marked BLOCKED, with the reason.
#   bash run_all.sh                              setup, then the 23 labs
#   bash run_all.sh C03.1 C03.2                  only these
#   bash run_all.sh --from C05.1                 from this lab to the end
TESTS=$(cd "$(dirname "$0")" && pwd)
ORDER="C01.1 C01.2 C02.1 C02.2 C03.1 C03.2 C04.1 C04.2 C05.1 C05.2 C06.1 C06.2 C07.1 C07.2 X2 C08.1 C08.2 X1 C09.1 C09.2 C10.1 X3 C10.2"
SETUP=1; LABS=$ORDER
case "${1:-}" in
  --from) SETUP=; LABS=$(tr ' ' '\n' <<< "$ORDER" | sed -n "/^$2\$/,\$p");;
  -h|--help) sed -n 2,7p "$0"; exit 0;;
  "") ;;
  *) SETUP=; LABS=$*;;
esac
for l in $LABS; do [ -f "$TESTS/labs/$l.sh" ] || { echo "no lab $l. Labs: $ORDER"; exit 2; }; done
export RUN_ID=${RUN_ID:-$(date +%Y%m%d-%H%M%S)}; OUT=$TESTS/reports/$RUN_ID; mkdir -p "$OUT/logs"
trap 'STOP=1' INT

summary() {
  { echo "# Test run $RUN_ID"; echo; cat "${WORK:-$HOME/lab-work}/machine.txt" 2> /dev/null; echo
    echo "| Lab | Result | Passed | Failed | Skipped | Peak GPU GB | Report |"; echo "|---|---|---|---|---|---|---|"
    for l in SETUP $LABS; do f=$OUT/logs/$l/result.tsv; [ -f "$f" ] && awk -F'\t' '{printf "| %s %s | %s | %s | %s | %s | %s | [%s.md](%s.md) |\n",$1,$2,$3,$4,$5,$6,($7==""?"-":$7),$1,$1}' "$f"; done
    echo; echo "## Every step that failed"; echo; echo "| Lab | Step | What | Result | Expected problem |"; echo "|---|---|---|---|---|"
    for l in SETUP $LABS; do f=$OUT/logs/$l/steps.tsv; [ -f "$f" ] && awk -F'\t' -v l=$l '$3=="FAIL"||$3=="TIMEOUT"||$3=="BLOCKED" {printf "| %s | %s | %s | %s | %s |\n",l,$1,$2,$3,($6==""?"**no, new**":$6)}' "$f"; done
  } > "$OUT/SUMMARY.md"
}
if [ -n "$SETUP" ]; then
  bash "$TESTS/setup.sh"; summary
  [ -x "${WORK:-$HOME/lab-work}/Code/.venv/bin/python" ] || { echo "Setup did not get as far as the Python environment: fix reports/$RUN_ID/SETUP.md first"; exit 1; }
fi
for l in $LABS; do [ -n "${STOP:-}" ] && break; bash "$TESTS/labs/$l.sh"; summary; done
echo; sed -n '/^| Lab | Result/,/^$/p' "$OUT/SUMMARY.md"; echo "Summary: reports/$RUN_ID/SUMMARY.md"
