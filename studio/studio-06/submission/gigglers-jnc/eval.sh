#!/usr/bin/env bash
# Pinned, unchanged RACE evaluator. Setup never calls a model.
set -euo pipefail
set +x
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
STUDIO="$(cd "$HERE/../.." && pwd)"
BENCHMARK="$HERE/work/deep-research-bench"
PYTHON="$HERE/work/evaluator-venv/bin/python"
REVISION=f2735b5c3636759c22f9e936c0232de8bf545b67
ACTION=run
OUTPUT="$HERE/eval/race-01"
while (($#)); do
  case "$1" in
    --setup-only) ACTION=setup; shift ;;
    --summarize-only) ACTION=summarize; shift ;;
    --output) [[ $# -ge 2 ]] || { echo '--output requires a path' >&2; exit 2; }; OUTPUT="$2"; shift 2 ;;
    --team) [[ "${2:-}" == gigglers-jnc ]] || { echo 'Expected --team gigglers-jnc' >&2; exit 2; }; shift 2 ;;
    --help|-h) echo 'Usage: bash eval.sh [--team gigglers-jnc] [--setup-only | --summarize-only] [--output PATH]'; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
# Relative output paths are resolved from the team submission folder.
[[ "$OUTPUT" == /* ]] || OUTPUT="$HERE/$OUTPUT"
if [[ "$ACTION" == summarize ]]; then
  exec "$PYTHON" "$STUDIO/instruction/code/evaluate.py" --submission "$HERE" --output "$OUTPUT" --summarize-only
fi
if [[ "$ACTION" == setup ]]; then
  mkdir -p "$HERE/work"
  if [[ ! -d "$BENCHMARK" ]]; then
    git clone https://github.com/Ayanami0730/deep_research_bench.git "$BENCHMARK"
    git -C "$BENCHMARK" checkout --detach "$REVISION"
  fi
fi
[[ -d "$BENCHMARK/.git" ]] || { echo 'Run --setup-only first.' >&2; exit 1; }
[[ "$(git -C "$BENCHMARK" rev-parse HEAD)" == "$REVISION" ]] || { echo 'Evaluator revision mismatch; refusing to modify it.' >&2; exit 1; }
[[ -z "$(git -C "$BENCHMARK" status --porcelain --untracked-files=no)" ]] || { echo 'Evaluator has tracked changes; refusing to run.' >&2; exit 1; }
if [[ "$ACTION" == setup ]]; then
  [[ -x "$PYTHON" ]] || python3.12 -m venv "$HERE/work/evaluator-venv"
  "$PYTHON" -m pip install -r "$BENCHMARK/requirements.txt"
  echo 'Free setup complete. No model calls made.'
  exit 0
fi
[[ -x "$PYTHON" ]] || { echo 'Run --setup-only first.' >&2; exit 1; }
for mode in single multi; do
  for task in 99 93 100; do
    [[ -s "$HERE/reports/$mode/$task.md" ]] || { echo "Missing report: reports/$mode/$task.md" >&2; exit 1; }
  done
done
[[ ! -e "$OUTPUT" ]] || { echo 'Output already exists; select a fresh --output eval/race-02 (or later).' >&2; exit 1; }
echo 'RACE makes paid OpenAI calls (gpt-5.5 judge; gpt-5.6-luna cleaner). Team budget: $25 total.'
read -r -p 'Have you checked remaining budget and approved this paid run? Type yes: ' approval
[[ "$approval" == yes ]] || { echo 'Cancelled; no model calls made.'; exit 1; }
export OPENAI_API_KEY="$(cat "$HOME/.config/agentic/openai_key")"
[[ -n "$OPENAI_API_KEY" ]] || { echo 'Key file is empty.' >&2; exit 1; }
trap 'unset OPENAI_API_KEY' EXIT
LLM_BACKEND=openai RACE_MODEL=gpt-5.5 CLEAN_MODEL=gpt-5.6-luna \
  "$PYTHON" "$STUDIO/instruction/code/evaluate.py" --submission "$HERE" --benchmark "$BENCHMARK" --output "$OUTPUT"
