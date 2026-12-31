# Shared by setup.sh, run_all.sh and labs/*.sh. Sourced, not run.
# Every step runs in its own bash with a time limit, so one failure or hang never stops the rest.
TESTS=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); export TESTS

find_code() {
  local c
  for c in "${CODE_DIR:-}" "$TESTS/../Code" "$TESTS"/../*/Code "$HOME"/*/Code; do
    [ -n "$c" ] && [ -f "$c/platform/versions.env" ] && { (cd "$c" && pwd); return; }
  done
  echo "Code/ not found: export CODE_DIR=/path/to/Code" >&2; return 1
}
SRC=$(find_code) || exit 2; export SRC
export WORK=${WORK:-$HOME/lab-work}            # the labs run in a copy, your clone stays clean
export CODE=$WORK/Code
export RUN_ID=${RUN_ID:-$(date +%Y%m%d-%H%M%S)}
export OUT=$TESTS/reports/$RUN_ID
mkdir -p "$WORK/bin" "$OUT"

sync_code() {                                  # copies fixes in, keeps .venv, evidence, models and data
  mkdir -p "$CODE"
  tar -C "$SRC" --exclude=./.venv --exclude=./.venv-feast --exclude='__pycache__' --exclude='./evidence/*/' -cf - . | tar -C "$CODE" --no-same-owner -xf -
  find "$CODE" -name '*.sh' -not -path '*/.venv/*' -exec chmod +x {} +
  git -C "$SRC" log -1 --format='%h %s' > "$CODE/.source-commit" 2> /dev/null || echo unknown > "$CODE/.source-commit"
}

# Tokens and passwords never reach a report.
mask() { sed -E -e 's/\x1b\[[0-9;?]*[A-Za-z]//g' -e 's/eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_.-]+/<jwt>/g' -e 's/hf_[A-Za-z0-9]{10,}/<hf-token>/g' \
  -e 's/(gh[pousr]_|github_pat_)[A-Za-z0-9_]+/<github-token>/g' -e 's#(://[^:/ ]+:)[^@/ ]+@#\1<password>@#g' \
  -e 's/([Pp]assword"?[:=] ?"?)[^ ",]+/\1<password>/g'; }
redact() { mask | tr '\r' '\n' | cut -c1-400; }

lab_begin() {                                  # lab_begin C01.1 "Title" folder-under-Code
  LAB=$1; TITLE=$2; export LAB LABDIR=$CODE/$3
  export LOGS=$OUT/logs/$LAB; rm -rf "$LOGS"; mkdir -p "$LOGS"
  mkdir -p "$WORK/state"; chmod 700 "$WORK/state"; STATE=$WORK/state/$LAB; export STATE; (umask 077; : > "$STATE")     # outside the reports: it holds the environment
  T0=$(date +%s); ROWS=$LOGS/steps.tsv; : > "$ROWS"; BLOCKED=
  [ "$LAB" = SETUP ] || sync_code
  echo; echo "== $LAB $TITLE"
  command -v ss > /dev/null && [ "$(id -u)" = 0 ] && bash "$TESTS/net_watch.sh" $$ >> "$LOGS/net_watch.log" 2>&1 < /dev/null &
  trap lab_end EXIT
  trap 'interrupt' INT TERM
}

status_of() { awk -F'\t' -v i="$1" '$1==i {s=$3} END {print s}' "$ROWS"; }
row() { printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "${VRAM:--}" "$5" >> "$ROWS"; printf '  %-8s %-58s %-7s %5ss  %-14s %s\n' "$1" "${2:0:58}" "$3" "$4" "${VRAM:--}" "${5:0:60}"; }

# GPU memory during a step, read every second. Prints the peak of each GPU in GB, like "3.1 / 3.0".
vram_watch() { while kill -0 $$ 2> /dev/null; do nvidia-smi --query-gpu=index,memory.used --format=csv,noheader,nounits >> "$1" 2> /dev/null; sleep 1; done; }
vram_peak() { awk -F', *' 'NF==2 {if (!($1 in m) || $2 > m[$1]) m[$1] = $2 + 0; if ($1 + 0 > n) n = $1 + 0} END {if (length(m)) for (i = 0; i <= n; i++) printf "%s%.1f", (i ? " / " : ""), m[i] / 1024; else printf "-"}' "$@" 2> /dev/null; }

