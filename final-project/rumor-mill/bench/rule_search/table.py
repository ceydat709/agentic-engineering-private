"""Rule search, step 1 (plan/6 "What we tried first", Dec 3; exploratory). One row per test claim with
every recorded label: gold, B0, B3, B4, B4's first-pass positions, the three B0x3 runs, the SDK worker.

    backend/.venv/bin/python bench/rule_search/table.py /tmp/rows.json      (from final-project/rumor-mill)
"""
import json,sys,collections
sys.path.insert(0,'.')
from bench.scorer import mapped
R='bench/results'
def L(p): return [json.loads(l) for l in open(p)]
rows=[]
for ds in ['fever','averitec']:
    gold={g['claim_id']:g['label'] for g in L(f'{R}/test/{ds}/gold.jsonl')}
    runs=collections.defaultdict(dict)
    for r in L(f'{R}/test/{ds}/runs.jsonl'): runs[r['claim_id']][r['config_id']]=r
    b0x3=collections.defaultdict(list)
    for r in L(f'{R}/test/{ds}/b0x3_runs.jsonl'): b0x3[r['claim_id']].append(r['label'])
    ctl={c['claim_id']:c for c in L(f'{R}/control/{ds}/control_runs.jsonl') if c['repeat']==1}
    for cid,g in gold.items():
        b4=runs[cid].get('B4',{}); c=ctl[cid]
        m=lambda x: mapped(ds,x) if x else None
        rows.append(dict(ds=ds,cid=cid,gold=g,B0=m(runs[cid].get('B0',{}).get('label')),B3=m(runs[cid].get('B3',{}).get('label')),
            B4=m(b4.get('label')),fp={k:m(v) for k,v in (b4.get('first_pass_positions') or {}).items()},
            x3=[m(x) for x in b0x3[cid]],SDK=m(c['workers'].get('agents_sdk',{}).get('label')) if c['workers'].get('agents_sdk',{}).get('status')=='succeeded' else None,
            status=c['status'],reason=(c['decision_reason'] or '').split(':')[0]))
json.dump(rows,open(sys.argv[1],'w'))
print(len(rows))
