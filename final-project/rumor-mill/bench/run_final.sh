#!/usr/bin/env bash
# Final benchmark of the improvement round on the frozen test split (50 FEVER + 50 AVeriTeC
# claims never used for tuning): B0, B3, B4 on both datasets, B5 on AVeriTeC, and the B0x3
# voting baseline (B0 run 3 times per claim) on both. Rules fixed in plan/4 before results.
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
# Plain functions, not associative arrays: macOS ships bash 3.2.
configs_for() {  # B5 only on AVeriTeC (budget)
  if [[ $1 == fever ]]; then echo "${FEVER_CONFIGS:-B0 B3 B4}"; else echo "${AVERITEC_CONFIGS:-B0 B3 B4 B5}"; fi
}
cap_for() {  # caps count earlier spend in the same folder. Expected: FEVER ~$2.5, AVeriTeC ~$4.3 + B5 ~$2.8
  if [[ $1 == fever ]]; then echo "${FEVER_CAP_USD:-4}"; else echo "${AVERITEC_CAP_USD:-9}"; fi
}
vote_cap_for() {  # B0x3: 150 more B0 runs. Expected: FEVER ~$0.9, AVeriTeC ~$1.8
  if [[ $1 == fever ]]; then echo "${FEVER_VOTE_CAP_USD:-2}"; else echo "${AVERITEC_VOTE_CAP_USD:-3}"; fi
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
      "$PY" -m bench.fetch_averitec_store --claims bench/samples/averitec_test_claims.jsonl
    else
      "$PY" -m bench.fetch_averitec_store --claims bench/samples/averitec_test_claims.jsonl --dry-run || echo "(store check skipped: no network)"
    fi
  fi
  cap=$(cap_for "$ds"); configs=$(configs_for "$ds")
  echo "== $ds: $configs on 50 claims (cap \$$cap)"
  # shellcheck disable=SC2086  # configs is a word list on purpose
  "$PY" -m bench.harness --claims "bench/samples/${ds}_test_claims.jsonl" --configs $configs --split test \
    --retrieval "$retrieval" --llm "$LLM" --cap-usd "$cap" --concurrency "$CONCURRENCY" --out "$RAW/$ds"

  vcap=$(vote_cap_for "$ds")
  echo "== $ds: B0x3 voting baseline, B0 three times per claim (cap \$$vcap)"
  "$PY" -m bench.harness --claims "bench/samples/${ds}_test_claims.jsonl" --configs B0 --repeats 3 --split test \
    --retrieval "$retrieval" --llm "$LLM" --cap-usd "$vcap" --concurrency "$CONCURRENCY" --out "$RAW/${ds}-b0x3"

  echo "== $ds: score and analyse"
  out="$RESULTS/$ds"; mkdir -p "$out"
  cp "$RAW/$ds/runs.jsonl" "$out/runs.jsonl"
  cp "$RAW/${ds}-b0x3/runs.jsonl" "$out/b0x3_runs.jsonl"
  cp "bench/samples/${ds}_test_gold.jsonl" "$out/gold.jsonl"
  "$PY" -m bench.scorer --runs "$out/runs.jsonl" --gold "$out/gold.jsonl" --out "$out" > /dev/null
  "$PY" -m bench.analyze --runs "$out/runs.jsonl" --gold "$out/gold.jsonl" --vote-runs "$out/b0x3_runs.jsonl" \
    --out "$out/analysis.md" > /dev/null

  if [[ $LLM == openai ]]; then
    zip_path="$HOME/Desktop/test_runs_${ds}.zip"
    cp "$RAW/$ds/runs.sqlite" "/tmp/test_${ds}.sqlite"
    (cd /tmp && rm -f "$zip_path" && zip "$zip_path" "test_${ds}.sqlite" > /dev/null)
    echo "   raw event log: $zip_path"
  fi
done

if [[ -f $RESULTS/fever/runs.jsonl && -f $RESULTS/averitec/runs.jsonl ]]; then
  echo "== both datasets: pooled analysis"
  "$PY" -m bench.analyze --runs "$RESULTS/fever/runs.jsonl" "$RESULTS/averitec/runs.jsonl" \
    --gold "$RESULTS/fever/gold.jsonl" "$RESULTS/averitec/gold.jsonl" \
    --vote-runs "$RESULTS/fever/b0x3_runs.jsonl" "$RESULTS/averitec/b0x3_runs.jsonl" --pooled \
    --out "$RESULTS/analysis_pooled.md" > /dev/null
fi

if [[ $LLM != openai ]]; then
  echo; echo "Dry run OK: pipeline works end to end. Results (fake) in $RESULTS/"; exit 0
fi
echo
echo "Done. Spend per dataset is in $RAW/*/summary.json."
echo "Send the zip(s) on your Desktop to Ceyda, then commit the results:"
echo "  git add bench/results/test && git commit -m 'Final test benchmark ($DATASETS)' && git pull --rebase && git push"
