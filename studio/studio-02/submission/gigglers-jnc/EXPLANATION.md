Team: <name>  Members: <UNI or GitHub IDs>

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
*Describe whether Isolate, Targeted summary, or both fixed the degradation, and provide the before and after accuracy numbers.*

## What memory got right/wrong in Part C
*Analyze what decisions or information the persistent-memory run got right or wrong compared to the memoryless baseline.*

## What remains unknown
*List any open questions, unexpected anomalies, or unresolved issues from your runs.*

## Who did what
*Each team member must list their UNI or GitHub ID and write exactly one paragraph describing their own individual contribution without using full names.*

[ct3131/ceydat709: I completed the setup for the studio `cd studio/studio-02/instruction/code
`, then `pip install -r requirements.txt`, then `bash setup.sh`. I also did the Part A - context window stress test by running the commands `python3 part_a_stress.py --model openai/gpt-5.6-luna --team <team>`, and `python3 plot_qa1_curve.py --team <team>` to see the results graph. Finally, I analyzed the `results.csv`, `results.json` along with the curve and summary to help answer when the accuracy began to degrade in Part A. ]

[UNI or GitHub ID: Describe contribution here]

[UNI or GitHub ID: Describe contribution here]
