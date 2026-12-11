# Reflection: Nicole Pi

**Question: Which human correction most changed the system, and how did the harness preserve it?**

## The Main Correction: Verify Assumptions, Not Just Actions

The most consequential correction I made was asking the agent to verify an assumption it had already accepted as true. **Rather than trusting that a procedure had been followed, I pushed the agent to verify that the procedure had actually achieved its intended purpose.** This changed both how we conducted our experiments and how we maintained the system.

### What Happened

The night before our demo, the agent reported that our pre-registered trust-signal experiment (`plan/6`) had been completed and pushed. I asked a simple question:

> "Did you pull? Some things were recently pushed."

The agent had pulled before every push, so the immediate answer was yes. However, inspecting what had actually been pulled revealed that the `git pull --rebase` used to publish our pre-registration had also incorporated a teammate's commit seconds before the paid experimental batch began.

The commit introduced API-key redaction, but its regular expression lacked a word boundary. As a result, portions of legitimate source URLs were incorrectly identified as API keys. For example, `.../face-mask-co2/` became `face-ma[redacted key]`. This occurred 28 times across our AVeriTeC runs.

My question exposed two problems:

- **Experimental integrity:** Our pre-registration stated that the system was frozen at the `plan/5` implementation, but the experiment had actually run on modified code. We investigated the consequences and confirmed that the models' inputs, verdicts, citations, and gate checks were unaffected. Only the stored event logs had been corrupted, so the null result remained valid. However, we could not have established this without investigating the deviation.
- **System reliability:** Our application's graph and timeline replay the stored event logs. Without this correction, legitimate source URLs containing strings such as `mask-`, `risk-`, or `task-` could have appeared as redacted API keys during our live demonstration.

### Why This Was the Most Important Correction

Our experimental process appeared rigorous on paper: we had pre-registrations, frozen data splits, and reproducible result tables. However, "frozen" was a statement in a Markdown file, not a condition that our pipeline verified.

The agent had correctly executed the Git commands but failed to recognize that their execution could violate the assumptions underlying our experiment. It had verified its actions without verifying their consequences.

**The correction was not simply to fix the redaction bug or to be more careful when pulling code. It was to make critical assumptions explicit, verifiable, and reproducible.**

This distinction fundamentally changed how I approached human oversight. Rather than asking only whether the agent had completed a task, I began questioning whether the conditions under which it completed that task were consistent with our intentions.

### How the Harness Preserves the Correction

We translated this correction into four concrete changes:

| Safeguard | Implementation |
|---|---|
| **Regression testing** | `tests/test_redact_keys.py::test_words_ending_in_sk_are_not_keys` tests the exact URLs that were incorrectly redacted, alongside legitimate API-key formats. The corrected pattern requires a key to begin at a token boundary. |
| **Accountability for experimental deviations** | `plan/6` contains a dated section titled "Deviation, recorded after the results," documenting which code actually ran, what changed, and why the experimental conclusion remains valid. |
| **Explicit code versioning** | Subsequent pre-registrations identify the exact commit at which the system is frozen. For `plan/7`, this was `98b1aee`. We also verified that the pull preceding the experimental run introduced no additional changes. |
| **Consistency between experiments and deployment** | We switched the demo from B3 to B4, the configuration associated with our statistically significant result. The application now reads `RUMOR_MILL_CONFIG` and records the prompt version each run actually uses, with behavior covered by `test_app_config_comes_from_the_environment`. |

The harness preserves the correction beyond the original interaction. Instead of relying on the agent or future developers to remember what went wrong, we incorporated the lesson into our regression tests, experimental documentation, version tracking, and application configuration.

## A Second Application: Questioning What the Agent Optimizes For

The same principle shaped our experimental methodology when I asked the agent how we could obtain more convincing results.

The agent recommended investigating the trust signal: whether the control plane's automatic acceptance mechanism could distinguish correct answers from incorrect ones. It recommended this hypothesis because it appeared most likely to produce a statistically significant result.

I instead chose to investigate whether Rumor Mill outperformed a single agent. Although this was the harder hypothesis to establish, it was the fundamental question our project had been built to answer.

The agent subsequently evaluated six approaches on the 100 claims we had already collected: four voting rules, deferring to the SDK worker on disagreements, and a refutation audit. None outperformed the standalone Rumor Mill worker; the best approach merely matched its accuracy of 61 out of 100 claims.

This exploratory analysis suggested that our workers' reliance on the same underlying model resulted in correlated errors, while other errors stemmed from differences in dataset labeling conventions.

We subsequently conducted two experiments:

| Experiment | Research Question | Result |
|---|---|---|
| `plan/6` | Does the trust signal distinguish correct from incorrect answers? | Null result |
| `plan/7` | Does Rumor Mill outperform a single SDK agent? | p = 0.0008 |
| `plan/7` | Does Rumor Mill outperform a same-model baseline? | p = 0.043 |

The larger `plan/7` experiment involved 350 claims and was funded using my own API key.

Had I accepted the agent's initial recommendation, we might have exhausted our experimental budget investigating the trust signal without adequately testing the central claim of our project.

The agent was optimizing for the likelihood of statistical significance, whereas I was prioritizing the substantive importance of the research question. Once again, the human correction involved questioning an assumption underlying the agent's work rather than correcting its execution.

### How the Harness Preserves This Correction

- The "What we tried first" section of `plan/6` documents all six unsuccessful exploratory approaches and their scores, committed before the confirmatory experiment.
- The complete rule search is committed under `bench/rule_search/`, including its implementation, recorded outputs, and instructions for reproducing the results.
- The README explicitly distinguishes exploratory analysis on previously observed claims from confirmatory testing.
- Both the null result from `plan/6` and the statistically significant results from `plan/7` are reported.

Preserving our unsuccessful experiments was particularly important. The null result made the significant result more credible because it demonstrated that we were willing to report findings regardless of whether they supported our hypotheses.

## What I Would Do Differently

I would establish automated checks for critical experimental assumptions from the beginning, particularly around code versions and system configurations. I would also conduct a statistical power analysis before running our first benchmark. Many of our initial experiments involved only 20–50 claims, leaving us with approximately a week of directionally promising but statistically inconclusive results.

## Final Reflection

The most valuable human intervention throughout this project was not correcting individual outputs, but challenging the assumptions that produced them. An agent can successfully follow instructions, execute commands, and optimize an objective without recognizing that its actions no longer serve the original intention.

The harness is what makes these human interventions durable. By translating corrections into regression tests, explicit version tracking, reproducible experiments, and transparent documentation, we ensure that the lessons from one interaction continue to inform subsequent runs.

**The measure of a successful human correction is not simply whether the agent fixes its mistake, but whether the system is better equipped to prevent, detect, or account for that mistake in the future.**
