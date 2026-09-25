Team: gigglers-jnc (team08) Members: ct3131, jyc2179, nip2106

## What we ran

Model provider: `openai-codex/gpt-5.6-luna` (alternative path - logged in via `pi` then `\login` using ChatGPT Pro account, not the `OPENAI_API_KEY` path).

Setup:
```
cd studio/studio-02/instruction/code
pip install -r requirements.txt
bash setup.sh
```

Part A: 
```
python3 part_a_stress.py --model openai-codex/gpt-5.6-luna --team gigglers-jnc
python3 plot_qa1_curve.py --team gigglers-jnc
```

Part B:
```
python3 part_b_isolate_compress.py --model openai-codex/gpt-5.6-luna --team gigglers-jnc
```

Part C:
```
python3 part_c_memory.py --model openai-codex/gpt-5.6-luna --team gigglers-jnc
```

It ran all three memory sessions plus the no-memory baseline in one go, and the whole thing cost about $0.007.

## What degraded in Part A

Scores: 

| bucket | n | mean | 95% CI | mean real input tokens |
| --- | --- | --- | --- | --- |
| 256k | 5 | 60.0% | [17.1%, 100.0%] | 241,397 |
| 512k | 5 | 80.0% | [44.9%, 100.0%] | 483,862 |
| 768k | 5 | 60.0% | [17.1%, 100.0%] | 765,939 |


We found that the specific context window bucket where accuracy first dropped was 768K, where accuracy fell to 60% from a peak of 80% at 512K. However, we noted that
the 256K bucket also scored 60%, so the pattern for the accuracy wasn't represented by a clear linear decrease. From 256K to 512K, the accuracy actually rose
before dropping again at the largest context window. Looking at `results.csv` at the 768K bucket rows, we see each item's answer vs target. 

```
768k,3,Mary,hallway,London,False,765902,0.306954,17.1,True,
768k,4,John,bedroom,hallway,False,766795,0.307239,15.31,True,
```

This means "London" was the model's answer to a question that actually expected "hallway". So two unrelated answers a city vs a room. Also, we noted that testing 5 items per bucket could have impact this, given the small sample size. The percentages may change if we ran it again. However, it does show the general idea that the accuracy of the model degraded on the longest context than on the one below it (512K).

## What fixed it in Part B
Isolate was the approach that best fixed the degradation observed in Part A. 

At 768K, Part A accuracy was 60% (3/5), while Isolate improved it to 80% (4/5). Targeted summary remained at 60% (3/5).

Overall the trends: Firstly, isolate was not consistently better at every context size. Its accuracy was 80% at 256K, 60% at 512K, and 80% at 768K, compared to Part A’s 60%, 80%, and 60%. So it improved the 256K and 768K buckets but hurt the 512K bucket. Secondly, targeted summary performed much worse at the smaller context sizes: 20% at both 256K and 512K, before hitting 60% at 768K. 

This distinction between isolate and targeted is noticeable in a specific example. At 256K, for example, the initial task expected garden for Mary. The Isolate chunks preserved "Mary went to the garden" and answered correctly, while the targeted summaries contained unrelated narrative material and the final re-ask returned NOT FOUND.  

This suggests that splitting the context into smaller pieces was more reliable than asking the model to compress each piece into a general summary. 

## What memory got right/wrong in Part C
Honestly the memory run did better than we expected. In session 3 the agent remembered all three things we decided in session 1: store notes as JSON, call the command `note`, and use YYYY-MM-DD for dates. It even gave the same reasons it wrote down the first time (JSON is easy to read and parse, `note` is short, ISO dates sort properly). The no-memory baseline got 0 out of 3. It just said it didn't have access to session 1 and couldn't tell us anything. We were kind of glad it didn't try to guess, since a confident wrong answer would've been worse.

We were a little worried session 2 would mess things up, since it was a totally unrelated task (writing fib.py). It didn't. It added one new line to decisions.md about the Fibonacci implementation and left the other three entries alone. In session 3 the agent ignored the Fibonacci line and only talked about the note tool, which is what we wanted. We didn't really find anything it got wrong. The script scores answers with keyword matching, so we read both answer files ourselves to make sure, and we agree with the scores. One thing to keep in mind is that AGENTS.md told the agent to write down every decision. So this shows it can read its notes back later, but not that it would know what's worth saving without being told.

## What remains unknown
- In part A, if the general expactation is that the model degrades with a large context window, what caused the model to actually improve accuracy from 256K context window to 512K context window? 
- If we increased sample size, would we see a more linear decline when it comes to accuracy degradation with the context window?
- In part B, One thing we still don’t know is if the results stay the same with a larger sample size. The tests are only five items per context bucket, so a difference between 60% and 80% is just one more correct answer. It’s also important to note again that isolate experiment also did not improve every bucket. It performed worse than Part A at 512K. Thus, it’s unclear whether isolates differences/trend is due to this small sample size and if could vary like this when there's a larger sample size. For Targeted experimental summary, many of the summaries did not keep the facts needed for the correct answer. If the summary was able to keep this fact, how well it performs compared to part A remains unknown and could fix these issues targeted has right now. 

- In Part C, AGENTS.md told the agent to write down every decision, so we don't know if it would have saved the right things on its own. Would it still remember the session 1 decisions if we just told it to "keep notes" and let it decide what matters?
- We only had four entries in decisions.md, so recall was easy. What happens when the memory file gets long (dozens of sessions, or decisions that contradict earlier ones)? Does the agent still find the right entry, or does it start mixing things up like the model did with long context in Part A?

## Who did what
[ct3131/ceydat709: I completed the setup for the studio `cd studio/studio-02/instruction/code
`, then `pip install -r requirements.txt`, then `bash setup.sh`. I also did the Part A - context window stress test by running the commands `python3 part_a_stress.py --model openai/gpt-5.6-luna --team <team>`, and `python3 plot_qa1_curve.py --team <team>` to see the results graph. Finally, I analyzed the `results.csv`, `results.json` along with the curve and summary to help answer when the accuracy began to degrade in Part A. ]

jyc2179/jennaacai: I ran the Part B experiment, reviewed the generated results.csv, results.json, and comparison plot, and compared Isolate and Targeted  against the Part A baseline. I also looked at specific failures to understand why Targeted summary often returned not found and wrote the Part B analysis.

[nip2106/nicoleipi: I ran the Part C memory script, checked our results against the reference evidence, and read both session 3 answers myself to make sure the automated scoring was right.]
