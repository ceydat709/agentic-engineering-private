# Reflection: Nicole Pi

## Which human correction most changed the system?

One of my responsibilities in this project was designing experiments to evaluate Rumor Mill and ensuring that our results supported the claims we made about the system. Since much of the implementation and evaluation was conducted using coding agents, a significant part of my role involved questioning the assumptions underlying their work.

The day before our planned Google demo, the agent reported that our pre-registered trust-signal experiment (`plan/6`) had been completed and pushed. Knowing that other team members had recently made changes to the repository, I asked whether the agent had pulled the latest commits. Although the agent had pulled before every push, I wanted to verify what changes had actually been incorporated.

Upon inspection, we discovered that the `git pull --rebase` used to publish our pre-registration had incorporated a teammate's commit seconds before the experimental batch began. The commit introduced API-key redaction, but its regular expression lacked a word boundary, causing portions of legitimate source URLs to be incorrectly redacted. For example, `.../face-mask-co2/` became `face-ma[redacted key]`. This occurred 28 times across our AVeriTeC runs.

This discovery had two implications. First, our pre-registration explicitly stated that the system was frozen at the `plan/5` implementation, meaning that the experiment had unintentionally violated its own protocol. Second, because our application's graph and timeline replay the stored event logs, the corrupted URLs would have been visible during our live demonstration.

We investigated whether the deviation affected our experimental conclusions and confirmed that the models' inputs, verdicts, citations, and gate checks remained unchanged. Only the stored event logs were affected, so the null result remained valid. However, without questioning the agent's initial response, we would have neither identified the deviation nor established that our results were still trustworthy.

The significance of this correction extended beyond fixing the redaction bug. Although our evaluation process included pre-registrations, frozen data splits, and reproducible results tables, the assumption that our implementation was frozen existed only in our documentation. The agent had correctly followed its Git workflow without recognizing that doing so could violate the experimental protocol.

## How did the harness preserve it?

We incorporated a regression test into `tests/test_redact_keys.py`, specifically `test_words_ending_in_sk_are_not_keys`, using the exact URLs that had been incorrectly redacted alongside legitimate API-key formats. The corrected regular expression requires keys to begin at a token boundary, preventing ordinary URLs from being incorrectly identified as credentials.

We also added a dated section to `plan/6`, titled "Deviation, recorded after the results," documenting the code that actually ran, the unintended modification, and why the experimental conclusion remained valid. Subsequent pre-registrations became more explicit about version control. For `plan/7`, we recorded the exact commit (`98b1aee`) at which the implementation was frozen and verified that the pull preceding the experiment introduced no additional changes.

We applied the same principle to our demonstration by switching from configuration B3 to B4, the configuration associated with our statistically significant results. The application now reads `RUMOR_MILL_CONFIG` and records the prompt version used in each run. This behavior is covered by `test_app_config_comes_from_the_environment`, helping ensure consistency between the system we evaluate and the system we demonstrate.

This emphasis on verification also influenced our experimental methodology. When I asked the agent how we could obtain stronger results, it recommended evaluating the trust signal because it appeared most likely to produce statistical significance. I instead prioritized determining whether Rumor Mill outperformed a single agent, as this was the central research question of our project. After six exploratory approaches failed to demonstrate an improvement on our existing 100 claims, we eventually conducted a larger, pre-registered experiment involving 350 claims. Rumor Mill significantly outperformed both the single SDK agent (*p* = 0.0008) and the same-model baseline (*p* = 0.043).

Both the unsuccessful exploratory approaches and the null result from `plan/6` are preserved in our repository alongside the significant results from `plan/7`. The exploratory analysis is also independently reproducible through `bench/rule_search/`.

The biggest lesson I took away from this experience was the distinction between following a procedure and verifying that the procedure achieves its intended purpose. Coding agents can execute instructions correctly without recognizing when their actions conflict with broader experimental objectives. If I were to repeat this project, I would establish explicit checks for experimental assumptions and conduct statistical power analyses before running our initial benchmarks. Ultimately, one of my most valuable contributions was questioning assumptions that the agent had already accepted and translating those corrections into durable safeguards within the harness.
