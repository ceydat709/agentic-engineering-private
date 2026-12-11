# Self-assessment

## What did we learn?

We started with the idea that having agents search independently and challenge each other's evidence would improve fact-checking. On 350 fresh FEVER claims, Rumour Mill got 268 right (77%), compared with 255 (73%) for a single agent using the same model. That was a gain of 13 correct answers at about 3.5 times the cost per claim. The result gave us a reason to keep exploring multi-agent designs, and it also made us ask when the extra work is worth it. In a smaller test on GPT-5.4 nano, the single agent performed better. We learned to test the architecture and the model together before assuming a gain will carry over.

## What worked, and what didn't?

Our evaluation process worked well. We set the scoring rules before the larger FEVER run, saved the run records, and compared both systems on the same claims. That made it possible to see how a scoring decision affected the result. The gain over the same-model single agent met our preregistered threshold. It was sensitive to how we scored the four runs that returned no verdict, which helped us understand how much confidence to put in that result.

The verification gate gave us a way to catch fabricated quotes and send disagreements for human review. The evidence graph and verdict inspector let a reviewer see the passages behind a decision. During projector testing, we found that fitting a dense graph on screen shrank the labels enough to make those passages hard to read. We adjusted the zoom so reviewers could read the evidence and pan through the graph.

B4 prevented the adjudicator overrides we saw in B3, and both versions got 61 of 100 claims right across the two test sets. The error analysis gave us a concrete target for the next iteration. On AVeriTeC, B4 called 6 of 13 *Not Enough Evidence* claims *Refuted*. Our citation check verifies that a quote appears in a retrieved source, so judging what the passage actually establishes is a separate step. The follow-up study also showed why that step matters even when workers agree. We came away with a clearer use for Rumour Mill: finding and organizing evidence so a reviewer can assess an accepted verdict against the underlying passages.

## What would we improve next?

With another month, we'd start by having human reviewers sample auto-accepted verdicts and check whether the citations support the claim's exact wording, time period, and scope. We'd use those judgments to test a check for whether each passage supports the verdict, then measure which cases it catches and which it escalates unnecessarily. We'd also compare agents from different model families on the same held-out claims and run a larger nano study. Before relying on the system in real-world use, we'd add sign-in and per-user spending limits and keep a human review path for uncertain or consequential claims.
