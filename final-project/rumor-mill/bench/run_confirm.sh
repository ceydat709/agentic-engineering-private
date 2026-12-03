#!/usr/bin/env bash
# Pre-registered trust-signal confirmation (plan/6-trust-signal.md). One batch, no additions.
#   1. the frozen system's Rumor Mill worker (B4, prompts v3.1) on the fresh confirm claims
#      (90 FEVER + 30 AVeriTeC), with spending caps;
#   2. the control plane on the same claims: Rumor Mill replayed from step 1, Agents SDK live;
#   3. the pre-registered test (bench/trust_test.py).
# Needs the FEVER index and the OpenAI key in this shell. Resumable: finished runs and jobs are skipped.
#     bash bench/run_confirm.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-backend/.venv/bin/python}
PY="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")"
export RUMOR_MILL_PRICE_INPUT_PER_MTOK=${RUMOR_MILL_PRICE_INPUT_PER_MTOK:-0.20}   # gpt-5.6-luna
export RUMOR_MILL_PRICE_OUTPUT_PER_MTOK=${RUMOR_MILL_PRICE_OUTPUT_PER_MTOK:-1.20}
: "${OPENAI_API_KEY:?Load the key first: read -rs \"OPENAI_API_KEY?OpenAI key: \" && export OPENAI_API_KEY}"
[[ -f ${RUMOR_MILL_FEVER_DB:-data/fever/fever.sqlite} ]] || { echo "FEVER index not found"; exit 1; }
# Caps from plan/6 (total $4.50). Expected: FEVER B4 ~$1.95 + SDK ~$0.13, AVeriTeC B4 ~$1.04 + SDK ~$0.25.
b4_cap()  { if [[ $1 == fever ]]; then echo 2.30; else echo 1.50; fi; }
sdk_cap() { if [[ $1 == fever ]]; then echo 0.30; else echo 0.40; fi; }

echo "== tests (no API calls)"
(cd backend && "$PY" -m pytest -q)
echo "== AVeriTeC knowledge store for the confirm claims"
"$PY" -m bench.fetch_averitec_store --claims bench/samples/averitec_confirm_claims.jsonl

for ds in fever averitec; do
  raw="bench/runs/raw/confirm/$ds"; out="bench/results/confirm/$ds"
  echo "== $ds: B4 on the confirm claims (cap \$$(b4_cap $ds))"
  "$PY" -m bench.harness --claims "bench/samples/${ds}_confirm_claims.jsonl" --configs B4 --split confirm \
    --retrieval "$ds" --llm openai --cap-usd "$(b4_cap $ds)" --concurrency 4 --out "$raw"
  mkdir -p "$out"
  cp "$raw/runs.jsonl" "$out/runs.jsonl"
  cp "bench/samples/${ds}_confirm_gold.jsonl" "$out/gold.jsonl"
  "$PY" -m bench.scorer --runs "$out/runs.jsonl" --gold "$out/gold.jsonl" --out "$out" > /dev/null
  echo "== $ds: control plane (Rumor Mill replayed, Agents SDK live; cap \$$(sdk_cap $ds))"
  "$PY" -m bench.control_eval --dataset "$ds" --claims "bench/samples/${ds}_confirm_claims.jsonl" \
    --gold "bench/samples/${ds}_confirm_gold.jsonl" --replay "$out/runs.jsonl" --llm openai \
    --budget-usd "$(sdk_cap $ds)" --out "$out" > /dev/null
done

echo "== pre-registered test"
"$PY" -m bench.trust_test --control bench/results/confirm/fever bench/results/confirm/averitec --out bench/results/confirm
