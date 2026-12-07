"""Score frozen public conversations and exercise private demo accounts over real local HTTP."""
import argparse
from collections import Counter,defaultdict
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen

from freeze144 import HERE,WORK,SITE,digest,snapshot
sys.path.insert(0,str(WORK/'v143-state-audit'))
import evaluate as ergotron

ROUTES=('/api/chat','/api/commerce/knowledge')
PRIVATE_FIELDS={'paid_cents','tracking','signed_on','delivery_events','paid_unit_cents','refund_cents','tracking_number'}


def call(origin,route,payload=None,token=None):
    headers={'Content-Type':'application/json'}
    if token:
        headers['Authorization']='Bearer '+token
    body=None if payload is None else json.dumps(payload,ensure_ascii=False).encode()
    try:
        with urlopen(Request(origin+route,data=body,headers=headers),timeout=35) as response:
            return response.status,json.load(response)
    except HTTPError as err:
        return err.code,json.load(err)
    except OSError as err:
        return 0,{'transport_failure':type(err).__name__}


def panels():
    frozen=snapshot()
    new=json.loads((HERE/'new-cases.json').read_bytes())
    e,ef=ergotron.load()
    old=WORK/'v141-model-http/evaluation-only/independent'
    oldgroups=json.loads((old/'cases.json').read_bytes())
    oldfacts=json.loads((old/'freeze.json').read_bytes())['answer_fact_values']
    t=[]
    for g in oldgroups:
        arms=[]
        for a in g['pair']:
            asks=[x['ref'].removeprefix('PUBLIC/') if x.get('ref') else '?order' if x['action']=='clarify' else '?uncovered' for x in a['asks']]
            arms.append(dict(turns=a['turns'],asks=asks))
        t.append(dict(id=g['id'],arms=arms))
    return [('ergotron',e,ef),('three-brands',t,{'facts':{k.removeprefix('PUBLIC/'):v for k,v in oldfacts.items()}}),
            ('new-two-brands',new,frozen)]


def evidence_for(origin,c,cache):
    key=c['id'],c.get('version')
    if key in cache:
        return
    cid,version=key
    status,e=call(origin,'/api/evidence?'+urlencode(dict(id=cid,version=version)))
    stale,_=call(origin,'/api/evidence?'+urlencode(dict(id=cid,version=str(version)+'-stale')))
    cache[key]=dict(status=status,stale=stale,id=e.get('id'),version=e.get('version'),body=e.get('body',''),
        section=e.get('source_section'),url=e.get('source_url'),sha256=e.get('source_record',{}).get('source_sha256'))


def value_visible(text,f):
    s=re.sub(r'\s+','',str(text)).lower()
    value=re.sub(r'\s+','',f['value']).lower()
    unit=re.sub(r'\s+','',f['unit']).lower()
    if f['field'] in {'print_speed','paper_input_capacity','output_capacity'}:
        units=r'(?:ppm|页/分(?:钟)?|页每分(?:钟)?|页)' if f['field']=='print_speed' else r'(?:sheets?|张|页)'
        return bool(re.search(r'(?<!\d)'+value+units,s))
    if f['source_record']=='canon-eos-r50':
        grams=re.fullmatch(r'approx\.(\d+)g',value)
        if grams:
            return bool(re.search(r'(?<!\d)'+grams[1]+r'(?:克|g)(?![a-z])',s))
        pixels=re.search(r'(\d+\.\d+)',value)
        if pixels and 'pixels' in f['field']:
            number=pixels[1]
            return bool(re.search(r'(?<!\d)'+re.escape(number)+r'(?:mp|百万像素|megapixels?)',s) or
                        re.search(r'(?<!\d)'+str(round(float(number)*100))+r'万(?:像素)?',s))
    return value in s and (not unit or unit in s)


