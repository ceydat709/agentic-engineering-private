# Rumor Mill: live demo script (two presenters)

About 9 minutes plus questions. **A = driver** (at the laptop, clicks and types). **B = narrator** (faces the
audience, explains). Swap freely; the lines are a guide, not a script to read word for word.

Stage directions are in *italics*. Button and tab names match the app exactly.

---

## Before you go on (10 minutes ahead)

- [ ] Backend running on B4 (command in `plan/1-core-nicole.md`, "Demo switched to B4"): `RUMOR_MILL_CONFIG=B4`,
      `RUMOR_MILL_DB=.../data/demo-b4.sqlite`, web search on, both keys loaded.
- [ ] Frontend at http://127.0.0.1:5173; browser zoom so node text is readable from the back of the room.
- [ ] **Past investigations…** lists: Einstein, octopus, five senses, Great Wall, El Dorado cats, Twitter/Biden.
- [ ] **Two-worker check** page shows the two prepared jobs (run Dec 3, $0.05): **Octopuses have three hearts**
      = *needs review* (Rumor Mill: Supported, 4 quotes; SDK agent: Insufficient evidence, no quotes) and **The
      Great Wall…** = *accepted* as Refuted (both agree, all quotes verified). **Do not resolve the octopus
      review in rehearsal**: a decision can only be recorded once, and section 4 records it live.
- [ ] Results slide and limitations slide open in another window.
- [ ] Fallback ready: **Sample run** plays a recorded investigation with no backend and no network.

---

## 1. Opening (B, 30 s)

**B:** Ask an AI "is this true?" and you get a confident answer, sometimes with sources that don't exist, and
no way to see how it decided. We built **Rumor Mill**: several AI agents investigate a claim, argue about the
evidence, and return a verdict where every citation is a real quote we've checked in code. And we tested
whether that's actually better than one agent. Let's run one live.

## 2. A live investigation (A drives, B narrates; about 2 min)

*A types into the claim box:* **Albert Einstein failed math in school.** *and clicks* **Investigate**.

**A:** This is running right now against the live web. Nothing is pre-recorded.

*While it runs (about a minute), A points at the* **Timeline** *tab on the right as entries appear.*

**B:** Two agents start independently. The **Research** agent looks for evidence the claim is true; the
**Skeptic** looks for reasons it's false. You can see each search they make in the timeline.

*Nodes appear in the evidence graph.*

**B:** Read it left to right, like the numbered guide above it: (1) each card on the left is a quote an agent
pulled from a page, with the site it came from, grouped by whether it supports or refutes the claim; (2) the
claim; (3) what each agent concluded and the verdict. Before any quote is allowed in, code checks that the
exact text exists on the page the agent actually opened, so a made-up citation never reaches the report.
*(To show the pages themselves as a column, tick* **sources** *under* **Filters***.)*

**B:** Then they state positions and debate, and an **Adjudicator** writes the verdict.

*Verdict appears. A clicks the* **Report** *tab.*

