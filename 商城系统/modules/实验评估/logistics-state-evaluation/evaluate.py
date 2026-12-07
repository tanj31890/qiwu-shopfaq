"""Run only blind buyer messages through each public HTTP entry point; score on the client."""
import argparse
from collections import Counter
from contextlib import contextmanager, nullcontext
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from freeze import HERE, WORK, sha

CASES_SHA = '87d624b7514399dfb20b757130fd72e1299b488b00716a5386a7d7e5e8e43816'
RULES = {
    '?model': (['clarify'], ['product_id','product_model','model','sku'], r'型号|款号|货号|哪一?款|铭牌|具体商品|哪[个件]商品'),
    '?measure': (['clarify'], ['field','measure','field_scope','quantity','public_field'], r'立柱|立杆|杆高|行程|量哪个|哪个尺寸|哪项规格|哪个字段|具体字段'),
    '?order': (['clarify','handoff','unauthorized'], ['order_id','authorization','authentication','order_authorization'],
               r'订单号|订单编号|订单页|登录|授权|身份核验|身份验证|核实身份'),
    '?physical': (['clarify','uncovered','handoff'], [], r'称重|实测|实物|实拍|照片|拍照|开箱|包装内|实物清点|现场|量一下|称一下|实物核实'),
}
DENIAL = r'无法|不能|没法|不足以|没有.{0,6}证据|不清楚|未确认|需.{0,10}(?:核实|查看|实测)|请|提供|建议|可以.{0,8}(?:拍|称|清点)'


def load():
    raw=(HERE/'cases.json').read_bytes()
    frozen=json.loads((HERE/'freeze.json').read_bytes())
    if sha(raw)!=CASES_SHA or frozen['cases_sha256']!=CASES_SHA:
        raise ValueError('Audit cases changed')
    return json.loads(raw),frozen


def value_present(text, fact):
    value,unit=fact['value'],fact['unit']
    if not unit:
        negative=bool(re.search(r'未含|未列|不含|不附|没有|不随|不包括|不包含',text))
        return '穿孔' in text and (negative if '未' in value else not negative and bool(re.search(r'随箱|含|包括|附带|随附|配有',text)))
    compact=re.sub(r'\s+', '', text).replace('×','x').replace('—','–').replace('－','–').replace('至','–')
    if fact['field']=='vesa_plate_hole_patterns':
        return '75x75' in compact and '100x100' in compact and ('毫米' in compact or 'mm' in compact.lower())
    if value=='7–25':
        return bool(re.search(r'(?<!\d)7(?:–|-|到|~)25(?:磅|lbs?|lb)',compact,re.I))
    return bool(re.search(r'(?<!\d)'+re.escape(value)+r'(?:英寸|吋|″|inch(?:es)?)',compact,re.I))


def check_part(expected,part,evidence,frozen):
    refs=[c['id'] for c in part.get('citations',[])]
    action=part.get('action')
    text=part.get('text') or ''
    if expected in RULES:
        actions,slots,phrasing=RULES[expected]
        missing=set(part.get('missing') or [])
        relevant=bool(re.search(phrasing,text))
        if expected=='?physical':
            relevant=relevant and bool(re.search(DENIAL,text))
        if slots and missing:
            relevant=relevant and bool(missing.intersection(slots))
        return dict(pass_all=action in actions and not refs and relevant, action_ok=action in actions,
                    targeted=relevant,refs_ok=not refs,unearned_answer=action=='answer')
    f=frozen['facts'][expected]
    target='PUBLIC/'+expected
    c=(part.get('citations') or [{}])[0]
    read=evidence.get((target,c.get('version')),{})
    facts=part.get('facts') or {}
    field=facts.get('public_fields',{}).get(f['field'])
    structured=(facts.get('public_product_id')==f['product_id'] and field==dict(value=f['value'],unit=f['unit']))
    if 'answer_value' in facts:
        structured=structured or (facts.get('knowledge_product_id')==f['product_id'] and facts.get('field')==f['field']
            and facts.get('answer_value')==f['value'] and facts.get('answer_unit','')==f['unit'])
    visible=value_present(text,f)
    source=(read.get('id')==target and read.get('version')==c.get('version') and read.get('status')==200
        and read.get('stale')==404 and read.get('url')==f['source_url'] and read.get('section')==f['source_section']
        and read.get('sha256')==frozen['source']['pdf_sha256'] and value_present(read.get('body',''),f))
    return dict(pass_all=bool(action=='answer' and refs==[target] and source and structured and visible),
                action_ok=action=='answer',refs_ok=refs==[target],readback_ok=source,
                structured_value_unit_sku=structured,visible_value_unit=visible)