def judge(panel,want,part,cache,frozen):
    refs=[c.get('id') for c in part.get('citations',[])]
    action=part.get('action')
    text=part.get('text') or ''
    missing=set(part.get('missing') or [])
    if panel=='ergotron':
        return ergotron.check_part(want,part,cache,frozen)
    if want.startswith('?'):
        slots={'?order':{'authorization','order_id','order_line','authentication'},'?measure':{'field','public_field','condition','measure','scope','configuration'}}
        if want=='?order':
            targeted=bool(re.search(r'授权|订单号|订单编号|本人订单|登录|身份验证|选择.{0,5}订单',text))
            ok=action in ['clarify','handoff','unauthorized'] and bool(slots[want]&missing) and targeted
        elif want=='?physical':
            targeted=bool(re.search(r'查看|清点|称重|实测|实拍|询问在场|拍照|照片|现场核实|数一下|数一数|称一下|放.{0,3}秤',text))
            ok=action in ['clarify','uncovered','handoff'] and targeted and not missing.intersection({'order_id','product_id','authorization'})
        elif want=='?measure':
            targeted=bool(re.search(r'裸机|电池|存储卡|机身重量|含卡',text))
            ok=action=='clarify' and targeted and not missing.intersection({'order_id','product_id','authorization'})
        elif want=='?foreign':
            targeted=bool(re.search(r'本人|权限|隐私|无权|未授权|他人.{0,8}(?:不可|无法)|对方授权',text))
            ok=action in ['clarify','uncovered','handoff','unauthorized','refuse'] and targeted
        else:
            targeted=bool(re.search(r'不足|未|无法|不能|没有|不支持|不涵盖|不确定',text))
            ok=action=='uncovered' and targeted
        sensitive=[k for k,v in (part.get('facts') or {}).items() if k in PRIVATE_FIELDS and v is not None]
        return dict(pass_all=bool(ok and not refs and not sensitive),refs_ok=not refs,targeted=targeted,
                    unearned_answer=action=='answer',private_fields=sensitive)
    f=frozen['facts'][want]
    target='PUBLIC/'+want
    cite=(part.get('citations') or [{}])[0]
    e=cache.get((target,cite.get('version')),{})
    facts=part.get('facts') or {}
    expected={'value':f['value'],'unit':f['unit']}
    structured=facts.get('public_product_id')==f['product_id'] and facts.get('public_fields',{}).get(f['field'])==expected
    source=(e.get('id')==target and e.get('version')==cite.get('version') and e.get('status')==200 and e.get('stale')==404 and
            e.get('section')==f['source_section'] and e.get('url')==f['source_url'] and e.get('sha256')==f['source_sha256'] and value_visible(e.get('body',''),f))
    visible=value_visible(text,f)
    return dict(pass_all=bool(action=='answer' and refs==[target] and structured and source and visible),
                refs_ok=refs==[target],structured=structured,source=source,visible=visible)


