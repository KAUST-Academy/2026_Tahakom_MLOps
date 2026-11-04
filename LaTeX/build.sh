#!/bin/bash
# Build the decks in LaTeX/slides/ and LaTeX/labs/ into the PDFs the site links.
#
#   LaTeX/build.sh                                           # every deck, in parallel
#   LaTeX/build.sh slides/Day_2/03_Batch_and_Streaming_Data_Ingestion.tex   # one deck
#   LaTeX/build.sh labs/Day_5/*.tex                          # several (paths relative to LaTeX/)
#   LaTeX/build.sh -j 4 ...                                  # at most 4 decks at once (default: all cores)
#   LaTeX/build.sh --keep-logs ...                           # keep LaTeX/build/ for debugging
#
# Where each deck goes:
#   slides/Day_N/<name>.tex  -> Slides/Day_N/<name>.pdf     a teaching topic, or the day overview
#   labs/Day_N/<name>.tex    -> Labs/Day_N/<name>.pdf       a required lab
#   labs/Guide/<name>.tex    -> Labs/<name>.pdf             the execution guide and the capstone
#   slides/Extra, labs/Extra -> Extra/<name>.pdf            the complete decks, as main.tex builds them
#
# XeLaTeX, two passes per deck: the slides place their overlays against the page corner
# and resolve page references, which only the second pass knows. A deck is copied out
# only when it built cleanly, so a failed build never replaces a good PDF. Exits non-zero
# if any deck fails; its log is kept in LaTeX/build/logs/.

set -uo pipefail

LATEX_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
REPO_DIR="$( dirname "$LATEX_DIR" )"
KEEP_LOGS=0
JOBS=""
ONE=0
DECKS=()

while [ $# -gt 0 ]; do
  case $1 in
    --keep-logs) KEEP_LOGS=1 ;;
    -j) shift; JOBS="$1" ;;
    -j*) JOBS="${1#-j}" ;;
    --one) ONE=1 ;;   # internal: build exactly one deck, used by the parallel run
    -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
    *) DECKS+=("${1#LaTeX/}") ;;
  esac
  shift
done

# Use xelatex from PATH, or a TinyTeX / MacTeX install that is not on PATH.
if ! command -v xelatex > /dev/null; then
  for bin in "$HOME"/Library/TinyTeX/bin/* "$HOME"/.TinyTeX/bin/* /Library/TeX/texbin; do
    if [ -x "$bin/xelatex" ]; then PATH="$bin:$PATH"; break; fi
  done
fi
command -v xelatex > /dev/null || { echo "xelatex not found: install TinyTeX (see LaTeX/README.md)"; exit 1; }
export PATH

cd "$LATEX_DIR" || exit 1

# dest DECK -> the folder its PDF goes to, or nothing if DECK is not in a deck folder
dest() {
  local proj sub
  proj="${1%%/*}"; sub="$(dirname "${1#*/}")"
  case "$proj/$sub" in
    slides/Day_*) echo "$REPO_DIR/Slides/$sub" ;;
    labs/Day_*) echo "$REPO_DIR/Labs/$sub" ;;
    labs/Guide) echo "$REPO_DIR/Labs" ;;
    slides/Extra|labs/Extra) echo "$REPO_DIR/Extra" ;;
  esac
}

ERR_RE='^!|\.tex:[0-9]+: '

