# Rule search (plan/6, exploratory)

Committed record of the search, on Dec 3, for a decision rule that would let the control plane beat the
Rumor Mill worker alone without a person. It ran on the 100 *test* claims, already seen, so nothing here
is a confirmed result; it is why plan/6 tested the trust signal instead. Outcome: no rule beat B4 alone.

Run from `final-project/rumor-mill`:

1. `backend/.venv/bin/python bench/rule_search/table.py /tmp/rows.json` builds one row per claim from the
   committed results (`bench/results/test/`, `bench/results/control/`).
2. `python3 bench/rule_search/rules.py /tmp/rows.json` scores six voting rules against B4 alone
   (the table in plan/6).
3. `backend/.venv/bin/python bench/rule_search/feat.py` checks whether simple features separate B4's
   right and wrong verdicts (they do not).
4. `audit.py` is the refutation audit: one `gpt-5.6-luna` call per recorded *refuted* verdict (42 calls,
   about $0.01; needs `OPENAI_API_KEY`). Its output from Dec 3 is `audit_test.jsonl`
   (2 claims gained, 2 lost). Model output varies, so a rerun may differ slightly.