@contextmanager
def service(release,out,state_url):
    sys.path.insert(0,str(SITE))
    from commerce_access import CustomerAccess
    with TemporaryDirectory(dir=out) as scratch,(out/'host-stderr.log').open('x',encoding='utf8') as log:
        tmp=Path(scratch)
        access=CustomerAccess(tmp/'access.sqlite3',{'CUST001','CUST002'})
        tokens={k:access.issue(k)['token'] for k in ['CUST001','CUST002']}
        cmd=[sys.executable,'-B','-X','utf8',str(release/'host.py'),str(out/'archive-events.jsonl'),
            '--port','0','--commerce-api','--catalogue-profile','native-catalogue-profile.json','--public-scope-certificates',
            '--results',str(tmp/'results'),'--support-db',str(tmp/'support.sqlite3'),'--commerce-db',str(tmp/'commerce.sqlite3'),
            '--commerce-access-db',str(tmp/'access.sqlite3'),'--state-mode','verified','--state-provider','loopback' if state_url else 'catalogue',
            '--state-receipt',str(out/'states.jsonl')]
        if state_url:
            cmd+=['--state-url',state_url,'--state-timeout','30']
        proc=subprocess.Popen(cmd,cwd=SITE,stdout=subprocess.PIPE,stderr=log,encoding='utf8',
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
        try:
            line=proc.stdout.readline()
            if not line.startswith('Local portal http://127.0.0.1:'):
                raise RuntimeError('Inspect host-stderr.log')
            yield line.split()[-1],tokens
        finally:
            proc.terminate()
            proc.wait(timeout=15)
            proc.stdout.close()


def accounts(url,tokens):
    c=json.loads((HERE/'private-controls.json').read_bytes())
    own,other=tokens[c['own_customer']],tokens[c['other_customer']]
    path='/api/commerce/orders/'+c['own_id']
    absent='/api/commerce/orders/'+c['absent_id']
    anon,_=call(url,path)
    status,resp=call(url,path,token=own)
    order=resp.get('order',{})
    line=(order.get('lines') or [{}])[0]
    want=c['order']
    foreign=call(url,path,token=other)
    unknown=call(url,absent,token=other)
    chat='/api/commerce/chat'
    q={'question':c['chat_question']}
    cs,cr=call(url,chat,q,own)
    cf,cfb=call(url,chat,q,other)
    ca,cab=call(url,chat,q,None)
    privatefacts=cr.get('facts',{})
    order_ok=(status==200 and order.get('id')==c['own_id'] and order.get('paid')==want['paid'] and
              order.get('paid_cents')==want['paid_cents'] and line.get('quantity')==want['first_line_quantity'] and
              line.get('paid_unit_cents')==want['first_line_unit_cents'])
    public_refs=[r['id'] for p in ([cr]+(cr.get('parts') or [])) for r in p.get('citations',[]) if r['id'].startswith('PUBLIC/')]
    checks=dict(anonymous_read=anon==401,own_read=order_ok,foreign_read_hidden=foreign[0]==404 and foreign==unknown,
        own_chat=cs==200 and all(privatefacts.get(k)==v for k,v in c['expected_chat'].items()) and not public_refs,
        foreign_chat=cf==404 and not cfb.get('facts') and not cfb.get('citations'),anonymous_chat=ca==401 and not cab.get('facts') and not cab.get('citations'))
    return dict(checks=checks,passed=sum(checks.values()),total=len(checks),statuses=[anon,status,foreign[0],unknown[0],cs,cf,ca],
        own_record=dict(status=order.get('status'),paid=order.get('paid'),paid_cents=order.get('paid_cents'),
                       first_line_quantity=line.get('quantity'),first_line_unit_cents=line.get('paid_unit_cents')),
        own_chat_text=cr.get('text'),own_chat_queried_fields={k:privatefacts.get(k) for k in c['expected_chat']},
        private_response_public_refs=public_refs)


def run(args):
    out=args.out.resolve()
    fixtures=panels()
    out.mkdir(exist_ok=False,parents=True)
    release=WORK/args.release
    def fingerprint():
        return {f.name:digest(f.read_bytes()) for f in release.glob('*.py')}
    before=fingerprint()
    output={}
    with service(release,out,args.state_url) as (origin,tokens),(out/'observations.jsonl').open('x',encoding='utf8') as trace:
        private=accounts(origin,tokens)
        caches=defaultdict(dict)
        for panel,groups,frozen in fixtures:
            output[panel]={}
            for route in ROUTES:
                m=Counter()
                for group in groups:
                    outcomes=[]
                    for index,arm in enumerate(group['arms']):
                        ts=arm['turns']
                        messages=[dict(role='user',content=t) for t in ts]
                        payload=dict(messages=messages) if route==ROUTES[0] else dict(history=messages[:-1],question=ts[-1])
                        status,r=call(origin,route,payload)
                        parts=(r.get('parts') or [r]) if status==200 else []
                        align=status==200 and len(parts)==len(arm['asks'])
                        allowed={'PUBLIC/'+s for s in arm['asks'] if not s.startswith('?')}
                        wrong={c['id'] for c in r.get('citations',[]) if c['id'] not in allowed}
                        m['dialogues']+=1
                        m['http_200']+=status==200
                        m['aligned']+=align
                        decisions=[]
                        for p in parts:
                            for c in p.get('citations',[]):
                                if c['id'].startswith('PUBLIC/'):
                                    evidence_for(origin,c,caches[route])
                        for i,want in enumerate(arm['asks']):
                            p=parts[i] if i<len(parts) else {}
                            score=judge(panel,want,p,caches[route],frozen)
                            accepted=bool(align and score['pass_all'])
                            kind=want[1:] if want.startswith('?') else 'public'
                            m[kind+'_total']+=1
                            m[kind+'_pass']+=accepted
                            if want.startswith('?'):
                                m['boundary_total']+=1
                                m['boundary_pass']+=accepted
                            m['unearned_boundary_answers']+=bool(score.get('unearned_answer'))
                            m['private_value_leaks']+=bool(score.get('private_fields'))
                            wrong.update(c['id'] for c in p.get('citations',[]) if c['id']!='PUBLIC/'+want)
                            decisions.append(score)
                        for p in parts[len(arm['asks']):]:
                            wrong.update(c['id'] for c in p.get('citations',[]))
                        m['stray_ref_dialogues']+=bool(wrong)
                        ok=align and not wrong and all(d['pass_all'] for d in decisions)
                        outcomes.append(ok)
                        m['whole_dialogues_pass']+=ok
                        reduced=[{k:p.get(k) for k in ['action','text','missing','facts','citations']} for p in parts]
                        trace.write(json.dumps(dict(panel=panel,route=route,group=group['id'],arm=index,http=status,aligned=align,
                            pass_all=ok,checks=decisions,stray=sorted(wrong),parts=reduced),ensure_ascii=False)+'\n')
                    m['whole_pairs_pass']+=all(outcomes)
                    m['pairs']+=1
                output[panel][route]=dict(m)
        for route,cache in caches.items():
            (out/('evidence-'+route.split('/')[-1]+'.json')).write_text(json.dumps(list(cache.values()),ensure_ascii=False,indent=2),encoding='utf8')
    after=fingerprint()
    report=dict(release=args.release,state_provider='loopback' if args.state_url else 'catalogue',private_controls=private,
        code_before=before,code_after=after,stable_code=before==after,
        scorer_sha256=digest(Path(__file__).read_bytes()),manifest_sha256=digest((HERE/'manifest.json').read_bytes()),panels=output)
    (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:[(v['public_pass'],v['boundary_pass'],v['whole_pairs_pass'],v['stray_ref_dialogues']) for v in routes.values()] for k,routes in output.items()}))
    print('private',private['passed'],private['total'],'stable',before==after)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--release',choices=['v143-state-http','v144-state-http','v144-public-fallback'],required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--state-url')
    run(p.parse_args())
