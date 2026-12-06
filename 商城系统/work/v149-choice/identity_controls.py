from verify_catalogue import *
from source_switch import evidence
pro=[
('tp-link-archer-ax55','网页上选的是普通版，我其实要查 Archer AX55 Pro 的无线速率。请只按 Pro 的规格。'),
('tp-link-archer-ax55','我问的是 TP-Link Archer AX55 Ultra，无线速度最大多少 Mbps？'),
('v117-canon-eos-r50','我咨询 Canon EOS R50 Max 那个版本的机身重量，厂商怎么标？'),
('tp-link-archer-ax55','这台路由器的无线速度是多少？我还没决定查哪一个频带。'),
]
with running(SimpleNamespace(host=HERE/'host.py',host_arg=[],out=Path(sys.argv[1]))) as (url,out):
    rows=[]
    for route in ROUTES:
        for sku,q in pro:
            _,p=request(url,'/api/public-page-selection',dict(public_sku=sku))
            r=ask(url,route,[q],p['page_selection']);actions=[a['label'] for a in r.get('next_actions',()) if a.get('text','').startswith('选择厂商资料〔')]
            rows.append(dict(route=route,q=q,text=r.get('text'),actions=actions,refs=evidence(url,r)))
    (out/'result.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
    for i,r in enumerate(rows):print(r['route'],r['text'],r['actions'])
    assert all(not r['refs'] and (('5 GHz' in r['actions']) if i%len(pro)==3 else not r['actions']) for i,r in enumerate(rows))
