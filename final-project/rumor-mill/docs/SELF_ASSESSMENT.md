# Self-assessment

## What did we learn?

We started with the idea that having agents search independently and challenge each other's evidence would improve fact-checking. On 350 fresh FEVER claims, Rumour Mill got 268 right (77%), compared with 255 (73%) for a single agent using the same model. That was a gain of 13 correct answers at about 3.5 times the cost per claim. The result gave us a reason to keep exploring multi-agent designs, and it also made us ask when the extra work is worth it. In a smaller test on GPT-5.4 nano, the single agent performed better. We learned to test the architecture and the model together before assuming a gain will carry over.

## What worked, and what didn't?

We're proud that we set the scoring rules before the larger experiment and built an interface where people can inspect the evidence behind a verdict. During projector testing, Jenna found that fitting a dense evidence graph on screen made the labels too small to read. She changed the fit behavior so viewers could read the passages at full size and pan through the graph. That made a research limitation feel concrete. If people need to judge whether the evidence supports a verdict, they first need to be able to read it.

Our red-team checks showed that the citation validator caught fabricated quotes. The harder problem was deciding what an accurate quote actually proves. On AVeriTeC, B4 marked 6 of 13 claims labeled *Not Enough Evidence* as *Refuted*. B4 removed some problematic adjudicator overrides, but B3 and B4 each got 61 of 100 claims right across the two test sets. We'd use Rumour Mill to find and inspect evidence, with extra scrutiny when a verdict depends on evidence the agents couldn't find or when the sources address only part of the claim.

## What would we improve next?

With another month, we'd start by having human reviewers sample auto-accepted verdicts and check whether the citations support the claim's exact wording, time period, and scope. We'd use those judgments to test a check for whether each passage supports the verdict, then measure which cases it catches and which it escalates unnecessarily. We'd also compare agents from different model families on the same held-out claims and run a larger nano study. Before relying on the system in real-world use, we'd add sign-in and per-user spending limits and keep a human review path for uncertain or consequential claims.
