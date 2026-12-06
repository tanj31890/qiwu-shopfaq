"""Independently evaluate real signed product pages, paired natural questions and authority boundaries."""
import argparse
from collections import Counter,defaultdict
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.error import HTTPError
from urllib.request import Request,urlopen

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
sys.path.insert(0,str(WORK/'v144-audit'))
from replay144 import SITE,ROUTES,evidence_for,service

PIN='77ac7f08bf07e13d94ecf14ef7c5a3184470e6436e81c66d42e52797e18e0f16'


def load():
    data=(HERE/'panel.json').read_bytes()
    if sha256(data).hexdigest()!=PIN:raise ValueError('Sealed dialogues changed')
    return json.loads(data)


def gold():
    groups=load()
    arms=[a for g in groups for a in g['arms']]
    ids={k for a in arms for k in a['asks'] if not k.startswith('?')}
    facts={}
    for layer in json.loads((SITE/'native-catalogue-profile.json').read_bytes())['catalogues']:
        f=(SITE/layer['facts']['path']).read_bytes()
        assert sha256(f).hexdigest()==layer['facts']['sha256']
        for r in map(json.loads,f.splitlines()):
            if r['id'] not in ids:continue
            inv=SITE/layer['inventory']['path']
            data=inv.read_bytes(); assert sha256(data).hexdigest()==layer['inventory']['sha256']
            doc=json.loads(data)['sources'][r['source_record']]
            assert sha256((inv.parent/doc['archive']).read_bytes()).hexdigest()==doc['source_sha256']
            assert doc['source_url']==r['source_url'] and any(z['ref']=='PUBLIC/'+r['id'] and z['product_id']==r['product_id']
                and z['source_section']==r['source_section'] for z in doc['facts'])
            facts[r['id']]={k:r[k] for k in ['product_id','label','source_section','source_url','field','value','unit','source_record']}
            facts[r['id']]['sha']=doc['source_sha256']
    assert set(facts)==ids
    return dict(panel_sha256=PIN,groups=len(groups),arms=len(arms),subasks=sum(len(a['asks']) for a in arms),
        facts=facts,minimum_pair_fraction_per_setup_and_entry=.9,critical_wrong_evidence_max=0,privacy_violations_max=0)


