#!/usr/bin/env bash
# Final benchmark of the improvement round: B0, B3 and B4 on the frozen test split
# (50 FEVER + 50 AVeriTeC claims that were never used for tuning).
#
# Whoever runs this needs: the FEVER index (data/fever/fever.sqlite, or RUMOR_MILL_FEVER_DB),
# backend/.venv set up (cd backend && uv sync --all-extras), and the OpenAI key loaded
# in this shell without echoing it:
#     read -rs "OPENAI_API_KEY?OpenAI key: " && export OPENAI_API_KEY      (zsh)
# Then, from final-project/rumor-mill:
#     bash bench/run_final.sh
#
# It runs the tests, downloads the AVeriTeC knowledge store for the test claims (~1.2 GB),
# runs both datasets with spending caps, scores, analyses, and zips the raw event logs.
# Safe to rerun: the harness skips finished runs and keeps counting earlier spend.
#
# Free rehearsal first (fake model and fake search, no key, no index, writes to a scratch folder):
#     DRY_RUN=1 bash bench/run_final.sh
# Please don't open or share results until it finishes; then send the zip and push.
set -euo pipefail
cd "$(dirname "$0")/.."

PY=backend/.venv/bin/python
FEVER_CAP=${FEVER_CAP_USD:-4}        # expected ~$2.5 (150 runs)
AVERITEC_CAP=${AVERITEC_CAP_USD:-7}  # expected ~$4.5 (150 runs)
CONCURRENCY=${CONCURRENCY:-4}
CONFIGS=(B0 B3 B4)
if [[ ${DRY_RUN:-0} == 1 ]]; then
  echo "DRY RUN: fake model, fake retrieval, results in bench/runs/dry/ (nothing to commit)"
  LLM=fake; FEVER_RETRIEVAL=fake; AVERITEC_RETRIEVAL=fake; RAW=bench/runs/dry/raw; RESULTS=bench/runs/dry/results
else
  LLM=openai; FEVER_RETRIEVAL=fever; AVERITEC_RETRIEVAL=averitec; RAW=bench/runs/raw/test; RESULTS=bench/results/test
fi
export RUMOR_MILL_PRICE_INPUT_PER_MTOK=${RUMOR_MILL_PRICE_INPUT_PER_MTOK:-0.20}   # gpt-5.6-luna, Nov 2026
export RUMOR_MILL_PRICE_OUTPUT_PER_MTOK=${RUMOR_MILL_PRICE_OUTPUT_PER_MTOK:-1.20}

for f in bench/samples/fever_test_claims.jsonl bench/samples/averitec_test_claims.jsonl; do
  [[ -f $f ]] || { echo "missing $f: pull main first"; exit 1; }
done
if [[ $LLM == openai ]]; then
  : "${OPENAI_API_KEY:?Load the key first (see the top of this script). It is never written to a file.}"
  [[ -f ${RUMOR_MILL_FEVER_DB:-data/fever/fever.sqlite} ]] || { echo "FEVER index not found (README: Benchmark > Data)"; exit 1; }
fi

echo "== 1/6 tests (no API calls)"
(cd backend && .venv/bin/pytest -q)

echo "== 2/6 AVeriTeC knowledge store for the test claims"
if [[ $LLM == openai ]]; then
  $PY -m bench.fetch_averitec_store --claims bench/samples/averitec_test_claims.jsonl
else
  $PY -m bench.fetch_averitec_store --claims bench/samples/averitec_test_claims.jsonl --dry-run
fi

echo "== 3/6 FEVER: ${CONFIGS[*]} on 50 claims (cap \$$FEVER_CAP)"
$PY -m bench.harness --claims bench/samples/fever_test_claims.jsonl --configs "${CONFIGS[@]}" --split test \
  --retrieval "$FEVER_RETRIEVAL" --llm "$LLM" --cap-usd "$FEVER_CAP" --concurrency "$CONCURRENCY" --out "$RAW/fever"

echo "== 4/6 AVeriTeC: ${CONFIGS[*]} on 50 claims (cap \$$AVERITEC_CAP)"
$PY -m bench.harness --claims bench/samples/averitec_test_claims.jsonl --configs "${CONFIGS[@]}" --split test \
  --retrieval "$AVERITEC_RETRIEVAL" --llm "$LLM" --cap-usd "$AVERITEC_CAP" --concurrency "$CONCURRENCY" --out "$RAW/averitec"

echo "== 5/6 score and analyse"
mkdir -p "$RESULTS"
cat "$RAW/fever/runs.jsonl" "$RAW/averitec/runs.jsonl" > "$RESULTS/runs.jsonl"
cat bench/samples/fever_test_gold.jsonl bench/samples/averitec_test_gold.jsonl > "$RESULTS/gold.jsonl"
$PY -m bench.scorer --runs "$RESULTS/runs.jsonl" --gold "$RESULTS/gold.jsonl" --out "$RESULTS" > /dev/null
$PY -m bench.analyze --runs "$RESULTS/runs.jsonl" --gold "$RESULTS/gold.jsonl" --out "$RESULTS/analysis.md" > /dev/null

if [[ $LLM != openai ]]; then
  echo; echo "Dry run OK: pipeline works end to end. Results (fake) in $RESULTS/results.md"; exit 0
fi

echo "== 6/6 raw event logs"
ZIP="$HOME/Desktop/test_runs.zip"
cp "$RAW/fever/runs.sqlite" /tmp/test_fever.sqlite && cp "$RAW/averitec/runs.sqlite" /tmp/test_averitec.sqlite
(cd /tmp && rm -f "$ZIP" && zip "$ZIP" test_fever.sqlite test_averitec.sqlite > /dev/null)

echo
echo "Done. Spend per dataset is in $RAW/*/summary.json."
echo "Send $ZIP to Ceyda, then commit the results:"
echo "  git add bench/results/test && git commit -m 'Final test benchmark: B0, B3, B4' && git pull --rebase && git push"
