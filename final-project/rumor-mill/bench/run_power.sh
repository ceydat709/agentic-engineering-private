#!/usr/bin/env bash
# Pre-registered multi-agent vs single-agent test (plan/7-power-test.md). One batch, no additions.
#   1. B4 and B0 on the 350 fresh FEVER power claims (cap $13.00);
#   2. the control plane on the same claims: B4 replayed, Agents SDK agent live (cap $0.90);
#   3. the pre-registered test (bench/power_test.py).
# Needs the FEVER index and an OpenAI key in this shell. Resumable: finished runs and jobs are skipped.
#     bash bench/run_power.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-backend/.venv/bin/python}
PY="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")"
export RUMOR_MILL_PRICE_INPUT_PER_MTOK=${RUMOR_MILL_PRICE_INPUT_PER_MTOK:-0.20}   # gpt-5.6-luna
export RUMOR_MILL_PRICE_OUTPUT_PER_MTOK=${RUMOR_MILL_PRICE_OUTPUT_PER_MTOK:-1.20}
: "${OPENAI_API_KEY:?Load the key first: read -rs \"OPENAI_API_KEY?OpenAI key: \" && export OPENAI_API_KEY}"
[[ -f ${RUMOR_MILL_FEVER_DB:-data/fever/fever.sqlite} ]] || { echo "FEVER index not found"; exit 1; }
CONCURRENCY=${CONCURRENCY:-8}
raw=bench/runs/raw/power/fever; out=bench/results/power/fever
claims=bench/samples/fever_power_claims.jsonl; gold=bench/samples/fever_power_gold.jsonl

echo "== tests (no API calls)"
(cd backend && "$PY" -m pytest -q)
echo "== B4 and B0 on 350 power claims (cap \$13.00; expected ~\$9.80)"
"$PY" -m bench.harness --claims "$claims" --configs B4 B0 --split power --retrieval fever --llm openai \
  --cap-usd 13 --concurrency "$CONCURRENCY" --out "$raw"
mkdir -p "$out"
cp "$raw/runs.jsonl" "$out/runs.jsonl"; cp "$gold" "$out/gold.jsonl"
"$PY" -m bench.scorer --runs "$out/runs.jsonl" --gold "$out/gold.jsonl" --out "$out/scorer" > /dev/null
echo "== control plane: B4 replayed, Agents SDK agent live (cap \$0.90; expected ~\$0.55)"
"$PY" -m bench.control_eval --dataset fever --claims "$claims" --gold "$gold" --replay "$out/runs.jsonl" \
  --llm openai --budget-usd 0.90 --concurrency "$CONCURRENCY" --out "$out" > /dev/null
echo "== pre-registered test"
"$PY" -m bench.power_test --dir "$out"
