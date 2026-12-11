#!/usr/bin/env bash
# pass@5 on two models: Rumor Mill (B4) and the single agent (B0), 5 runs each on the first 20 FEVER
# test claims. The primary model reuses its 3 recorded runs, so only repeats 4 and 5 are new.
# Expected new spend ~$4; the caps below are the most each model's folder can reach (the primary's
# cap includes ~$1.75 already spent on its recorded runs). Resumable: finished runs are skipped.
#     bash bench/run_pass5.sh            # both models
#     DRY=1 bash bench/run_pass5.sh      # fake models, no key, no spend; writes to bench/runs/dry/
#     MODEL2=gpt-5.4-mini PRICE2_IN=0.75 PRICE2_OUT=4.50 CAP2=13 bash bench/run_pass5.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-backend/.venv/bin/python}
MODEL1=gpt-5.6-luna; PRICE1_IN=0.20; PRICE1_OUT=1.20; CAP1=${CAP1:-4}
MODEL2=${MODEL2:-gpt-5.4-nano}; PRICE2_IN=${PRICE2_IN:-0.20}; PRICE2_OUT=${PRICE2_OUT:-1.25}; CAP2=${CAP2:-5}
[[ $MODEL2 == gpt-5.4-nano || $PRICE2_IN != 0.20 ]] || { echo "Set PRICE2_IN, PRICE2_OUT and CAP2 for $MODEL2"; exit 1; }
N=20; CONCURRENCY=${CONCURRENCY:-8}
if [[ -n ${DRY:-} ]]; then
  raw=bench/runs/dry/pass5; out=bench/runs/dry/pass5-results; llm=fake; retrieval=fake; rm -rf "$raw" "$out"
else
  raw=bench/runs/raw/pass5; out=bench/results/pass5; llm=openai; retrieval=fever
  : "${OPENAI_API_KEY:?Load the key first: read -rs \"OPENAI_API_KEY?OpenAI key: \" && export OPENAI_API_KEY}"
  [[ -f ${RUMOR_MILL_FEVER_DB:-data/fever/fever.sqlite} ]] || { echo "FEVER index not found"; exit 1; }
  # Free check that the key can use both models, before any spend.
  "$PY" -c 'import sys, openai
c = openai.OpenAI()
for m in sys.argv[1:]: c.models.retrieve(m); print("key can use", m)' "$MODEL1" "$MODEL2"
fi
mkdir -p "$raw" "$out"
head -n $N bench/samples/fever_test_claims.jsonl > "$raw/claims.jsonl"
"$PY" - "$raw" "$out" "$MODEL1" <<'PYEOF'
import json, pathlib, sys
raw, out, model = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
load = lambda p: [json.loads(l) for l in open(p) if l.strip()]
ids = {c["claim_id"] for c in load(raw / "claims.jsonl")}
gold = [l for l in open("bench/samples/fever_test_gold.jsonl") if json.loads(l)["claim_id"] in ids]
(out / "gold.jsonl").write_text("".join(gold))
seed = raw / model / "runs.jsonl"
if not seed.exists():
    rows = {}
    for path, config in (("bench/results/control/fever/reliability/b4_runs.jsonl", "B4"), ("bench/results/test/fever/b0x3_runs.jsonl", "B0")):
        for r in load(path):
            if r["claim_id"] in ids and r["config_id"] == config and r["model"] == model and r["repeat"] <= 3:
                rows[r["key"], r["attempt"]] = r
    seed.parent.mkdir(parents=True, exist_ok=True)
    seed.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows.values()))
PYEOF
old=bench/runs/raw/test
run() {  # model price-in price-out cap
  echo "== $1: B4 and B0, 5 runs of $N claims (cap \$$4)"
  "$PY" -m bench.harness --claims "$raw/claims.jsonl" --configs B4 B0 --repeats 5 --split test --retrieval $retrieval \
    --llm $llm --model "$1" --price-in "$2" --price-out "$3" --cap-usd "$4" --concurrency "$CONCURRENCY" --out "$raw/$1"
  mkdir -p "$out/$1"
  cp "$raw/$1/runs.jsonl" "$out/$1/runs.jsonl"
  "$PY" -m bench.export_logs --runs "$out/$1/runs.jsonl" --out "$out/$1/events.jsonl.gz" \
    --db "$raw/$1/runs.sqlite" $old/fever-b4x3/runs.sqlite $old/fever-b0x3/runs.sqlite $old/fever/runs.sqlite
}
run "$MODEL1" $PRICE1_IN $PRICE1_OUT "$CAP1"
run "$MODEL2" "$PRICE2_IN" "$PRICE2_OUT" "$CAP2"
"$PY" -m bench.pass_at_k --dir "$out"
