# Rumor Mill: 3-minute live demo (two presenters)

**A** and **B** speak about equally (see the word count at the end); **A** also drives the laptop.
Stage directions are in *italics*; button names match the app. Timings assume about 150 words a minute.

| Time | Part | Speakers |
|---|---|---|
| 0:00–0:30 | What it is: the four agents and the quote check | B, then A |
| 0:30–0:55 | Results | B, then A |
| 0:55–1:55 | Live claim: the Pope Francis puffer-jacket photo | A types; B and A narrate |
| 1:55–2:25 | Replayed claim: Ozempic | B, then A |
| 2:25–2:50 | The two-worker check, explained (no clicking) | B, then A |
| 2:50–3:00 | Close | B and A |

---

## Before you go on

- [ ] Backend on B4 (`RUMOR_MILL_CONFIG=B4`, and
      `RUMOR_MILL_DB=sqlite:///<abs path>/data/demo-b4.sqlite`), frontend at
      http://127.0.0.1:5173, the **Investigation** view open with an empty graph.
- [ ] **Past investigations…** has *Supported · Ozempic was originally approved…* (replay) and *Refuted · The
      viral photo of Pope Francis…* (fallback if the live run stalls).
- [ ] The claim text ready to paste: `The viral photo of Pope Francis in a white puffer jacket was a real photograph.`
- [ ] Rehearsed Dec 3: Refuted both times, 40 seconds each.

---

## 0:00 — What it is (30 s)

**B:** When you ask an AI whether something is true, you get a confident answer and sometimes a source that
doesn't exist. Rumor Mill is a fact-checker built from **four AI agents**. A **Research** agent and a
**Skeptic** investigate separately, one looking for support, one for problems.

**A:** A **Source Evaluator** rates every piece of evidence they find, then the two debate, and an
**Adjudicator** writes the verdict. Underneath, plain code checks that every quote is really on the page it
came from. A made-up quote never reaches the verdict.

## 0:30 — Results (25 s)

**B:** Does all that beat one agent? We wrote the test down before running it, then checked 350 claims nobody
had seen.

**A:** Rumor Mill was right 77% of the time. One agent on the same model: 73%. One agent built on OpenAI's
Agents SDK: 69%. Both gaps are statistically significant: a real gain, a modest one, at a few cents a claim.

## 0:55 — Live: a viral AI image (60 s)

*A pastes the claim and clicks* **Investigate**.

**A:** A claim from 2023 that a lot of people believed: the photo of Pope Francis in a white puffer jacket was
real. This is running live on the web right now.

*The* **Timeline** *fills; quote cards appear on the left of the graph.*

**B:** On the right, every search the agents make. On the left, each card is a quote they pulled, colored by
whether it supports or refutes the claim, with the site it came from.

**A:** Most of these are fact-checkers, like Snopes, and they all point the same way.

*The verdict appears. A clicks the* **Verdict** *card; the quotes it rests on light up.*

**B:** Refuted: it was made with an AI image generator. Clicking the verdict shows exactly which quotes it
rests on, and nothing else.

*(If the run stalls past about 75 seconds, A opens* **Refuted · The viral photo of Pope Francis…** *from*
**Past investigations…** *and says "here's the same run from rehearsal".)*

## 1:55 — Replay: not everything is false (30 s)

*A picks* **Supported · Ozempic was originally approved to treat type 2 diabetes…** *from* **Past
investigations…** *and opens* **Report**.

**B:** It doesn't just debunk things. "Ozempic was originally approved for type 2 diabetes, not weight loss":
Supported. The FDA approved it for diabetes in 2017.

**A:** And it adds what people get wrong: the weight-loss approval went to the same drug under a different
brand, Wegovy. It also says what would make it surer: the original FDA letter.

## 2:25 — The two-worker check (25 s)

**B:** For anything that goes to real users, we add a safety layer. Each claim also goes to a second,
independent agent, and code checks both agents' quotes.

**A:** If they agree and every quote checks out, the answer goes through. If not, a person decides. It also
tracks spending and stops at a budget.

## 2:50 — Close (10 s)

**B:** Four agents, every quote checked, and measurably better than one agent.

**A:** Thanks. We're happy to run a claim of yours.

---

## If things go wrong

| Problem | What to do |
|---|---|
| Live run slow (over 75 s) | Open *Refuted · The viral photo of Pope Francis…* from **Past investigations…** |
| Live verdict differs from rehearsal | Say so ("it's live; this time it said X") and read the report's uncertainty. Don't rerun. |
| Network or backend down | **Sample run** plays a recorded investigation with no backend. Say so. |
| "An investigation is already running" | Only one runs at a time; open the rehearsal run instead. |

## Backup claims (run Dec 3 on B4; all in Past investigations)

| Claim | Verdict | Use it for |
|---|---|---|
| The United States formally left the Paris climate agreement in January 2025. | Refuted | Precision: notified Jan 27, 2025, but the exit took effect Jan 27, 2026 (UN sources) |
| Drinking a glass of red wine every day is good for your heart. | Refuted | Health myth: American Heart Association and WHO; notes the observational studies |
| Google's Gemini chatbot was originally called Bard. | Supported | AI history, from Google's own announcement |
| Nvidia became the first company to reach a $5 trillion market value. | Supported | Only one source; a weaker example |

## Likely questions

- **"Isn't this just ChatGPT with extra steps?"** Same model, different structure, and the structure is what we
  tested: 77% vs 73% for one agent on the same model, on 350 unseen claims, test fixed in advance.
- **"Where does it fail?"** It treats "not mentioned" as "false" (about a third of "not enough evidence" claims
  in our test), and it calls misleading-but-true claims false.
- **"Does the two-worker check make it more accurate?"** No. We tested that and it didn't hold up: both
  workers use the same model, so they make the same mistakes. It's a safety layer.
- **"How much does it cost?"** About 2¢ a claim in the benchmark (2–4¢ with live web search), vs 0.15¢ for a
  single SDK agent.

## Numbers and sources

| Number | Source |
|---|---|
| 77% / 73% / 69% on 350 unseen FEVER claims; p = 0.0008 and 0.043 | `plan/7-power-test.md`, `bench/results/power/fever/power_test.md` |
| Two-worker agreement is not a confidence signal (p = 0.91) | `plan/6-trust-signal.md` |
| The six candidate claims and their verdicts | "Candidate claims" below |

Spoken words (excluding stage directions): **A 178, B 176** (354 total, about 2.4 minutes of talk; the rest is clicking and the live run).

## Candidate claims

Dec 3; B4, live web search, one run each, all six reported, $0.16. The script uses the first two.

| Claim | B4 verdict | Notes |
|---|---|---|
| The viral photo of Pope Francis in a white puffer jacket was a real photograph. | Refuted | **Live claim.** BuzzFeed, Snopes, Lead Stories, Vatican photo service via AFP; traced to r/midjourney (Mar 24, 2023). Rehearsal rerun: Refuted again (Full Fact, Snopes, Soch Fact Check), 40 s |
| Ozempic was originally approved to treat type 2 diabetes, not weight loss. | Supported | **Replay.** 2017 diabetes approval; notes the weight-loss approval went to Wegovy |
| The United States formally left the Paris climate agreement in January 2025. | Refuted | Expected Conflicting. Notified Jan 27, 2025; effective Jan 27, 2026 (UN) |
| Drinking a glass of red wine every day is good for your heart. | Refuted | Expected Conflicting. AHA and WHO; acknowledges observational studies |
| Google's Gemini chatbot was originally called Bard. | Supported | Google's own announcement |
| Nvidia became the first company to reach a $5 trillion market value. | Supported | One source only |
