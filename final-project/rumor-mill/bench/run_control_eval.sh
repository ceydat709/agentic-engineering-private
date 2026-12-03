#!/usr/bin/env bash
# Control-plane evaluation on the frozen test split (rules: plan/5-control-plane.md).
#   1. both workers on every test claim: the Rumor Mill worker replays the recorded B4 test
#      runs (no new spend), the Agents SDK worker runs live (~$0.75 AVeriTeC, ~$0.35 FEVER);
#   2. reliability (pass^k): B4 and the SDK worker 3 times on the first $RELIABILITY_N claims
#      (~$2.30 AVeriTeC at N=20). Repeat 1 is reused from step 1 and from the test run.
# Needs the OpenAI key loaded (see run_final.sh). Resumable: finished jobs and runs are skipped.
#     DATASETS=averitec bash bench/run_control_eval.sh
#     DATASETS=averitec RELIABILITY_N=0 bash bench/run_control_eval.sh     # step 1 only
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-backend/.venv/bin/python}
PY="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")"
DATASETS=${DATASETS:-"averitec fever"}
N=${RELIABILITY_N:-20}
export RUMOR_MILL_PRICE_INPUT_PER_MTOK=${RUMOR_MILL_PRICE_INPUT_PER_MTOK:-0.20}
export RUMOR_MILL_PRICE_OUTPUT_PER_MTOK=${RUMOR_MILL_PRICE_OUTPUT_PER_MTOK:-1.20}
: "${OPENAI_API_KEY:?Load the key first: read -rs \"OPENAI_API_KEY?OpenAI key: \" && export OPENAI_API_KEY}"

for ds in $DATASETS; do
  claims="bench/samples/${ds}_test_claims.jsonl"; gold="bench/samples/${ds}_test_gold.jsonl"
  out="bench/results/control/$ds"; raw="bench/runs/raw/test"
  [[ -f bench/results/test/$ds/runs.jsonl ]] || { echo "no recorded $ds test runs: run bench/run_final.sh first"; exit 1; }

  echo "== $ds: control plane on all test claims (Agents SDK live, Rumor Mill replayed)"
  "$PY" -m bench.control_eval --dataset "$ds" --claims "$claims" --gold "$gold" \
    --replay "bench/results/test/$ds/runs.jsonl" --llm openai --budget-usd "${CONTROL_CAP_USD:-1.5}" --out "$out" > /dev/null

  if [[ $N -gt 0 ]]; then
    echo "== $ds: reliability, B4 x3 on the first $N claims"
    mkdir -p "$raw/${ds}-b4x3"
    head -n "$N" "$claims" > "$raw/${ds}-b4x3/claims.jsonl"
    if [[ ! -f "$raw/${ds}-b4x3/runs.jsonl" ]]; then  # seed with the test run's repeat 1, so only 2 and 3 run
      "$PY" - "$ds" "$N" <<'PYEOF'
import json, sys
ds, n = sys.argv[1], int(sys.argv[2])
ids = [json.loads(l)["claim_id"] for l in open(f"bench/samples/{ds}_test_claims.jsonl")][:n]
rows = [l for l in open(f"bench/results/test/{ds}/runs.jsonl") if json.loads(l)["config_id"] == "B4" and json.loads(l)["claim_id"] in ids]
open(f"bench/runs/raw/test/{ds}-b4x3/runs.jsonl", "w").writelines(rows)
PYEOF
    fi
    "$PY" -m bench.harness --claims "$raw/${ds}-b4x3/claims.jsonl" --configs B4 --repeats 3 --split test \
      --retrieval "$ds" --llm openai --cap-usd "${RELIABILITY_CAP_USD:-2.5}" --out "$raw/${ds}-b4x3"
    echo "== $ds: reliability, control plane x3 (Agents SDK live for repeats 2-3)"
    "$PY" -m bench.control_eval --dataset "$ds" --claims "$claims" --gold "$gold" --limit "$N" --repeats 3 \
      --replay "$raw/${ds}-b4x3/runs.jsonl" --llm openai --budget-usd "${CONTROL_CAP_USD:-1.5}" --out "$out/reliability" > /dev/null
    cp "$raw/${ds}-b4x3/runs.jsonl" "$out/reliability/b4_runs.jsonl"
  fi
  echo; cat "$out/results.md"; [[ -f $out/reliability/results.md ]] && cat "$out/reliability/results.md"
done
echo "Commit: git add bench/results/control && git commit -m 'Control-plane evaluation and reliability' && git pull --rebase && git push"
