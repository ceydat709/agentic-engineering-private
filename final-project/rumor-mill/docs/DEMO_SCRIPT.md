# Rumor Mill: live demo script (two presenters)

About 10 minutes plus questions. **A = driver** (at the laptop, clicks and types). **B = narrator** (faces the
audience). The lines are a guide, not a script to read word for word. Stage directions are in *italics*;
button and tab names match the app exactly (redesigned Dec 3: header switch **Investigation | Two-worker
check**, a numbered guide above the graph).

Every number here comes from a committed result; sources are listed at the end.

---

## Before you go on (10 minutes ahead)

- [ ] Backend on B4 (command in `plan/1-core-nicole.md`, "Demo switched to B4"): `RUMOR_MILL_CONFIG=B4`,
      `RUMOR_MILL_DB=.../data/demo-b4.sqlite`, web search on, both keys loaded. Frontend at http://127.0.0.1:5173.
- [ ] **Past investigations…** lists (label first, then claim): *Refuted · Albert Einstein…*, *Supported ·
      Octopuses…* (twice; either works), *Conflicting evidence · Humans have five senses*, *Refuted · The Road
      to El Dorado…*, *Refuted · Twitter now putting warnings…*, and two Great Wall runs (*Conflicting
      evidence* is the standalone run; *Refuted* is the one from the two-worker check).
- [ ] **Two-worker check** shows two jobs: *The Great Wall…* **accepted** (Refuted) and *Octopuses have three
      hearts.* **needs review**. **Do not resolve the octopus review in rehearsal**: a decision can only be
      recorded once, and section 5 records it live.
- [ ] Hook numbers (section 1) and results table (section 6) on a slide or a card in B's hand.
- [ ] Fallback ready: **Sample run** plays a recorded investigation with no backend and no network.

---

## 1. The hook (B, 45 s)

**B:** Over the last few weeks our AI agents ran **more than 1,600 fact-checks** on 630 claims from two public
fact-checking benchmarks.

**B:** Along the way they tried to cite **265 pieces of evidence we couldn't verify**: a quote that wasn't
actually on the page, or a page that wouldn't open. **Not one of them made it into a verdict.**

**B:** And when we tested the question that matters, on **350 claims nobody had seen**, with the test written
down and committed *before* we ran it, our multi-agent system was right **77%** of the time. A single agent on
the same model: 73%. A single agent built on OpenAI's Agents SDK: 69%. Both gaps are statistically
significant.

**B:** This is **Rumor Mill**: AI agents that investigate a claim, argue about the evidence, and can't make up
a source. Let's run one live.

## 2. A live investigation (A drives, B narrates; about 2.5 min)

*A types into the claim box:* **Albert Einstein failed math in school.** *and clicks* **Investigate**.

**A:** This is running right now against the live web. Nothing is pre-recorded.

*While it runs (about a minute), A points at the* **Timeline** *tab on the right as entries appear.*

**B:** Two agents start independently. The **Research** agent looks for evidence the claim is true; the
**Skeptic** looks for reasons it's false. Every search they make shows up here.

*Quote cards appear on the left of the graph.*

**B:** Read the graph left to right, like the numbered guide above it. **(1) Quotes found**: each card is a
quote an agent pulled from a page, with the site it came from, grouped by whether it supports or refutes the
claim. **(2) The claim.** **(3) What the agents concluded**: each agent's first look, and the verdict. Before
any quote is allowed in, code checks that the exact text is on the page the agent actually opened. That's the
check that threw out those 265. *(To show the pages themselves as a column, tick* **sources** *under*
**Filters***.)*

**B:** If the two agents disagree, they debate, and an adjudicator writes the verdict.

*The verdict appears.*

