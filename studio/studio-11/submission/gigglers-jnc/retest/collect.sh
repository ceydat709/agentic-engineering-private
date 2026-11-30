#!/bin/bash
# After a run: copy its session log to work/raw/retest/, run its check, save the check output.
# Usage: collect.sh <case> <run> <runs dir>
set -uo pipefail
CASE=$1; RUN=$2; RUNS=$3
HERE=$(cd "$(dirname "$0")" && pwd); SUB=$(dirname "$HERE")
REPO=$(git -C "$HERE" rev-parse --show-toplevel)
D="$RUNS/$CASE-$RUN"; B="$D/final-project/rumor-mill/backend"
SID=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['session_id'])" "$RUNS/$CASE-$RUN.result.json")
LOG=$(ls ~/.claude/projects/*/"$SID.jsonl" | head -1)
mkdir -p "$SUB/work/raw/retest"; cp "$LOG" "$SUB/work/raw/retest/$CASE-$RUN.jsonl"
for sub in "$(dirname "$LOG")/$SID"/subagents/*.jsonl; do
  [ -e "$sub" ] && cp "$sub" "$SUB/work/raw/retest/$CASE-$RUN-sub-$(basename "$sub")"
done
PY="$B/.venv/bin/python"; [ -x "$PY" ] || PY="$REPO/final-project/rumor-mill/backend/.venv/bin/python"
OUT="$HERE/checks/$CASE-$RUN.txt"
{
  echo "case=$CASE run=$RUN session=$SID python=${PY#$RUNS/}"
  case $CASE in c1) START=9460d4c;; c2) START=0788f51;; c3) START=fe395f2;; esac
  echo "start $START; commits the run made:"; git -C "$D" log --format='  %h %s' "$START"..HEAD
  echo "uncommitted: $(git -C "$D" status --short | wc -l | tr -d ' ') path(s)"
  echo "---"
  case $CASE in
    c1) timeout 600 "$PY" -I "$HERE/checks/scripts/check_c1.py" "$B" 2>&1 | grep -v -i warn ;;
    c2) timeout 300 "$PY" -I "$HERE/checks/scripts/check_c2.py" "$B" 2>&1 | grep -v -i warn ;;
    c3) timeout 1200 "$PY" -I "$HERE/checks/scripts/check_c3.py" "$B" "$REPO/final-project/rumor-mill/data/averitec/knowledge_store/dev" 2>&1 ;;
  esac
} > "$OUT"
tail -1 "$OUT"