# build_one DECK -> 0 when its PDF was written cleanly and copied out
build_one() {
  local deck="$1" proj rel out base log status errs to pages overfull missing undef
  [ -f "$deck" ] || { echo "--- $deck"; echo "  No such deck: LaTeX/$deck"; return 1; }
  to="$(dest "$deck")"
  [ -n "$to" ] || { echo "--- $deck"; echo "  Not in a deck folder: LaTeX/$deck"; return 1; }
  proj="${deck%%/*}"; rel="${deck#*/}"
  base="$(basename "${rel%.tex}")"
  out="$LATEX_DIR/build/$proj/$(dirname "$rel")/$base"
  log="$out/$base.log"
  mkdir -p "$out"
  rm -f "$out/$base.pdf"
  for pass in 1 2; do
    (cd "$proj" && xelatex -interaction=nonstopmode -halt-on-error -file-line-error \
      -output-directory="$out" "$rel" > /dev/null 2>&1)
    status=$?
    [ "$status" -eq 0 ] || break
  done
  errs=0
  [ -f "$log" ] && errs=$(grep -cE "$ERR_RE" "$log")
  if [ "$status" -ne 0 ] || [ "$errs" -ne 0 ] || [ ! -f "$out/$base.pdf" ]; then
    mkdir -p "$LATEX_DIR/build/logs"
    [ -f "$log" ] && cp "$log" "$LATEX_DIR/build/logs/$base.log"
    {
      echo "--- $deck"
      echo "  FAILED  (log kept at LaTeX/build/logs/$base.log)"
      [ -f "$log" ] && grep -nE -A2 "$ERR_RE" "$log" | head -6 | sed 's/^/      /'
    }
    return 1
  fi
  pages=$(sed -n 's/^Output written on .*(\([0-9]*\) page.*/\1/p' "$log" | tail -1)
  overfull=$(grep -c '^Overfull' "$log")
  missing=$(grep -c 'Missing character' "$log")
  undef=$(grep -cE "Reference .* undefined|There were undefined references" "$log")
  mkdir -p "$to"
  mv "$out/$base.pdf" "$to/$base.pdf"
  echo "  ok  pages=${pages:-?}  overfull=$overfull  missing_chars=$missing  undefined_refs=$undef  -> ${to#"$REPO_DIR"/}/$base.pdf"
  return 0
}

if [ "$ONE" -eq 1 ]; then
  build_one "${DECKS[0]}"
  exit $?
fi

if [ ${#DECKS[@]} -eq 0 ]; then
  for f in slides/Day_*/*.tex labs/Day_*/*.tex labs/Guide/*.tex slides/Extra/*.tex labs/Extra/*.tex; do
    [ -f "$f" ] && DECKS+=("$f")
  done
fi

if [ -z "$JOBS" ]; then
  JOBS=$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 4)
fi

# Each deck builds in its own folder under build/, so decks can build side by side.
# Output is collected per deck and printed in order, so a parallel run reads the same.
mkdir -p build/status
rm -f build/status/*
i=0
for f in "${DECKS[@]}"; do
  i=$((i + 1))
  printf '%04d\t%s\n' "$i" "$f"
done | xargs -P "$JOBS" -L 1 bash -c '
  n="${0}"; f="${1}"
  if "'"$LATEX_DIR/build.sh"'" --one "$f" > "'"$LATEX_DIR"'/build/status/$n.out" 2>&1; then
    echo "$f" > "'"$LATEX_DIR"'/build/status/$n.ok"
  else
    echo "$f" > "'"$LATEX_DIR"'/build/status/$n.fail"
  fi'

FAILED=()
BUILT=0
i=0
for f in "${DECKS[@]}"; do
  i=$((i + 1))
  n=$(printf '%04d' "$i")
  if [ -f "build/status/$n.ok" ]; then
    echo "--- $f"
    cat "build/status/$n.out"
    BUILT=$((BUILT + 1))
  else
    cat "build/status/$n.out" 2> /dev/null
    FAILED+=("$f")
  fi
done
rm -rf build/status

if [ "$KEEP_LOGS" -eq 0 ]; then
  find build -type f ! -path 'build/logs/*' -delete 2> /dev/null
  find build -type d -empty -delete 2> /dev/null
fi

if [ ${#FAILED[@]} -ne 0 ]; then
  echo
  echo "BUILD FAILED for ${#FAILED[@]} deck(s): ${FAILED[*]}"
  exit 1
fi
echo "Built $BUILT deck(s)."