**A:** Refuted. *(If the live verdict differs from rehearsal, say so plainly: "it's live, and this time it
said X", and walk through it from the report. Don't rerun it.)*

*A clicks the* **Verdict** *card: everything else fades, "cited" lines run to the quotes the verdict rests on
(each tagged* **In verdict***), and the* **Inspector** *tab opens with the verdict's reasoning.*

**B:** This is what the verdict actually rests on: these quotes and nothing else. And the reasoning is more
interesting than "no". Einstein *did* fail an exam: the 1895 entrance exam for the Zurich Polytechnic, overall.
But his math and physics were reported as excellent, and his school-leaving certificate has top marks in
algebra and geometry. The myth comes from mixing those up.

*A clicks* **Report***, scrolls to* **Citations***, and clicks* **Inspect passage** *on the grades quote.*

**B:** Every citation shows the exact quote and links to the page it came from. The report also says how
uncertain it is and what it's assuming, so you know how far to trust it.

## 3. Not everything is false (A drives; about 1.5 min)

*A opens* **Past investigations…** *and picks* **Supported · Octopuses have three hearts.**

**A:** We ran a few more earlier today so we don't wait on each one. This is the real run, replayed.

*Optional: A clicks* **Play** *at* **4×** *to show it build; then* **Report**.

**B:** Supported: two hearts for the gills, one for the rest of the body, from independent sources. It doesn't
just say "false" to everything.

*A picks* **Conflicting evidence · Humans have five senses.** *and opens* **Report**.

**B:** And this is the middle ground a yes-or-no fact-checker gets wrong either way: **Conflicting evidence**.
Five senses is the everyday list, but the same textbook lists more: balance, the sense of where your body is,
temperature, pain. True as a convention, misleading as science.

## 4. (Optional, 30 s) Does it overclaim?

*A picks* **Conflicting evidence · The Great Wall of China is visible…**

**B:** The famous myth. It didn't just call it false: astronauts Eugene Cernan and Ed Lu reported seeing parts
of it from low orbit, so it flagged a real, unresolved disagreement. On borderline claims like this the label
can change between runs (the two-worker check called it Refuted); that's why every report states its
uncertainty.

## 5. The safety layer (A drives; about 2 min)

*A clicks* **Two-worker check** *in the header.*

**B:** For anything going to real users, we don't trust one system. Each claim goes to **two different
workers**: Rumor Mill and a single agent built on OpenAI's Agents SDK. A code gate checks every quote both of
them cite. If they agree and every quote checks out, it's accepted. If not, a person decides. Up top: what it's
spent against its budget, and how many claims are waiting for a person.

*A selects* **The Great Wall…** *(accepted).*

**A:** Both said Refuted, every quote verified, so it was accepted automatically.

*A selects* **Octopuses have three hearts.** *(needs review).*

**A:** Here they disagree. Rumor Mill says Supported, with four quotes. The single agent says "insufficient
evidence". *(Read its line aloud:)* "The search results strongly indicate the claim is true, but the relevant
documents could not be opened, so I cannot provide a valid exact-text citation."

**B:** That's the rule working: no verifiable quote, no verdict. So it's waiting for a person.

*A picks* **Supported** *under* **Human review***, types a name and a note like "Rumor Mill's four quotes check
out", and clicks* **Record decision**.

**B:** The decision is stored with who made it and why, and it can be exported as a labeled test case for the
next round of improvements. The control plane also keeps a cost ledger with a budget stop, and jobs can be
killed, resumed, and recovered after a crash.

## 6. How we know it works (B, results slide; about 1.5 min)

**B:** Back to that headline. We asked one question: is the multi-agent system more accurate than a single
agent? We wrote the test down and committed it *before* running it, on 350 claims drawn fresh so nobody had
seen them.

| System | Right on 350 unseen claims | Cost per claim |
|---|---|---|
| **Rumor Mill** (multi-agent) | **77%** | about 2¢ |
| Single agent, same model | 73% | about 0.6¢ |
| Single agent, OpenAI Agents SDK | 69% | about 0.15¢ |

**B:** Against the SDK agent, p = 0.0008. Against the same-model agent, p = 0.043, which passes but only just.
So: a real gain, a modest one, and it costs more.

**B:** We also tested something that *didn't* hold up: whether "both workers agree" means "probably right".
On fresh claims it didn't; they share one AI model, so they make the same mistakes together. So the two-worker
check is a safety layer, not an accuracy booster, and we report that result too.

## 7. Where it still fails (A drives, B narrates; about 1.5 min)

*A clicks* **Investigation***, then picks* **Refuted · The Road to El Dorado stars three cats.** *and opens*
**Report**.

**B:** First: it treats "not mentioned" as "false". No cats in the cast list, so: refuted. Its own uncertainty
note admits that doesn't prove there are none, and the benchmark says "not enough evidence". On the 350-claim
test, it did this on about a third of the "not enough evidence" claims.

*A picks* **Refuted · Twitter now putting warnings…** *and opens* **Report**.

**B:** Second: true-but-misleading claims. Twitter *did* add a "read before you retweet" prompt to election
tweets; its own qualifications say so. But it still called the claim false, where fact-checkers call it
misleading. Telling "false" from "misleading" takes judgment our agents don't have yet.

## 8. Close (B, 20 s)

**B:** So: more than 1,600 fact-checks, no unverified quote in any verdict, and a multi-agent system that's
measurably more accurate than one agent, by a modest margin, on a test we fixed before we ran it. We're happy
to take questions, or to run a claim of yours.

---

## If things go wrong

| Problem | What to do |
|---|---|
| Live run slow (over 2 minutes) | B keeps narrating the timeline; if it stalls, A opens *Refuted · Albert Einstein…* from **Past investigations…** |
| Network or backend down | A clicks **Sample run**: a recorded investigation that plays with no backend. Say so. |
| "An investigation is already running" | Only one runs at a time; wait for it, or open a past one. |
| Graph too small | **Fit view** stops at 100%; pan rather than zoom out. **Filters** hides stances or shows sources. |
| Octopus review already resolved | Submit a new claim on **Two-worker check** (1–2 min); it may or may not escalate. Otherwise show the accepted job only. |
| Audience claim | Fine to run (about 3¢). Say up front it may come back "not enough evidence". |

## Likely questions

- **"Isn't this just ChatGPT with extra steps?"** Same model, different structure, and the structure is what we
  tested: 77% vs 73% for one agent on the same model, on 350 unseen claims, test fixed in advance.
- **"Why do the agents usually agree?"** They share one model, so they share blind spots. That's our biggest
  known risk; the fix is a second worker on a different model family (this course allowed one model).
- **"Why only FEVER for the big test?"** FEVER has thousands of unused claims and a local index; AVeriTeC's
  real-world claims cost twice as much each, and smaller AVeriTeC samples showed no clear win.
- **"How much does it cost?"** About 2¢ a claim in the benchmark (2–4¢ with live web search), vs 0.15¢ for the
  SDK agent: 3.5–14x the cost for 4–8 points of accuracy.
- **"Why should I trust your numbers?"** Tests committed before the runs, claims drawn after every earlier
  sample, and a null result published next to the significant one.
- **"What would you do next?"** A worker on a different model; a check that each quote actually *supports* the
  label, not just that it exists; and separate auto-accept thresholds per kind of claim.

## Where the numbers come from

| Number | Source |
|---|---|
| More than 1,600 fact-checks (1,630 recorded investigations on 630 distinct claims, all on `gpt-5.6-luna`) | `bench/results/**/runs.jsonl`, `bench/runs/raw/**/runs.jsonl` |
| 265 of 8,243 proposed evidence items excluded (quote not on the page, or page unavailable) | same records, `evidence_excluded` / `evidence_total`; checks in `backend/rumor_mill/checks/hard.py` |
| 77% / 73% / 69%, p = 0.0008 and 0.043 (Holm) | `plan/7-power-test.md`, `bench/results/power/fever/power_test.md` |
| Cost per claim | same; `bench/results/power/fever/results.md` |
| Trust signal not supported (p = 0.91) | `plan/6-trust-signal.md`, `bench/results/confirm/trust_test.md` |
| 38 of 117 "not enough info" claims called refuted | `bench/results/power/fever/runs.jsonl` (B4) |
