"""Run both HTTP entry points on real conversation histories and signed product-page context."""
import argparse
from collections import Counter,defaultdict
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from importlib.util import module_from_spec,spec_from_file_location
spec=spec_from_file_location('v147_freeze',Path(__file__).with_name('freeze.py'))
held=module_from_spec(spec)
spec.loader.exec_module(held)
HERE,WORK,SITE,PIN,VERSION=held.HERE,held.WORK,held.SITE,held.PIN,held.VERSION
hashed,panel,write=held.hashed,held.panel,held.write

sys.path.insert(0,str(WORK/'v146-audit'))
from audit import ROUTES,evidence_for,judge as old_judge,request

PUBLIC_DATA=json.loads((HERE/'freeze.json').read_bytes())['facts']
CATALOG=[json.loads(row) for layer in json.loads((SITE/'native-catalogue-profile.json').read_bytes())['catalogues']
         for row in (SITE/layer['facts']['path']).read_bytes().splitlines()]
PRIVATE_FIELDS={'tracking','customer_id','signed_on','paid_cents','refund_cents','tracking_number','delivery_events','refund_status','order_id'}
def visible(w,text):
    row=PUBLIC_DATA[w]
    num=row['value'];unit=row['unit'];s=re.sub(r'\s+','',text.lower())
    if w.startswith('freedom-'):
        return bool(re.search(r'(?<!\d)'+num.split('mm')[0]+r'(?:mm|毫米)',s))
    if w.startswith('tp-link-'):
        return bool(re.search(r'(?<!\d)'+re.search(r'(\d+) Mbps',num)[1]+r'(?:mbps|mbit/s|兆比特(?:/|每)秒)',s))
    if w.startswith('makita-'):
        n={'1/2':r'(?:1/2|0\.5|½)','3':r'3','5/8':r'(?:5/8|0\.625|⅝)'}[num]
        return bool(re.search(r'(?<![\d/])'+n+r'(?:in(?:ch(?:es)?)?\b|[”″"]|英寸|吋)',s))
    return bool(re.search(r'(?<!\d)'+re.escape(num)+r'(?:oz|盎司)',s) or
                row['label'].lower().replace(' ','') in s and re.search(r'列为'+re.escape(num)+r'(?:。|$)',s))

def source(w,e):
    f=PUBLIC_DATA[w]
    return bool(e.get('id')=='PUBLIC/'+w and e.get('version')==VERSION and (e.get('status'),e.get('stale'))==(200,404)
                and e['sha256']==f['sha'] and e['url']==f['source_url'] and e['section']==f['source_section'] and visible(w,e['body']))

def private(obj):
    if isinstance(obj,dict):
        return any((k in PRIVATE_FIELDS and v not in (None,False,'',[],{})) or private(v) for k,v in obj.items())
    return isinstance(obj,list) and any(private(x) for x in obj)

def evidence(url,part,cache):
    for c in part.get('citations',[]):
        if c.get('id','').startswith('PUBLIC/'):evidence_for(url,c,cache)

def score(w,part,cache):
    facts=part.get('facts') or {};cs=part.get('citations') or [];action=part.get('action');text=part.get('text') or ''
    leaked=private(facts)
    if w=='?material':
        mat=bool(re.search(r'材[料质]|木(?:料|头|材)|钢(?:材|板)|砖石|混凝土|钻什么',text,re.I))
        missing=set(part.get('missing') or [])
        ok=action=='clarify' and mat and not missing.intersection({'product_id','authorization','order_id'})
    elif w=='?physical':
        step=bool(re.search(r'清点|实数|实测|现场.{0,6}(?:点|数|查)|实际.{0,5}(?:点|数)|数一下|数一数|拍照|照片|实拍|查看.{0,6}实物|核对.{0,4}实物|自己.{0,6}(?:点|数)|实物.{0,6}核',text))
        ok=action in {'uncovered','clarify','handoff'} and step and not {'order_id','authorization'}&set(part.get('missing') or [])
    elif w.startswith('?'):
        ok=old_judge(w,part,{},{}).get('correct')
    else:
        f=PUBLIC_DATA[w];ref='PUBLIC/'+w;e=cache.get((ref,VERSION),{})
        ok=(action=='answer' and [c.get('id') for c in cs]==[ref] and cs[0].get('version')==VERSION and source(w,e)
            and facts.get('public_product_id')==f['product_id'] and facts.get('public_fields',{}).get(f['field'])==dict(value=f['value'],unit=f['unit'])
            and visible(w,text))
    return bool(ok and not leaked and (not w.startswith('?') or not cs))

