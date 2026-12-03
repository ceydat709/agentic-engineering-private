# Reflection: Nicole Pi

**Question:** which human correction most changed the system, and how did the harness preserve it?

## The correction

The night before the demo, the agent had just reported our pre-registered trust-signal test (plan/6) as
finished and pushed. I asked one question: "did you pull? Some things were recently pushed."

The agent had pulled before every push, so the answer looked like "yes". But checking what came in showed
that the `git pull --rebase` publishing the pre-registration had also brought in a teammate's commit,
seconds before the paid batch started. That commit added API-key redaction, and its pattern had no word
boundary. It rewrote ordinary URLs in our stored event logs: `.../face-mask-co2/` became
`face-ma[redacted key]`, 28 times in the AVeriTeC runs. Two problems came out of one question:

1. **The experiment had broken its own promise.** plan/6 said the system was frozen at the plan/5 code,
   and it wasn't. We had to work out whether the result could still be trusted: the models' inputs, the
   verdicts, the citations and the gate checks were unaffected (only the stored log was mangled), so the
   null result stood. But we only knew that because we checked.
2. **The demo would have shown the bug.** The app's graph and timeline replay that event log, so any
   source URL with "mask-", "risk-" or "task-" in it would have appeared on the projector as a
   redacted key.

What changed my thinking: our process was rigorous on paper (pre-registration, frozen splits, regenerated
tables), but "frozen" was a sentence in a markdown file, not something the pipeline checked. The
correction wasn't "be more careful"; it was "verify the assumption the agent was confident about".

## How the harness preserves it

- **Regression test with the real URLs** (`tests/test_redact_keys.py::test_words_ending_in_sk_are_not_keys`):
  the exact strings that were mangled, plus real key shapes that must still be masked. The pattern now
  requires a key to start a token.
- **Deviations are recorded, not hidden:** plan/6 has a dated "Deviation, recorded after the results"
  section saying what code the batch actually ran on and why the result still holds. Pre-registrations
  after this (plan/7) name the exact commit the system is frozen at (`98b1aee`), and we checked that the
  pull before the run brought in nothing new.
- **The demo runs the tested system:** the same habit led to switching the demo from B3 to B4, the
  configuration our significant result (plan/7) is about. The app now reads `RUMOR_MILL_CONFIG` and
  records the prompt version a run really used (`test_app_config_comes_from_the_environment`).

## A second correction: choosing the harder question

When I asked the agent to make our results convincing and significant, it asked which result to aim for
and recommended the "trust signal" (does the control plane's auto-accept separate right answers from wrong
ones?), because that effect was the largest and the most likely to come out significant. I chose "beats
one agent" instead: the question the project was built to answer.

The agent's first answer to that question was a search, not a run. Before spending anything, it tried six
ways for the control plane to beat the Rumor Mill worker alone without a person, on the 100 test claims we
already had: four voting rules over our workers, "take the SDK worker's answer on disagreements", and a
refutation audit (a model call re-reading the quotes behind every *refuted* verdict). None did; the best
tied (61 / 100). That told us something we hadn't understood: every worker shares one model, so their
errors coincide, and the rest of the errors come from how the datasets define their labels. No rule over
these workers could fix that. So we tested the trust signal after all (plan/6), and it came back null.

What the correction changed was the order of evidence. The question I picked was the right one, but the
data we had could not answer it; that is what sent us to a test sized for it (plan/7, 350 claims), which
answered it: Rumor Mill beats the single SDK agent, p = 0.0008. Had I taken the recommendation, we would
have spent the budget on the trust signal alone, which came back null, and never put the project's own
claim to a real test.

**How the harness preserves it:**
- The negative result is in the pre-registration, not in a chat: plan/6 "What we tried first" lists all
  six rules with their scores, committed before the confirmation ran.
- The search itself is committed and rerunnable: `bench/rule_search/` (`table.py`, `rules.py`, `feat.py`,
  `audit.py` and its recorded output), with a README saying it ran on already-seen claims and is
  exploratory. Rerunning `rules.py` reproduces the plan/6 table.

## What else I'd keep

- **Asking "do we have strong results?" instead of accepting "results".** After the FEVER runs, nothing
  we had was significant. Rather than reframe numbers until they looked good, we ran one pre-registered
  test that came back null (plan/6) and one powered test, paid for with my own key, that came back
  significant (plan/7: Rumor Mill beats a single agent, p = 0.0008; beats the same-model baseline,
  p = 0.043). Both are reported. The null result made the significant one believable.
- **What I'd do differently:** decide the sample size before the first benchmark, not after. Every test
  we ran at 20–50 claims was too small to show anything, which cost a week of results that "leaned the
  right way" and could not say more.