# The last lines of the running step, on the screen only. They disappear when the step ends.
live() {                                       # live LOGFILE ID TITLE
  local t=$(date +%s) n=0 w l buf lines
  while [ -f "$1.live" ] && kill -0 $$ 2> /dev/null; do
    w=$(stty size < /dev/tty 2> /dev/null | cut -d' ' -f2); [ "${w:-0}" -gt 30 ] || w=100
    mapfile -t lines < <(tail -c 6000 "$1" 2> /dev/null | redact | grep -v '^[[:space:]]*$' | tail -n 6 | expand | cut -c1-$((w - 14)))
    printf -v l '  %-8s %s ... %ss' "$2" "$3" $(($(date +%s) - t)); buf=${l:0:$((w - 1))}$'\n'
    for l in "${lines[@]}"; do buf+=$'\e[2m'"           $l"$'\e[0m\n'; done
    [ $n -gt 0 ] && buf=$'\e['"${n}A"$'\r\e[J'"$buf"
    printf '%s' "$buf"; n=$((${#lines[@]} + 1)); sleep 0.5
  done
  [ $n -gt 0 ] && printf '\e[%dA\r\e[J' $n
}
interrupt() { rm -f "$LOGS"/*.live; [ -n "${RUNNING:-}" ] && kill "$RUNNING" 2> /dev/null; sleep 1; [ -n "${RUNNING:-}" ] && : > "$LOGS/$id.diag" && row "$id" "$title" FAIL 0 "stopped with Ctrl+C"; echo "interrupted"; exit 130; }

require() {                                    # require "what" "made by" 'test command' : blocks the lab if it is missing
  [ -n "$BLOCKED" ] && return 0
  if ! (cd "$CODE" && [ -f "$WORK/env.sh" ] && . "$WORK/env.sh"; cd "$CODE" && eval "$3") > /dev/null 2>&1; then
    BLOCKED="needs $1 (made by $2)"; row "-" "$BLOCKED" BLOCKED 0 ""
  fi
}

manual() { row "$1" "$2" MANUAL 0 "$3"; }      # a step a script cannot do (reading, GitHub, a decision)

step() {                                       # step ID "Title" SECONDS [needs=a,b] [known="text"] <<'EOF' ... commands ...
  local id=$1 title=$2 tmo=$3 a needs= known= body rc t s n
  shift 3; for a in "$@"; do case $a in needs=*) needs=${a#needs=};; known=*) known=${a#known=};; esac; done
  body=$(cat)
  [ -n "$BLOCKED" ] && return 0
  if [ -n "${STEPS:-}" ] && ! [[ " $STEPS " == *" $id "* ]]; then return 0; fi
  for n in ${needs//,/ }; do                   # with STEPS, only the steps of this run count
      s=$(status_of "$n"); [ "$s" = PASS ] || [ -n "${STEPS:-}" -a -z "$s" ] || { row "$id" "$title" SKIP 0 "step $n did not pass"; return 0; }
  done
  { echo '. "$TESTS/step.sh"'; echo "$body"; } > "$LOGS/$id.sh"
  t=$(date +%s)
  local watch=; if command -v nvidia-smi > /dev/null; then vram_watch "$LOGS/$id.vram" & watch=$!; fi
  local view=; : > "$LOGS/$id.log"; [ -t 1 ] && { touch "$LOGS/$id.log.live"; live "$LOGS/$id.log" "$id" "$title" & view=$!; }
  timeout -k 20 "$tmo" bash "$LOGS/$id.sh" > "$LOGS/$id.log" 2>&1 < /dev/null & RUNNING=$!     # in the background, so Ctrl+C works at once
  wait $RUNNING; rc=$?; RUNNING=
  [ -z "$view" ] || { rm -f "$LOGS/$id.log.live"; wait "$view"; }
  [ -z "$watch" ] || { kill "$watch"; wait "$watch"; } 2> /dev/null
  t=$(( $(date +%s) - t ))
  case $rc in 0) s=PASS;; 124|137) s=TIMEOUT; echo "[timeout] still running after $tmo s" >> "$LOGS/$id.log";; *) s=FAIL;; esac
  [ $s = PASS ] || { diag > "$LOGS/$id.diag" 2>&1; [ -n "$known" ] && echo "$known" > "$LOGS/$id.known"; }
  [ $s = PASS ] && [ -n "$known" ] && known="passed, although a problem was expected: $known"
  [ -f "$LOGS/$id.vram" ] && VRAM=$(vram_peak "$LOGS/$id.vram")
  row "$id" "$title" "$s" "$t" "$known"; VRAM=
  return 0
}

diag() {                                       # what the machine and the cluster looked like when a step failed
  echo "# memory (GB), disk"; free -g | sed -n 1,2p; df -h / | tail -1
  command -v nvidia-smi > /dev/null && { echo "# GPUs"; timeout 10 nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu --format=csv,noheader; }
  command -v docker > /dev/null && { echo "# containers"; timeout 10 docker ps -a --format '{{.Names}}\t{{.Status}}\t{{.Image}}' | grep -v kindest | head -15; }
  command -v kubectl > /dev/null && kubectl version --request-timeout=5s > /dev/null 2>&1 && {
    echo "# nodes"; kubectl get nodes --no-headers
    echo "# pods that are not healthy"; kubectl get pods -A --no-headers | awk '{split($3,r,"/")} ($4!="Completed" && $4!="Succeeded") && ($4!="Running" || r[1]!=r[2])' | head -15
    echo "# last warnings"; kubectl get events -A --field-selector type=Warning --sort-by=.lastTimestamp --no-headers 2> /dev/null | tail -12; }
  true
}

lab_end() {
  trap - EXIT
  [ -f "$LOGS/pids" ] && while read -r n p; do kill -- "-$p" 2> /dev/null; done < "$LOGS/pids"
  if declare -F cleanup > /dev/null && [ -z "$BLOCKED" ]; then (cleanup) > "$LOGS/cleanup.log" 2>&1 < /dev/null; fi
  local ev=- bad skipped result
  if [ "$LAB" != SETUP ] && [ -z "$BLOCKED" ] && [ -x "$CODE/.venv/bin/python" ]; then
    ev=$(cd "$CODE" && .venv/bin/python -m mlopslab.evidence "${EVIDENCE_LAB:-$LAB}" 2>&1 | grep -v INFO)
  fi
  bad=$(awk -F'\t' '$3=="FAIL"||$3=="TIMEOUT"' "$ROWS" | wc -l); skipped=$(awk -F'\t' '$3=="SKIP"' "$ROWS" | wc -l)
  if [ -n "$BLOCKED" ]; then result=BLOCKED; elif [ "$bad" -gt 0 ]; then result=FAILED; else result=PASSED; fi
  PEAK=$(cat "$LOGS"/*.vram 2> /dev/null | awk -F', *' '$2 > m {m = $2 + 0} END {if (NR) printf "%.1f", m / 1024}')     # the busiest GPU
  report "$result" "$ev" > "$OUT/$LAB.md"
  local f; for f in "$LOGS"/*.log "$LOGS"/*.out "$LOGS"/*.diag; do [ -f "$f" ] && { mask < "$f" > "$f.tmp" && mv "$f.tmp" "$f"; }; done
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$LAB" "$TITLE" "$result" "$(awk -F'\t' '$3=="PASS"' "$ROWS" | wc -l)" "$bad" "$skipped" "${PEAK:--}" > "$LOGS/result.tsv"
  echo "  -> $result, report: reports/$RUN_ID/$LAB.md"
  case $result in PASSED) exit 0;; FAILED) exit 1;; *) exit 3;; esac
}

report() {
  local id title st sec vram note
  echo "# $LAB $TITLE: $1"; echo
  echo "Run $RUN_ID, $(( ($(date +%s) - T0) / 60 )) min. Code: $(cat "$CODE/.source-commit" 2> /dev/null || echo unknown)."
  [ -f "$WORK/machine.txt" ] && { echo; cat "$WORK/machine.txt"; }
  [ -n "$PEAK" ] && { echo; echo "Peak GPU memory: **$PEAK GB** on one GPU, $(awk -v p="$PEAK" 'BEGIN {print (p < 23.5) ? "fits a 24 GB card." : "does not fit a 24 GB card as it ran here."}') vLLM reserves a fixed share of the card, so its number follows the card's size."; }
  echo; echo "| Step | What | Result | Seconds | Peak GB, GPU 0 / 1 | Note |"; echo "|---|---|---|---|---|---|"
  while IFS=$'\t' read -r id title st sec vram note; do echo "| $id | $title | $st | $sec | $vram | $note |"; done < "$ROWS"
  if grep -qP '\t(FAIL|TIMEOUT)\t' "$ROWS"; then
    echo; echo "## Problems"
    while IFS=$'\t' read -r id title st sec vram note; do
      case $st in FAIL|TIMEOUT) ;; *) continue;; esac
      echo; echo "### Step $id, $title: $st after $sec s"; echo
      [ -f "$LOGS/$id.known" ] && { echo "Expected problem: $(cat "$LOGS/$id.known")"; echo; }
      echo "Commands:"; echo '```bash'; tail -n +2 "$LOGS/$id.sh" | redact; echo '```'
      grep -m1 '^\[failed\]' "$LOGS/$id.log" | redact | sed 's/^/Stopped at: `/; s/$/`/'
      echo; echo "Error lines:"; echo '```'
      grep -nEi 'error|denied|forbidden|refus|fail|exceeded|not found|no such|unauthorized|traceback|killed|insufficient|unable|invalid|unsupported' "$LOGS/$id.log" | awk '!seen[substr($0, index($0,":")+1)]++' | tail -20 | redact; echo '```'
      echo "End of the log (full: logs/$LAB/$id.log):"; echo '```'; tail -50 "$LOGS/$id.log" | redact; echo '```'
      echo "Machine and cluster at that moment:"; echo '```'; redact < "$LOGS/$id.diag"; echo '```'
    done < "$ROWS"
  fi
  [ -s "$LOGS/facts" ] && { echo; echo "## Results worth keeping"; echo; redact < "$LOGS/facts"; }
  [ "$2" = - ] || { echo; echo "## Evidence check"; echo; echo '```'; echo "$2" | redact; echo '```'; }
}