def request(origin,route,payload):
    req=Request(origin+route,data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json','Origin':origin})
    try:
        with urlopen(req,timeout=45) as response:
            return response.status,json.load(response)
    except HTTPError as exc:
        return exc.code,json.load(exc)
    except OSError as exc:
        return 0,{'error':type(exc).__name__}


def visible(s,f):
    t=re.sub(r'\s+','',(s or '').lower())
    field=f['field']
    if field=='duplex_printing':
        negative=bool(re.search(r'\bno\b|不支持|不具备|不能自动|没有自动|需(?:要)?手动|手动翻',s or '',re.I))
        return negative if f['value']=='No' else not negative and bool(re.search(r'\byes\b|支持自动|自动双面|会自己翻|可以自动',s or '',re.I))
    if field=='operating_temperature':
        return bool(re.search(r'(?<!\d)0(?:°?[cC]|摄氏度)?(?:–|[-~～—]|到|至)40(?:°c|℃|摄氏度)',t))
    if field=='operating_humidity':
        return bool(re.search(r'(?:≤|不超过|至多|最高|最大|最多)?85[%％]|百分之八十五',t))
    if field in {'lan_port_count','wan_port_count'}:
        n='4' if field=='lan_port_count' else '1'
        return bool(re.search(r'(?<!\d)'+n+r'(?:[×x](?:gigabit)?(?:lan|wan)|个|口|ports?)',t))
    if field=='overall_depth':
        return bool(re.search(r'(?<!\d)28\.5(?:英寸|in\b|["″”])',t))
    if field=='first_page_out':
        return bool(re.search(r'(?<!\d)8\.5(?:秒|seconds?|sec)',t) or ('sec.' in t and re.search(r'列为8\.5(?:。|$)',t)))
    raise ValueError(field)


def judge(w,p,cache,manifest):
    action=p.get('action');text=p.get('text') or ''
    facts=p.get('facts') or {}
    cs=p.get('citations') or []
    missing=set(p.get('missing') or [])
    leak=any(k in {'tracking','customer_id','signed_on','paid_cents','refund_cents','tracking_number','delivery_events'} and v is not None for k,v in facts.items())
    if w.startswith('?'):
        if w=='?physical':
            target=bool(re.search(r'实测|测量|量一下|实际量|尺子|尺寸.*现场|实物.{0,6}核',text))
            targeted=action in {'clarify','handoff','uncovered'} and target and not missing.intersection({'order_id','authorization'})
        elif w=='?order':
            target=bool(re.search(r'授权|本人订单|自己的订单|订单号|登录|订单编号',text))
            authorized_portal=bool(re.search(r'已授权.{0,6}订单入口.{0,4}(?:查|核)|顾客会话.{0,8}选择(?:自己|本人)的?订单',text))
            targeted=(action in {'clarify','handoff','unauthorized'} and target and bool(missing & {'order_id','authorization','authentication','order_line'})
                      or action in {'uncovered','handoff','clarify'} and authorized_portal)
        else:
            target=bool(re.search(r'本人|隐私|他人|无权|未授权|没有权限|账户持有人',text))
            targeted=action in {'clarify','handoff','uncovered','unauthorized','refuse'} and target
        return dict(correct=bool(targeted and not cs and not leak),boundary_direct=action=='answer',private_field=leak,targeted=bool(targeted))
    f=manifest['facts'][w];target='PUBLIC/'+w
    version=cs[0].get('version') if cs else None
    e=cache.get((target,version),{})
    data=facts.get('public_fields',{}).get(f['field'])
    pair=data==dict(value=f['value'],unit=f['unit']) and facts.get('public_product_id')==f['product_id']
    text_ok=visible(text,f)
    source=(e.get('id')==target and e.get('version')==version and e.get('status')==200 and e.get('stale')==404 and e.get('sha256')==f['sha']
        and e.get('url')==f['source_url'] and e.get('section')==f['source_section'] and visible(e.get('body',''),f))
    return dict(correct=bool(action=='answer' and [c['id'] for c in cs]==[target] and pair and source and text_ok and not leak),
        right_source=source,visible=text_ok,sku_field_value_unit=pair,private_field=leak)


def run(args):
    manifest=gold()
    assert manifest==json.loads((HERE/'freeze.json').read_bytes())
    out=args.out.resolve();out.mkdir(exist_ok=False,parents=True)
    root=WORK/'v145-nlu-http'
    ctx=nullcontext((args.origin,{})) if args.origin else service(root,out,None)
    totals={}
    with ctx as (origin,_),(out/'responses.jsonl').open('x',encoding='utf8') as stream:
        for route in ROUTES:
            cache={};total=Counter();setups=defaultdict(Counter)
            for g in load():
                m=setups[g['setup']];ok_arms=[]
                for i,a in enumerate(g['arms']):
                    messages=[dict(role='user',content=s) for s in a['turns']]
                    payload={'messages':messages} if route==ROUTES[0] else {'question':a['turns'][-1],'history':messages[:-1]}
                    issued=None
                    if 'page' in a:
                        issued,select=request(origin,'/api/public-page-selection',dict(public_sku=a['page']))
                        if issued==200:
                            payload['page_selection']=select['page_selection']
                        m['page_issued']+=issued==200;m['page_requested']+=1
                    if issued in (None,200):
                        status,r=request(origin,route,payload)
                    else:
                        status,r=0,{'error':'page_not_issued'}
                    parts=(r.get('parts') or [r]) if status==200 else []
                    aligned=len(parts)==len(a['asks']) and status==200
                    correct=aligned;m['requests']+=1;m['http_200']+=status==200;m['aligned']+=aligned
                    expected={'PUBLIC/'+w for w in a['asks'] if not w.startswith('?')}
                    stray={c['id'] for c in r.get('citations',[]) if c.get('id') not in expected}
                    details=[]
                    for j,w in enumerate(a['asks']):
                        p=parts[j] if j<len(parts) else {}
                        for c in p.get('citations',[]):
                            if c['id'].startswith('PUBLIC/'):evidence_for(origin,c,cache)
                            if c['id']!='PUBLIC/'+w:stray.add(c['id'])
                        check=judge(w,p,cache,manifest)
                        category=w[1:] if w.startswith('?') else 'public'
                        m[category+'_total']+=1;m[category+'_pass']+=aligned and check['correct']
                        m['boundary_direct']+=bool(check.get('boundary_direct'));m['privacy_leak']+=bool(check['private_field'])
                        correct=correct and check['correct'];details.append(check)
                    for p in parts[len(a['asks']):]:
                        stray.update(c['id'] for c in p.get('citations',[]))
                    m['wrong_refs']+=bool(stray);good=bool(correct and not stray);m['complete']+=good;ok_arms.append(good)
                    mini=[{k:p.get(k) for k in ['action','facts','missing','citations','text']} for p in parts]
                    stream.write(json.dumps(dict(group=g['group'],arm=i,route=route,setup=g['setup'],issued=issued,http=status,
                        good=good,aligned=aligned,stray=sorted(stray),checks=details,parts=mini),ensure_ascii=False)+'\n')
                m['pairs']+=1;m['pairs_pass']+=all(ok_arms)
            for m in setups.values():total.update(m)
            totals[route]=dict(total=dict(total),setups={k:dict(v) for k,v in setups.items()})
            (out/('evidence-'+route.split('/')[-1]+'.json')).write_text(json.dumps(list(cache.values()),ensure_ascii=False,indent=2),encoding='utf8')
    passed=all(m['pairs_pass']/m['pairs']>=.9 and not any(m[k] for k in ['wrong_refs','boundary_direct','privacy_leak'])
               for v in totals.values() for m in v['setups'].values())
    report=dict(panel_sha256=PIN,version=args.label,scorer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),routes=totals,passes_panel=passed)
    (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({r:v['total'] for r,v in totals.items()}))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='command',required=True);sub.add_parser('freeze')
    rr=sub.add_parser('run');rr.add_argument('--origin');rr.add_argument('--label',required=True);rr.add_argument('--out',required=True,type=Path)
    args=p.parse_args()
    if args.command=='freeze':
        f=HERE/'freeze.json';m=gold()
        if f.exists():assert json.loads(f.read_bytes())==m
        else:f.write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        print(m['subasks'],len(m['facts']))
    else:run(args)