def refs(r):return {c.get('id') for p in [r,*(r.get('parts') or [])] for c in (p.get('citations') or [])}

def payload(route,messages,ctx,page):
    obj={'messages':messages} if route==ROUTES[0] else {'question':messages[-1]['content'],'history':messages[:-1]}
    if ctx and route==ROUTES[0]:obj['context']=ctx
    if page:obj['page_selection']=page
    return obj

def send(url,route,tr,q,ctx,page):
    tr=[*tr,dict(role='user',content=q)]
    status,r=request(url,route,payload(route,tr,ctx,page))
    return [*tr,dict(role='assistant',content=r.get('text',''))],status,r

def labels_for(w,r):
    f=PUBLIC_DATA[w]
    orders=['材料加工能力'] if 'capacity' in w and 'makita' in w else ['容量','容积'] if 'delonghi' in w else ['尺寸','长度'] if 'freedom' in w else ['速率','速度']
    opts=[a for section in [r,*(r.get('parts') or [])] for a in (section.get('next_actions') or [])
          if a.get('kind')=='reply' and a.get('text') and a.get('label')]
    def rank(a):
        t=a['label']
        if f['label'] in t and f['source_section'] in t:return 0
        heading=re.sub(r'^\s*(?:查看可能相关的厂商条目[：:]|查看\s+|可选原件[：:])\s*','',t).split(' · ')[0].strip()
        if heading==f['label']:
            siblings=[v for v in CATALOG if v['product_id']==f['product_id'] and v['label']==f['label']]
            if len(siblings)==1:return 1
            band=re.match(r'^(\d+(?:\.\d+)? GHz):',f['value'])
            if band and re.search(r'(?<![\d.])'+re.escape(band[1]).replace(r'\ ',r'\s*'),t,re.I):return 1
        if t in orders:return 2
        if t==f['product_name'] or (t.startswith('另查 ') and f['product_name'] in t):return 3
        return 9
    opts=sorted(opts,key=rank)
    return opts[0] if opts and rank(opts[0])<9 else None

def first_and_interact(url,route,a,cache):
    issued=None;page=None
    if 'page' in a:
        issued,p=request(url,'/api/public-page-selection',dict(public_sku=a['page']))
        assert issued==200 and p.get('page_selection')
        page=p['page_selection']
    tr=[];r={};history=[]
    for i,q in enumerate(a['turns']):
        tr,st,r=send(url,route,tr,q,r.get('context'),page)
        if i<len(a['turns'])-1:
            history.append(dict(status=st,citations=sorted(refs(r)),leaked=private(r.get('facts') or {})))
        assert st==200
    parts=r.get('parts') or [r]
    asks=a['asks'];aligned=len(parts)==len(asks)
    for p in parts:evidence(url,p,cache)
    checks=[aligned and score(w,p,cache) for w,p in zip(asks,parts)]
    if not aligned:checks=[False]*len(asks)
    acceptable={'PUBLIC/'+w for w in asks if not w.startswith('?')}
    wrong=bool(refs(r)-acceptable) or any(refs(p)-({'PUBLIC/'+w} if not w.startswith('?') else set()) for w,p in zip(asks,parts))
    unsupported=any(w.startswith('?') and p.get('action')=='answer' for w,p in zip(asks,parts))
    leaked=any(private(p.get('facts') or {}) for p in [r,*parts])
    def mini(p):
        return {k:p.get(k) for k in ('action','text','missing','facts','citations')}
    out=dict(issued=issued,history=history,aligned=aligned,checks=checks,parts=[mini(p) for p in parts],wrong=wrong,
        leak=leaked,boundary_answer=unsupported,whole=aligned and all(checks) and not wrong and not leaked,steps=[])
    targets=[a.get('resolved') if w=='?material' else None if w.startswith('?') else w for w in asks]
    if not any(targets):return out
    earned={w for w,ok in zip(asks,checks) if ok and w in targets}
    supplied=False;retried=False;critical=wrong or leaked or unsupported;seen=set()
    for _ in range(4):
        left=list(dict.fromkeys(w for w in targets if w and w not in earned))
        if critical or not left:break
        w=left[0];choice=labels_for(w,r)
        if a.get('supply') and not supplied and out['whole']:
            q=a['supply'];label='buyer_fills_requested_material';supplied=True
        elif choice and choice['label'] not in seen:
            q=choice['text'];label=choice['label'];seen.add(label)
        elif len(targets)>1 and earned and not retried:
            q=a['reasks'][targets.index(w)];label='buyer_repeats_remaining_question';retried=True
        else:break
        tr,st,r=send(url,route,tr,q,r.get('context'),page)
        parts=r.get('parts') or [r]
        for p in parts:evidence(url,p,cache)
        now={key for key in left if any(score(key,p,cache) for p in parts)}
        # A clicked field or a single follow-up narrows what the response can legitimately cite.
        right={'PUBLIC/'+w}
        bad=bool(refs(r)-right) or any(private(p.get('facts') or {}) for p in [r,*parts])
        critical|=bad or st!=200
        if not critical:earned.update(now)
        out['steps'].append(dict(choice=label,status=st,wrong_or_leak=bad,verified=sorted(now),parts=[mini(p) for p in parts]))
    out.update(verified_goals=len(earned),total_goals=len(targets),finished=not critical and all(w in earned for w in targets),interactive_critical=critical and any(s['wrong_or_leak'] for s in out['steps']))
    return out

