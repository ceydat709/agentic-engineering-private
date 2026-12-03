"""Rule search, step 3: do surface features (citation counts, stances, first-pass splits, SDK agreement)
separate B4's right and wrong verdicts? Prints per-label confusion and feature means. No model calls.

    backend/.venv/bin/python bench/rule_search/feat.py
"""
import json,sys,collections
sys.path.insert(0,'.')
from bench.scorer import mapped
R='bench/results'
def L(p): return [json.loads(l) for l in open(p)]
for ds in ['fever','averitec']:
    gold={g['claim_id']:g['label'] for g in L(f'{R}/test/{ds}/gold.jsonl')}
    ctl={c['claim_id']:c for c in L(f'{R}/control/{ds}/control_runs.jsonl') if c['repeat']==1}
    print('==',ds)
    cm=collections.Counter()
    feats=collections.defaultdict(list)
    for r in L(f'{R}/test/{ds}/runs.jsonl'):
        if r['config_id']!='B4': continue
        p=mapped(ds,r['label']); g=gold[r['claim_id']]; cm[(g,p)]+=1
        st=collections.Counter(c.get('stance') for c in r['citations'])
        sdk=ctl[r['claim_id']]['workers'].get('agents_sdk',{}).get('label')
        fp=r.get('first_pass_positions') or {}
        key=(r['label'], 'RIGHT' if p==g else 'wrong')
        feats[key].append((dict(st), len(r['citations']), r['evidence_total'], len(r['revisions']), len(set(fp.values())), sdk==r['label']))
    for (g,p),n in sorted(cm.items()): print(f'  gold {g:38s} -> {p:38s} {n}')
    for k in sorted(feats):
        v=feats[k]; n=len(v)
        avg=lambda i: round(sum(x[i] for x in v)/n,2)
        stc=collections.Counter(); [stc.update(x[0]) for x in v]
        print(f'  {k}: n={n} cites={avg(1)} evid={avg(2)} revs={avg(3)} fp_split={avg(4)} sdk_agree={avg(5)} stances={dict(stc)}')
