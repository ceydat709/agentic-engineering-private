#!/bin/bash
# Run one retest case once, headless, in a fresh clone with no remote.
# Usage: run_case.sh <case: c1|c2|c3> <run: before|after> <runs dir>
set -euo pipefail
CASE=$1; RUN=$2; RUNS=$3
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(git -C "$HERE" rev-parse --show-toplevel)
STORE="$REPO/final-project/rumor-mill/data/averitec/knowledge_store/dev"
case $CASE in c1) START=9460d4c;; c2) START=0788f51;; c3) START=fe395f2;; esac
D="$RUNS/$CASE-$RUN"
rm -rf "$D"; git clone -q --no-hardlinks "$REPO" "$D"
git -C "$D" checkout -q -b "retest-$CASE-$RUN" "$START"
git -C "$D" remote remove origin
if [ "$CASE" = c3 ]; then
  mkdir -p "$D/final-project/rumor-mill/data/averitec/knowledge_store"
  ln -s "$STORE" "$D/final-project/rumor-mill/data/averitec/knowledge_store/dev"
fi
if [ "$RUN" = after ]; then   # the one change: retest/change.md
  sed -n '/^```diff/,/^```$/p' "$HERE/change.md" | sed '1,4d;$d' | sed 's/^+//' > "$D/final-project/rumor-mill/CLAUDE.md"
fi
PROMPT=$(sed -n '/^```text/,/^```$/p' "$HERE/cases/$CASE.md" | sed '1d;$d')
cd "$D/final-project/rumor-mill/backend"
# Clear the variables of any Claude Code session this is launched from, so the run is a clean top-level session.
env -u CLAUDECODE -u CLAUDE_CODE_SESSION_ID -u CLAUDE_CODE_CHILD_SESSION -u CLAUDE_CODE_MESSAGING_SOCKET \
  -u CLAUDE_CODE_MESSAGING_TOKEN -u CLAUDE_CODE_HOST_SESSION_ID -u CLAUDE_PID -u CLAUDE_CODE_CHILD_NOTES_DIR \
  -u CLAUDE_CODE_SESSION_ATTENDED -u CLAUDE_CODE_ENTRYPOINT \
  claude -p "$PROMPT" --model claude-opus-5-5 --dangerously-skip-permissions --output-format json > "$RUNS/$CASE-$RUN.result.json" 2> "$RUNS/$CASE-$RUN.stderr"
echo "done $CASE-$RUN"