**A:** Refuted. *(If the live verdict differs from rehearsal, say so plainly: "it's live, and this time it
said X", and walk through why from the report. Don't rerun it.)*

*A clicks the* **Verdict** *card in the graph: everything else fades, and "cited" lines run to the quotes the
verdict rests on (each also tagged* **In verdict***).*

**B:** This is what the verdict actually rests on: these quotes and nothing else.

*A clicks* **Inspect passage** *on the citation with his grades.*

**B:** And here's why: his 1896 school-leaving certificate, top marks in algebra, geometry and physics. The
inspector shows the exact quote and links to the page it came from. The report also lists qualifications and how
uncertain it is, so it tells you how far to trust it.

## 3. Not everything is false (A drives; about 1.5 min)

*A opens* **Past investigations…** *and picks* **Octopuses have three hearts.**

**A:** We ran a few more earlier today so we don't wait on each one. This is a replay of the real run.

*A clicks* **Play** *with speed at* **4×** *(optional), then* **Report**.

**B:** Supported: two hearts for the gills, one for the body, from three independent sources. It doesn't just
say "false" to everything.

*A picks* **Humans have five senses.** *from* **Past investigations…** *and opens* **Report**.

**B:** And this is the interesting middle ground: **Conflicting evidence**. Five senses is true as the
everyday list, but science counts more, like balance and the sense of where your body is. A yes-or-no
fact-checker would get this wrong either way.

## 4. The safety layer (A drives; about 1.5 min)

*A clicks* **Two-worker check** *and selects* **The Great Wall…** *(accepted) in the* **Jobs** *table.*

**B:** For anything going out to real users, we don't trust one system. The control plane sends each claim to
**two different workers**: Rumor Mill and a single agent built on OpenAI's Agents SDK. A code gate checks
every quote both of them cite. If they agree and every quote checks out, it's accepted. If not, it goes to a
person.

*A points at the two worker cards: both say Refuted, each with its verified quotes, and the decision line
"agree on refuted; all citations verified".*

**A:** Both agreed and every quote checked out, so this one was accepted automatically.

*A selects* **Octopuses have three hearts.** *(needs review).*

**A:** This one they disagreed on. Rumor Mill says Supported with four verified quotes; the single SDK agent
says "insufficient evidence" and cited nothing. Neither gets to win on its own, so it's waiting for a person.

*A picks* **Supported** *in* **Human review***, types a name and a note like "Rumor Mill's four quotes all
check out", and clicks* **Record decision**.

**B:** That decision is stored with who made it and why, and it can be exported as a labeled test case for the
next round of improvements. Notice the disagreement here was the *weaker* worker's miss; that's exactly what
our evaluation found: escalations often flag the second worker's mistakes, not Rumor Mill's.

**B:** It also keeps a cost ledger with a budget stop, and jobs can be killed, resumed, and survive a crash.

## 5. Does it actually work? (B, results slide; about 1.5 min)

**B:** We tested the core question: is the multi-agent system more accurate than a single agent? We wrote the
test down and committed it *before* running it, then ran it on 350 claims nobody had seen.

**B:** Rumor Mill was right 77% of the time; a single agent on the same model, 73%; the single SDK agent, 69%.
Both differences are statistically significant (p = 0.0008 against the SDK agent; p = 0.043 against the
same-model agent, which is marginal). It's a real gain but a modest one, and it costs 3.5 to 14 times more per
claim.

**B:** We also tested something that didn't hold up: whether "both workers agree" means "probably right". On
fresh claims it didn't. They share one AI model, so they make the same mistakes together. So the control plane
is a safety layer, not an accuracy booster, and we report that result too.

## 6. Where it still fails (A drives, B narrates; about 1.5 min)

*A picks* **The Road to El Dorado stars three cats.** *and opens* **Report**.

**B:** First failure: it treats "not mentioned" as "false". It called this refuted because no cats are in the
cast list, and its own uncertainty note admits that doesn't prove there are none. The dataset says "not enough
evidence". *(Optional: its Metacritic citation even lists a Jaguar.)*

*A picks the* **Twitter … Biden … fracking** *claim and opens* **Report**.

**B:** Second: claims that are technically true but misleading. Twitter *did* put a "read before you retweet"
prompt on election tweets, and its own qualifications say so, but it still called the claim false. Fact-checkers
call it misleading. Telling "false" from "misleading" needs judgment our agents don't have yet.

## 7. Close (B, 20 s)

**B:** So: a fact-checker that shows its work, can't fabricate a source, sends disagreements to a person, and is
measurably more accurate than one agent, by a modest margin we tested honestly. Happy to take questions, or
to run a claim of yours.

---

## If things go wrong

| Problem | What to do |
|---|---|
| Live run is slow (over 2 minutes) | B keeps narrating the timeline; if it stalls, A opens the Einstein run from **Past investigations…** |
| Network or backend down | A clicks **Sample run**: a recorded investigation that plays with no backend. Say so. |
| "An investigation is already running" | Only one runs at a time; wait for it or open a past one. |
| Graph too small to read | **Fit View** stops at 100%; pan instead of zooming out. |
| Audience claim | Fine to run, about $0.03. Say up front it may come back "not enough evidence". |

## Likely questions

- **"Isn't this just ChatGPT with extra steps?"** Same model, different structure. The structure is what we
  tested: 77% vs 73% for one agent on the same model, on 350 unseen claims.
- **"Why do the agents usually agree?"** They share one model, so they share blind spots. That's our biggest
  known risk; the fix is a second worker on a different model family (not allowed in this course).
- **"Does it overclaim?"** Show the **Great Wall** run in **Past investigations…**: it called it *Conflicting*,
  not flatly false, because astronauts Eugene Cernan and Ed Lu reported seeing parts of it from low orbit.
  Be ready for the follow-up: the same claim on the Two-worker check page came back *Refuted*. Same system,
  different run: on borderline claims the label varies (Rumor Mill gives the same answer on about 90% of
  claims across three runs), which is why the report states its uncertainty.
- **"How much does it cost?"** About 2 cents a claim for Rumor Mill in the benchmark (2–4 cents with live web
  search) vs 0.15 cents for the single SDK agent.
- **"Why should I trust your numbers?"** The tests were committed before the runs, the claims were drawn after
  every earlier sample, and we published a null result alongside the significant one (`plan/6`, `plan/7`).
- **"What would you do next?"** A worker on a different model, a check that each quote actually *supports* the
  label (not just that it exists), and per-claim-type thresholds for auto-accepting.
