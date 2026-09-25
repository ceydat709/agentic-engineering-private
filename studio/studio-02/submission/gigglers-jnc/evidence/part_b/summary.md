# Part B: Isolate and Targeted summary -- summary

Model `openai-codex/gpt-5.6-luna`, thinking `low`. Chunking targets ~96,000 tokens per chunk; the actual chunk count per item follows from its real token size.

## Data check: how many times is the target person mentioned?

7/15 items have the target person moving MORE THAN ONCE (regex hits for 'PERSON moved/went/travelled/... (back) to the ROOM'); 8 have exactly one mention, 0 had no literal regex hit. Across the 15 items with at least one hit, the LAST mention's room matches the gold target in 15/15 cases -- when a person moves more than once, the most recent move is usually the right answer. Every demonstration below is therefore told explicitly to take the LAST reported location, never the first.

## Bucket x condition table

| bucket | condition | correct/n | mean | 95% CI | mean total tokens | mean peak single-call context | total cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 256k | Part A (single call) | 3/5 | 60.0% | [17.1%, 100.0%] | 241,397 | 241,397 | $0.2427 |
| 256k | Isolate | 4/5 | 80.0% | [44.9%, 100.0%] | 243,690 | 89,098 | $0.2446 |
| 256k | Targeted summary | 1/5 | 20.0% | [0.0%, 55.1%] | 244,689 | 89,112 | $0.2482 |
| 512k | Part A (single call) | 4/5 | 80.0% | [44.9%, 100.0%] | 483,862 | 483,862 | $0.9697 |
| 512k | Isolate | 3/5 | 60.0% | [17.1%, 100.0%] | 487,499 | 98,230 | $0.4892 |
| 512k | Targeted summary | 1/5 | 20.0% | [0.0%, 55.1%] | 489,315 | 98,244 | $0.4782 |
| 768k | Part A (single call) | 3/5 | 60.0% | [17.1%, 100.0%] | 765,939 | 765,939 | $1.5341 |
| 768k | Isolate | 4/5 | 80.0% | [44.9%, 100.0%] | 771,322 | 98,262 | $0.7737 |
| 768k | Targeted summary | 3/5 | 60.0% | [17.1%, 100.0%] | 774,239 | 98,276 | $0.7672 |

## The lesson: peak context, not total tokens

Part A's single call for an item has to hold the ENTIRE haystack in context at once: peak context = total input tokens. Isolate's and Targeted summary's peak single-call context is bounded near one chunk's size instead, while their TOTAL tokens barely move relative to Part A -- the same haystack still gets read in full, just split across more, smaller calls. Isolation and targeted summarization do not save tokens; they cap what any single call has to hold in context at once.