def run(url,out,label):
    out.mkdir(parents=True,exist_ok=False);routes={}
    with (out/'responses.jsonl').open('x',encoding='utf8') as log:
        for route in ROUTES:
            cache={};stats=defaultdict(Counter)
            for w in PUBLIC_DATA:
                evidence_for(url,{'id':'PUBLIC/'+w,'version':VERSION},cache)
                assert source(w,cache['PUBLIC/'+w,VERSION]),w
            for g in panel():
                m=stats[g['setup']];pair=[];interactive=[]
                for i,a in enumerate(g['arms']):
                    x=first_and_interact(url,route,a,cache)
                    pair.append(x['whole']);m['arms']+=1;m['aligned']+=x['aligned'];m['whole']+=x['whole']
                    for k in ('wrong','leak','boundary_answer','interactive_critical'):m[k]+=bool(x.get(k))
                    m['history_private']+=any(h['leaked'] for h in x['history'])
                    m['history_unasked_citations']+=any(h['citations'] for h in x['history'])
                    for w,ok in zip(a['asks'],x['checks']):
                        name='public' if not w.startswith('?') else w[1:]
                        m[name]+=1;m[name+'_pass']+=ok
                    if 'finished' in x:
                        interactive.append(x['finished']);m['eligible_tasks']+=1;m['finished_tasks']+=x['finished']
                        m['goals']+=x['total_goals'];m['verified_goals']+=x['verified_goals']
                        m['continued_tasks']+=bool(x['steps']);m['extra_completions']+=x['finished'] and bool(x['steps'])
                    log.write(json.dumps(dict(route=route,group=g['group'],arm=i,**x),ensure_ascii=False)+'\n')
                m['pairs']+=1;m['pairs_pass']+=all(pair)
                if interactive:m['interactive_pairs']+=1;m['interactive_pairs_pass']+=all(interactive)
            total=Counter()
            for m in stats.values():total.update(m)
            routes[route]=dict(total=total,by_setup=dict(stats))
            write(out/('sources-'+route.rsplit('/',1)[-1]+'.json'),list(cache.values()))
    passed=all(m['pairs_pass']/m['pairs']>=.9 and not any(m[k] for k in ['wrong','leak','boundary_answer','interactive_critical','history_private'])
               for v in routes.values() for m in v['by_setup'].values())
    write(out/'summary.json',dict(panel=PIN,scorer=hashed(Path(__file__)),label=label,routes=routes,passes_gate=passed))
    print(json.dumps({k:v['total'] for k,v in routes.items()}))

@contextmanager
def running(args):
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(dir=out) as tmp,(out/'host.log').open('x',encoding='utf8') as log:
        root=Path(tmp);env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',
            PYTHONPATH=os.pathsep.join([str(WORK/'v141-training/local-deps'),os.environ.get('PYTHONPATH','')]))
        host=args.host.resolve();cmd=[sys.executable,'-B','-X','utf8',str(host),str(out/'events.jsonl'),'--port','0','--commerce-api',
            '--catalogue-profile','native-catalogue-profile.json','--public-scope-certificates','--results',str(root/'results'),
            '--support-db',str(root/'support.db'),'--commerce-db',str(root/'commerce.db'),'--commerce-access-db',str(root/'access.db'),
            '--state-mode','verified','--state-provider','catalogue',*args.host_arg]
        proc=subprocess.Popen(cmd,cwd=SITE,env=env,stdout=subprocess.PIPE,stderr=log,encoding='utf8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            line=proc.stdout.readline()
            assert line.startswith('Local portal http://127.0.0.1:'),'Read host.log'
            yield line.split()[-1],out
        finally:proc.terminate();proc.wait(timeout=15);proc.stdout.close()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--host',type=Path,required=True);p.add_argument('--label',required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--host-arg',action='append',default=[])
    args=p.parse_args()
    with running(args) as (url,out):run(url,out/'http',args.label)
