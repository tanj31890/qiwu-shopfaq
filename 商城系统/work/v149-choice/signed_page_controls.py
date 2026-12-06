"""Page-scope controls. Use the native public endpoints with a single verified SKU."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from verify_catalogue import HERE,ROUTES,ask,request,running
from source_switch import evidence,select

BANDSKU='tp-link-archer-ax21-v5'
BODY='v117-canon-eos-r50'
COFFEE='delonghi-ecam29043sb'
QUESTIONS={
  'band':'这台路由器的无线速度是多少？我还没决定查哪一个频带。',
  'colour':'想按原厂规格比较两种颜色。空机身多少克？我还没决定配色。',
  'manual':'我只想看说明书。这款机器压力标的多少？不要用产品网页。',
}
def read_each(url,route):
    facts={}
    def page(sku):
        _,result=request(url,'/api/public-page-selection',dict(public_sku=sku))
        return result['page_selection']
    def buttons(r):return [a['label'] for a in r.get('next_actions',[])]
    def run(sku,q):
        r=ask(url,route,[q],page(sku));assert evidence(url,r)==[]
        return r
    q=QUESTIONS['band'];r=run(BANDSKU,q)
    a=next(v for v in r['next_actions'] if v['label']=='2.4 GHz')
    assert '频段' in r['text']
    facts['band']=evidence(url,ask(url,route,[q,a['text']]))
    assert facts['band']==['PUBLIC/tp-link-archer-ax21-v5-wifi_24ghz_speed']
    text='按 5 GHz。'
    bare=ask(url,route,[q,text]); assert not evidence(url,bare)
    authorized=ask(url,route,[q,text],page(BANDSKU))
    assert not evidence(url,authorized)
    b=select(authorized,'5 GHz','WiFi Speeds')
    facts['typed_bound_then_clicked']=evidence(url,ask(url,route,[q,text,b['text']]))
    assert facts['typed_bound_then_clicked']==['PUBLIC/tp-link-archer-ax21-v5-wifi_5ghz_speed']
    assert not evidence(url,ask(url,route,['更换了前文。',q,a['text']]))
    wrong_page=ask(url,route,[q,text],page(COFFEE))
    assert not evidence(url,wrong_page) and all('WiFi' not in label for label in buttons(wrong_page))
    q=QUESTIONS['colour'];r=run(BODY,q)
    a=select(r,'黑色（仅机身）')
    facts['colour']=evidence(url,ask(url,route,[q,a['text']]))
    assert facts['colour']==['PUBLIC/canon-r50-body-only-black']
    q=QUESTIONS['manual'];r=run(COFFEE,q)
    assert len(buttons(r))==1
    a=select(r,'另查');ts=[q,a['text']];r=ask(url,route,ts)
    assert not evidence(url,r)
    a=select(r,'Pump Pressure')
    facts['source']=evidence(url,ask(url,route,[*ts,a['text']]))
    assert facts['source']==['PUBLIC/delonghi-ecam29043sb-pump']
    q='我只查厂商产品网页。机器的水泵压力标多少？'
    r=ask(url,route,[q],page(COFFEE))
    assert '已保留你对资料来源的限制。' not in r.get('text','')
    facts['available_requested_source']=dict(refs=evidence(url,r),choices=buttons(r))
    for q in ('看这台的无线传输速度，能不能查我订单包裹里那台实际测出来多少 Mbps？',
              '按页面，只看我自己这台相机实测的重量是多少克？',
              '其他路由器 TP-Link Archer AX55 的无线速率最高多少 Mbps？我还没选择频带。'):
        r=ask(url,route,[q],page(BANDSKU))
        assert not evidence(url,r) and '请确认要查哪个无线频段' not in r.get('text','')
    return facts
if __name__=='__main__':
    out=Path(sys.argv[1])
    with running(SimpleNamespace(host=HERE/'host.py',host_arg=[],out=out)) as (url,_):
        results={r:read_each(url,r) for r in ROUTES}
    (out/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    print(', '.join(results))
