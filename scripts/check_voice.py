import sys,re,json
sys.path.insert(0,'scripts')
import report,parse
from layout import nfkc
show=sys.argv[2:]
for y in [sys.argv[1]] if sys.argv[1]!='all' else ['r7','r6','r5']:
    facs,pages=report.facilities(y)
    print('==',y)
    for f in facs:
        m=parse.meta(f); v=parse.voices(f,pages)
        if not v: print(f"{f.printed:4d} {str(m['name'])[:20]:20s} NONE"); continue
        rows=' '.join(f"{r['kind']}{r['n']}[{len(r['text'])}p/{len(r['items'])}i]" for r in v['rows'])
        print(f"{f.printed:4d} {str(m['name'])[:20]:20s} {v['form']:6s} {str(v.get('by')):8s} {rows}")
        if str(f.printed) in show: print(json.dumps(v['rows'],ensure_ascii=False,indent=1)[:3000])
