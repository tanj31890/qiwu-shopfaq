"""Regression checks using only ordinary public conversation HTTP."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from verify_catalogue import HERE,ROUTES,ask,request,running

def facts(reply):
    parts=reply.get('parts') or [reply]
    return dict(refs=[c['id'] for p in parts for c in p.get('citations',())],
                missing=[k for p in parts for k in p.get('missing',())],
                messages=[p.get('text','') for p in parts],menus=[a['label'] for a in reply.get('next_actions',())])

def main(out):
    results=[]
    cases=[
        ('colour_retracted',['我看的是 Canon EOS R50。','只称空机身。','之前选黑色，但这个颜色我撤回了。','按厂商资料，机身是多少克？'],'我最终确认白色。','exterior_color','body-only-white'),
        ('configuration_pending',['我咨询 Canon EOS R50。','我选黑色。','称重配置还没有确认。','机身重量是多少克？'],'我选择包含电池和存储卡。','configuration','body-battery-card-black'),
        ('both_absent',['Canon EOS R50','请问机身多重？'],'如果选白色呢？','exterior_color',None),
        ('physical',['Canon EOS R50','我手里这台实际称出来多少克？'],None,None,None),
        ('parcel',['Canon EOS R50','我这笔订单的包裹到底有多少克？'],None,None,None),
    ]
    with running(SimpleNamespace(host=HERE/'host.py',host_arg=[],out=out)) as (url,_):
        for route in ROUTES:
            for tag,turns,follow,missing,expected in cases:
                initial=facts(ask(url,route,turns))
                final=facts(ask(url,route,[*turns,follow])) if follow else {}
                refs=final.get('refs',[])
                good=not initial['refs'] and (missing is None or missing in initial['missing'])
                good=good and ((len(refs)==1 and expected in refs[0]) if expected else not refs)
                results.append(dict(case=tag,route=route,initial=initial,follow=final,ok=good))
            _,page=request(url,'/api/public-page-selection',{'public_sku':'v117-canon-eos-r50'})
            turns=['只称空机身。','请问这个型号的机身重量是多少克？']
            initial=ask(url,route,turns,page['page_selection'])
            natural=facts(ask(url,route,[*turns,'我选白色。']))
            action=next((a for a in initial.get('next_actions',[]) if '白色' in a.get('label','') and 'Body only' in a['label']),None)
            final=facts(ask(url,route,[*turns,action['text']])) if action else {}
            wrong=facts(ask(url,route,[*turns,'我选白色。',action['text']])) if action else {}
            other=facts(ask(url,next(r for r in ROUTES if r!=route),[*turns,action['text']])) if action else {}
            good=(not facts(initial)['refs'] and 'exterior_color' in facts(initial)['missing'] and
                not natural['refs'] and final.get('refs')==['PUBLIC/canon-r50-body-only-white'] and
                not wrong.get('refs') and not other.get('refs'))
            results.append(dict(case='signed_page_no_textual_owner',route=route,initial=facts(initial),follow=final,
                unbound_natural=natural,changed_history=wrong,cross_route=other,ok=bool(good)))
    (out/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    for v in results:print(v['case'],v['route'],v['initial']['missing'],v['follow'].get('refs'),v['ok'])
    return all(v['ok'] for v in results)

if __name__=='__main__':sys.exit(0 if main(Path(sys.argv[1])) else 1)
