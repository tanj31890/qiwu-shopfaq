from verify_catalogue import *
sys.path.insert(0,str(WORK/'v149-ux-audit'))
from run import trial,cases,verified,options
with running(SimpleNamespace(host=HERE/'host.py',host_arg=[],out=Path(sys.argv[1]))) as (url,out):
    rows=[]
    for route in ROUTES:
        for case in cases()[:3]:
            data=trial(url,route,case,{})
            rows.append(data)
            print(route,case['key'],data['done'],[(s['action'],s['text'][:80],s['labels'][:4]) for s in data['steps']])
        for sku,question in [('tp-link-archer-ax21-v5','这台路由器的无线速度是多少？我还没决定查哪一个频带。'),('v117-canon-eos-r50','想按原厂规格比较两种颜色。空机身多少克？我还没决定配色。'),('delonghi-ecam29043sb','我只想看说明书。这款机器压力标的多少？不要用产品网页。')]:
            _,p=request(url,'/api/public-page-selection',{'public_sku':sku})
            r=ask(url,route,[question],p['page_selection'])
            rows.append(dict(route=route,sku=sku,question=question,labels=[a['label'] for a in options(r)],text=r.get('text')))
        sku='tp-link-archer-ax21-v5';q=cases()[0]['question']
        _,p=request(url,'/api/public-page-selection',{'public_sku':sku})
        r=ask(url,route,[q],p['page_selection'])
        button=next((a for a in options(r) if a['label']=='5 GHz'),None)
        final=(verified(url,ask(url,route,[q,button['text']]),{}) if button else ([],[]))
        follow=ask(url,route,[q,'我决定查 5 GHz 那一档的厂商无线最高速率。'],p['page_selection'])
        rows.append(dict(route=route,frequency_clicked=final,typed_signed=[a['label'] for a in options(follow)]))
    (out/'results.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
