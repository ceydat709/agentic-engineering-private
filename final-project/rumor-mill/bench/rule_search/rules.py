"""Rule search, step 2: score candidate decision rules against B4 alone on the 100 test claims
(exact two-sided McNemar). No model calls. The plan/6 table comes from this output.

    python3 bench/rule_search/rules.py /tmp/rows.json
"""
import json,sys,collections
from math import comb
rows=json.load(open(sys.argv[1]))
def mcn(g,l):
    n=g+l
    if n==0: return 1.0
    k=min(g,l); return min(1.0,2*sum(comb(n,i) for i in range(k+1))/2**n)
def maj(votes,tie):
    c=collections.Counter(v for v in votes if v)
    if not c: return tie
    top=c.most_common(); best=top[0][1]
    winners=[k for k,v in top if v==best]
    return winners[0] if len(winners)==1 else (tie if tie in winners else winners[0])
rules={
 'B4 alone':lambda r:r['B4'],
 'SDK alone':lambda r:r['SDK'],
 'disagree->SDK':lambda r:r['SDK'] if r['B4']!=r['SDK'] and r['SDK'] else r['B4'],
 'maj(B4,SDK,B0)':lambda r:maj([r['B4'],r['SDK'],r['B0']],r['B4']),
 'maj(B4,SDK,B3)':lambda r:maj([r['B4'],r['SDK'],r['B3']],r['B4']),
 'maj(B4,SDK,B0x3)':lambda r:maj([r['B4'],r['SDK']]+r['x3'],r['B4']),
 'maj(B4,SDK,res,skep)':lambda r:maj([r['B4'],r['SDK']]+list(r['fp'].values()),r['B4']),
 'maj(B4,SDK,B0,B3)':lambda r:maj([r['B4'],r['SDK'],r['B0'],r['B3']],r['B4']),
}
for ds in ['fever','averitec','all']:
    sub=[r for r in rows if ds=='all' or r['ds']==ds]
    print(f'== {ds} n={len(sub)}')
    base=[r['B4']==r['gold'] for r in sub]
    for name,f in rules.items():
        ok=[f(r)==r['gold'] for r in sub]
        g=sum(o and not b for o,b in zip(ok,base)); l=sum(b and not o for o,b in zip(ok,base))
        print(f'  {name:24s} {sum(ok):3d}/{len(sub)}  vs B4: +{g} -{l} p={mcn(g,l):.3f}')
