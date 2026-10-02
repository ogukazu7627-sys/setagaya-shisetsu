import sys,re,json
sys.path.insert(0,'scripts')
import report,parse
from layout import nfkc
show=sys.argv[2:]
for y in [sys.argv[1]] if sys.argv[1]!='all' else ['r7','r6','r5']:
    facs,pages=report.facilities(y)
    print('==',y)
    for f in facs:
        m=parse.meta(f); mo=parse.money(f)
        if not mo or not mo['rows']: print(f"{f.printed:4d} {str(m['name'])[:20]:20s} NO TABLE", [nfkc(l.joined)[:30] for l in (f.sections.get('money') or [])[:3]]); continue
        ck=' '.join(('ok' if c['ok'] else f"NG({c['what']} {c['expect']} vs {c['got']})") for c in mo['checks'])
        print(f"{f.printed:4d} {str(m['name'])[:20]:20s} in={mo['income']} out={mo['expense']} bal={mo['balance']} rows={len(mo['rows'])} cols={mo['ncols']}{' PA' if mo['plan_actual'] else ''} unit={mo['unit']} rest={len(mo['rest'])} | {ck}")
        if str(f.printed) in show:
            for r in mo['rows']: print('     ',r)
            print('   rest:',[nfkc(l.joined)[:40] for l in mo['rest'][:5]])