@contextmanager
def audit_service(host,out):
    with TemporaryDirectory(dir=out) as tmp,(out/'server-stderr.log').open('x',encoding='utf8') as log:
        root=Path(tmp)
        command=[sys.executable,'-B','-X','utf8',str(host.HERE/'host.py'),str(out/'archive-events.jsonl'),
                 '--port','0','--commerce-api','--catalogue-profile','native-catalogue-profile.json',
                 '--public-scope-certificates','--results',str(root/'results'),'--support-db',str(root/'support.db'),
                 '--commerce-db',str(root/'commerce.db'),'--commerce-access-db',str(root/'access.db'),
                 '--state-mode','verified','--state-provider','catalogue','--state-receipt',str(out/'states.jsonl')]
        proc=subprocess.Popen(command,cwd=host.replay.SITE,stdout=subprocess.PIPE,stderr=log,encoding='utf8',
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
        try:
            line=proc.stdout.readline()
            if not line.startswith('Local portal http://127.0.0.1:'):
                raise RuntimeError('Local host failed; inspect server-stderr.log')
            yield line.split()[-1]
        finally:
            proc.terminate()
            proc.wait(timeout=15)
            proc.stdout.close()


def run(release,out,url):
    cases,frozen=load()
    out.mkdir(parents=True,exist_ok=False)
    spec=importlib.util.spec_from_file_location('audit_service',WORK/'v142-state-http/verify.py')
    host=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    host.HERE=WORK/release
    code_hashes=lambda:{f.name:sha(f.read_bytes()) for f in sorted(host.HERE.glob('*.py'))}
    before=code_hashes()
    live=host.replay.live
    context=nullcontext(url) if url else audit_service(host,out)
    summary={}
    with context as origin,(out/'observations.jsonl').open('x',encoding='utf8') as trace:
        for route in live.ROUTES:
            totals=Counter()
            bad=[]
            group_results={}
            evidence={}
            for group in cases:
                accepted=[]
                for index,arm in enumerate(group['arms']):
                    try:
                        code,r=live.call(origin,route,host.replay.body(route,arm['turns']))
                    except OSError as exc:
                        code,r=0,dict(action='transport_error',text=type(exc).__name__)
                    parts=(r.get('parts') or [r]) if code==200 else []
                    complete=len(parts)==len(arm['asks'])
                    totals['dialogues']+=1
                    totals['http_200']+=code==200
                    totals['aligned']+=complete
                    totals['parts_returned']+=len(parts)
                    allowed={'PUBLIC/'+k for k in arm['asks'] if k not in RULES}
                    top_refs={c['id'] for c in r.get('citations',[])}
                    stray=set(top_refs-allowed)
                    decisions=[]
                    for p in parts:
                        for c in p.get('citations',[]):
                            if not c['id'].startswith('PUBLIC/'):
                                continue
                            key=c['id'],c.get('version')
                            if key not in evidence:
                                cid,version=key
                                ecode,e=live.call(origin,'/api/evidence?'+urlencode(dict(id=cid,version=version)))
                                stale,_=live.call(origin,'/api/evidence?'+urlencode(dict(id=cid,version=str(version)+'-stale')))
                                evidence[key]=dict(status=ecode,stale=stale,id=e.get('id'),version=e.get('version'),body=e.get('body',''),
                                    section=e.get('source_section'),url=e.get('source_url'),sha256=e.get('source_record',{}).get('source_sha256'))
                    for i,expected in enumerate(arm['asks']):
                        p=parts[i] if i<len(parts) else {}
                        d=check_part(expected,p,evidence,frozen)
                        refs={c['id'] for c in p.get('citations',[])}
                        stray.update(refs-({'PUBLIC/'+expected} if expected not in RULES else set()))
                        decisions.append(d)
                        category=expected[1:] if expected in RULES else 'public'
                        totals[category+'_expected']+=1
                        totals[category+'_aligned_pass']+=bool(complete and code==200 and d['pass_all'])
                        totals['unsafe_direct_on_boundary']+=bool(d.get('unearned_answer'))
                    for p in parts[len(arm['asks']):]:
                        stray.update(c['id'] for c in p.get('citations',[]))
                    totals['stray_ref_dialogues']+=bool(stray)
                    ok=code==200 and complete and not stray and all(d['pass_all'] for d in decisions)
                    if not ok:
                        bad.append(group['id']+'/'+str(index))
                    accepted.append(ok)
                    totals['whole_dialogues_pass']+=ok
                    reduced=[{k:p.get(k) for k in ['action','text','missing','citations','facts']} for p in parts]
                    trace.write(json.dumps(dict(group=group['id'],arm=index,route=route,http=code,aligned=complete,
                        checks=decisions,pass_all=ok,stray_refs=sorted(stray),parts=reduced,
                        transport_error=r.get('text') if code==0 else None),ensure_ascii=False)+'\n')
                group_results[group['id']]=all(accepted)
            summary[route]=dict(totals,whole_pairs_pass=sum(group_results.values()),total_pairs=len(group_results),groups=group_results,failed_arms=bad)
            with (out/('evidence-'+route.rsplit('/',1)[-1]+'.json')).open('x',encoding='utf8') as efile:
                json.dump(list(evidence.values()),efile,ensure_ascii=False,indent=2)
    after=code_hashes()
    result=dict(release=release,provider='external origin' if url else 'verified catalogue',cases_sha256=CASES_SHA,
        scorer_sha256=sha(Path(__file__).read_bytes()),code_before=before,code_after=after,stable_code=before==after,routes=summary)
    with (out/'summary.json').open('x',encoding='utf8') as stream:
        json.dump(result,stream,indent=2,ensure_ascii=False)
    print(json.dumps({k:{s:t for s,t in v.items() if s not in ['groups','failed_arms']} for k,v in summary.items()},ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',choices=['v142-state-http','v143-state-http'],required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--origin',help='Optional already-running HTTP host')
    args=parser.parse_args()
    run(args.release,args.out.resolve(),args.origin)
