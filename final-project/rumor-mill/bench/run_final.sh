#!/usr/bin/env bash
# Final benchmark of the improvement round: B0, B3 and B4 on the frozen test split
# (50 FEVER + 50 AVeriTeC claims that were never used for tuning).
#
# Whoever runs this needs: the FEVER index (data/fever/fever.sqlite, or RUMOR_MILL_FEVER_DB),
# backend/.venv set up (cd backend && uv sync --all-extras), and the OpenAI key loaded
# in this shell without echoing it:
#     read -rs "OPENAI_API_KEY?OpenAI key: " && export OPENAI_API_KEY      (zsh)
# Then, from final-project/rumor-mill:
#     bash bench/run_final.sh                      # both datasets
#     DATASETS=averitec bash bench/run_final.sh    # one dataset (e.g. FEVER on the machine with its index)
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

PY=${PY:-backend/.venv/bin/python}
PY="$(cd "$(dirname "$PY")" && pwd)/$(basename "$PY")"  # absolute, so it works from backend/ too
DATASETS=${DATASETS:-"fever averitec"}
CONCURRENCY=${CONCURRENCY:-4}
CONFIGS=(B0 B3 B4)
cap_for() {  # expected spend ~$2.5 FEVER / ~$4.5 AVeriTeC (150 runs each); plain function: macOS ships bash 3.2
  if [[ $1 == fever ]]; then echo "${FEVER_CAP_USD:-4}"; else echo "${AVERITEC_CAP_USD:-7}"; fi
}
export RUMOR_MILL_PRICE_INPUT_PER_MTOK=${RUMOR_MILL_PRICE_INPUT_PER_MTOK:-0.20}   # gpt-5.6-luna, Nov 2026
export RUMOR_MILL_PRICE_OUTPUT_PER_MTOK=${RUMOR_MILL_PRICE_OUTPUT_PER_MTOK:-1.20}

if [[ ${DRY_RUN:-0} == 1 ]]; then
  echo "DRY RUN: fake model, fake retrieval, results in bench/runs/dry/ (nothing to commit)"
  LLM=fake; RAW=bench/runs/dry/raw; RESULTS=bench/runs/dry/results
else
  LLM=openai; RAW=bench/runs/raw/test; RESULTS=bench/results/test
  : "${OPENAI_API_KEY:?Load the key first (see the top of this script). It is never written to a file.}"
fi
for ds in $DATASETS; do
  [[ $ds == fever || $ds == averitec ]] || { echo "unknown dataset $ds"; exit 1; }
  [[ -f bench/samples/${ds}_test_claims.jsonl ]] || { echo "missing ${ds} test split: pull main first"; exit 1; }
done
if [[ $LLM == openai && " $DATASETS " == *" fever "* ]]; then
  [[ -f ${RUMOR_MILL_FEVER_DB:-data/fever/fever.sqlite} ]] || { echo "FEVER index not found (README: Benchmark > Data)"; exit 1; }
fi

echo "== tests (no API calls)"
(cd backend && "$PY" -m pytest -q)

for ds in $DATASETS; do
  retrieval=$ds; [[ $LLM == fake ]] && retrieval=fake
  if [[ $ds == averitec ]]; then
    echo "== AVeriTeC knowledge store for the test claims"
    if [[ $LLM == openai ]]; then
      $PY -m bench.fetch_averitec_store --claims bench/samples/averitec_test_claims.jsonl
    else
      $PY -m bench.fetch_averitec_store --claims bench/samples/averitec_test_claims.jsonl --dry-run || echo "(store check skipped: no network)"
    fi
  fi
  cap=$(cap_for "$ds")
  echo "== $ds: ${CONFIGS[*]} on 50 claims (cap \$$cap)"
  $PY -m bench.harness --claims "bench/samples/${ds}_test_claims.jsonl" --configs "${CONFIGS[@]}" --split test \
    --retrieval "$retrieval" --llm "$LLM" --cap-usd "$cap" --concurrency "$CONCURRENCY" --out "$RAW/$ds"

  echo "== $ds: score and analyse"
  out="$RESULTS/$ds"; mkdir -p "$out"
  cp "$RAW/$ds/runs.jsonl" "$out/runs.jsonl"
  cp "bench/samples/${ds}_test_gold.jsonl" "$out/gold.jsonl"
  $PY -m bench.scorer --runs "$out/runs.jsonl" --gold "$out/gold.jsonl" --out "$out" > /dev/null
  $PY -m bench.analyze --runs "$out/runs.jsonl" --gold "$out/gold.jsonl" --out "$out/analysis.md" > /dev/null

  if [[ $LLM == openai ]]; then
    zip_path="$HOME/Desktop/test_runs_${ds}.zip"
    cp "$RAW/$ds/runs.sqlite" "/tmp/test_${ds}.sqlite"
    (cd /tmp && rm -f "$zip_path" && zip "$zip_path" "test_${ds}.sqlite" > /dev/null)
    echo "   raw event log: $zip_path"
  fi
done

if [[ $LLM != openai ]]; then
  echo; echo "Dry run OK: pipeline works end to end. Results (fake) in $RESULTS/"; exit 0
fi
echo
echo "Done. Spend per dataset is in $RAW/*/summary.json."
echo "Send the zip(s) on your Desktop to Ceyda, then commit the results:"
echo "  git add bench/results/test && git commit -m 'Final test benchmark ($DATASETS): B0, B3, B4' && git pull --rebase && git push"
