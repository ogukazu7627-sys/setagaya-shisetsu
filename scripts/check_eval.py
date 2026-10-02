import sys,re,collections
sys.path.insert(0,'scripts')
import report,parse
from layout import nfkc
show=sys.argv[2:]
for y in ['r7','r6','r5']:
    for f in report.facilities(y)[0]: parse.evaluation(f)
parse.KNOWN_ITEMS |= parse.KNOWN_ITEMS_SEEN
for y in [sys.argv[1]] if len(sys.argv)>1 and sys.argv[1]!='all' else ['r7','r6','r5']:
    facs,pages=report.facilities(y)
    print('==',y)
    for f in facs:
        m=parse.meta(f)
        ev=parse.evaluation(f)
        if not ev: print(f.printed,'NO EVAL',m['name']); continue
        cs=ev['cats'];
        sumc=sum(c['score'] or 0 for c in cs); maxc=sum(c['max'] or 0 for c in cs)
        its=ev['items']
        bycat=collections.defaultdict(lambda:[0,0])
        for it in its:
            if it['score'] is not None: bycat[it['cat']][0]+=it['score']; bycat[it['cat']][1]+=it['max']
        bad=[(c['no'],c['score'],c['max'],tuple(bycat[c['no']])) for c in cs if tuple(bycat[c['no']])!=(c['score'],c['max'])]
        pct=(ev['total']/ev['max']*100) if ev['total'] else 0
        g='S' if pct>=80 else 'A' if pct>=70 else 'B' if pct>=60 else 'C'
        flags=[]
        if (sumc,maxc)!=(ev['total'],ev['max']): flags.append(f'CATSUM {sumc}/{maxc}')
        if bad: flags.append(f'ITEMS {bad}')
        if g!=ev['grade']: flags.append(f'GRADE? {pct:.1f}%')
        if not ev['remarks']: flags.append('no remarks')
        if not ev['next']: flags.append('no next')
        if not ev['prev']: flags.append('no prev')
        if ev['warn']: flags.append(str(ev['warn']))
        print(f"{f.printed:4d} {str(m['name'])[:22]:22s} {ev['total']}/{ev['max']} {ev['grade']} cats={len(cs)} items={len(its)} {' | '.join(flags)}")
        if str(f.printed) in show:
            import json; print(json.dumps(ev,ensure_ascii=False,indent=1)[:6000])
