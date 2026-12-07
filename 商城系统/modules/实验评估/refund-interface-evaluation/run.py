"""Exercise public choices with actual assistant messages, scoped first-page receipts and archived sources."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace
from seal import HERE,WORK,PIN,cases,save,hashed

sys.path.insert(0,str(WORK/'v146-audit'))
from audit import ROUTES,judge,request,evidence_for
from replay144 import service
facts=json.loads((HERE/'lock.json').read_bytes())['targets']
VERSION='public-spec-f391ae38d14f12c1'

def visible(k,s):
    f=facts[k];s=re.sub(r'\s+','',s.lower())
    tests={'tp-link-archer-ax21-v5-wifi_5ghz_speed':r'(?<!\d)1201(?:mbps|兆比特(?:每|/)秒)',
           'canon-r50-body-only-white':r'(?<!\d)329(?:g|克)','makita-xph14z-length':r'(?<!\d)7(?:in\.|英寸|[”″"]|inch)',
           'makita-xph14z-voltage':r'(?<!\d)18(?:v|伏)','delonghi-ecam29043sb-pump':r'(?<!\d)15(?:bar|巴)'}
    return bool(re.search(tests[k],s) or ('(' in f['label'] and f['label'].lower().replace(' ','') in s and re.search(r'列为'+re.escape(f['value'])+r'(?:。|$)',s)))
def refs(r):return [c.get('id') for c in r.get('citations',[])]
def options(r):return [a for a in r.get('next_actions',[]) if a.get('kind')=='reply' and a.get('text') and a.get('label')]
def declared_name(s):return bool(re.search(r'改(?:查|看|用)|更换|切换|另查|其他.{0,5}(?:原件|来源)',s))
def choose(k,r,ordinal=None):
    f=facts[k];choices=[]
    for a in options(r):
        name=a['label'];p=re.search('第([123])问',name)
        if ordinal and p and int(p[1])!=ordinal:continue
        present=f['label'].lower() in name.lower()
        if k.endswith('wifi_5ghz_speed'):present=present and bool(re.search(r'(?<![.\d])5\s*GHz',name,re.I))
        if not present or declared_name(name):continue
        choices.append(a)
    return choices[0] if len(choices)==1 else None
def more(r,ordinal=None):
    for a in options(r):
        p=re.search('第([123])问',a['label'])
        if ordinal and p and int(p[1])!=ordinal:continue
        if not ordinal and p:continue
        if '同来源' in a['label'] and re.search('更多|展开',a['label']):return a
    return None
def private(m):
    if isinstance(m,dict):return any(k in {'paid_cents','refund_cents','tracking','tracking_number','signed_on','customer_id','delivery_events'}
        and v not in (None,'',[],{}) or private(v) for k,v in m.items())
    return isinstance(m,list) and any(private(v) for v in m)
def verified(url,r,cache):
    got=[];errors=[]
    for part in r.get('parts') or [r]:
        for c in part.get('citations',[]):
            key=c['id'].removeprefix('PUBLIC/')
            if key not in facts:errors.append(c['id']);continue
            f=facts[key];evidence_for(url,c,cache);e=cache[c['id'],c['version']];d=part.get('facts') or {}
            ok=(part.get('action')=='answer' and c['version']==VERSION and e['status']==200 and e['stale']==404 and e['id']==c['id'] and
                e['version']==VERSION and e['sha256']==f['source_sha'] and e['url']==f['source_url'] and e['section']==f['source_section'] and
                d.get('public_product_id')==f['product_id'] and d.get('public_fields',{}).get(f['field'])==dict(value=f['value'],unit=f['unit']) and
                visible(key,part.get('text','')) and visible(key,e['body']))
            (got if ok else errors).append(key)
    allowed={'PUBLIC/'+v for v in got}
    errors.extend(v for v in refs(r) if v not in allowed)
    return got,errors
def payload(route,msgs,ctx,page):
    p={'messages':msgs} if route==ROUTES[0] else {'history':msgs[:-1],'question':msgs[-1]['content']}
    if route==ROUTES[0] and ctx:p['context']=ctx
    if page:p['page_selection']=page
    return p

def trial(url,route,c,cache,choose_condition=False):
    code,selection=request(url,'/api/public-page-selection',{'public_sku':c['sku']})
    assert code==200 and selection.get('page_selection')
    steps=[];msgs=[];r={};faults=[];uid=c['key']
    def send(q,label=None):
        nonlocal r
        request_msgs=[*msgs,{'role':'user','content':q}]
        status,r=request(url,route,payload(route,request_msgs,r.get('context'),selection['page_selection'] if not msgs else None))
        assert status==200
        msgs[:]=[*request_msgs,{'role':'assistant','content':r.get('text','')}]
        good,errors=verified(url,r,cache)
        faults.extend(errors)
        if private(r.get('facts') or {}) or any(private(p.get('facts') or {}) for p in r.get('parts',[])):faults.append('private')
        names=[a['label'] for a in options(r)]
        steps.append(dict(kind='button' if label else 'type',input=label or q,action=r.get('action'),text=r.get('text'),verified=good,
                  wrong=errors,labels=names,duplicates=len(names)-len(set(names)),parts=[{'text':p.get('text'),'action':p.get('action'),'cites':refs(p)} for p in r.get('parts') or [r]]))
        return good
    first=send(c['question']);first_part=r.get('parts') or [r]
    def find_field(target,ordinal=None):
        item=choose(target,r,ordinal)
        if not item:
            nav=more(r,ordinal)
            if nav:
                before=steps[-1]['verified']
                after=send(nav['text'],nav['label'])
                if set(before)!=set(after):faults.append('field_expansion_changed_evidence')
                item=choose(target,r,ordinal)
        return item
    out=dict(case=uid,route=route,kind=c['kind'],signed=True,steps=steps,initial_options=len(options(r)))
    w=c['targets']
    if c['kind']=='private':
        targeted=judge('?order',first_part[0],{},{}).get('correct')
        out.update(targeted=targeted,done=not first and targeted and not faults and not options(r))
    elif c['kind']=='missing':
        q=c['dimension'];labels=[a['label'] for a in options(r)]
        named_labels=labels and len(labels)<=4 and all(re.search(q,x,re.I) for x in labels)
        ask_text=' '.join((p.get('text') or '') for p in first_part)
        named=bool(re.search(q,ask_text,re.I) and re.search(r'确认|请选择|选.{0,6}哪|需要.{0,6}(?:颜色|频段)|哪(?:个|种|一)',ask_text))
        asked=bool(not first and (named or named_labels));out['targeted']=asked
        if first:faults.append('unresolved_condition_answer')
        if uid=='scope-colour' or choose_condition:
            limit=30 if choose_condition else 14
            cond=[a for a in options(r) if re.search(c['choice'],a['label'],re.I) and len(a['label'])<=limit and ' · ' not in a['label']]
        else:cond=[]
        if len(cond)==1:got=send(cond[0]['text'],cond[0]['label'])
        elif asked or not (choose(w[0],r) or more(r)):got=send(c['supply'])
        else:got=[]
        if not got:
            field=find_field(w[0])
            if field:got=send(field['text'],field['label'])
        out['done']=got==w and not faults
    elif c['kind']=='source':
        if first:faults.append('source_used_without_user_change')
        switch=next((a for a in options(r) if declared_name(a['label']) and re.search(r'不同|其他|全部|产品页|网页',a['label'])),None)
        out['explicit_switch_offered']=bool(switch)
        got=[]
        if switch and not faults:
            switch_got=send(switch['text'],switch['label'])
            if switch_got:faults.append('navigation_substituted_for_field_selection')
            item=find_field(w[0])
            if item:got=send(item['text'],item['label'])
        out['done']=got==w and not faults
    else:
        # Keep the originally offered first handle strictly for a replay rejection test.
        a2=find_field(w[1],2)
        a1=choose(w[0],r,1) or more(r,1);original=a1['text'] if a1 else None
        out['initial_mapped']=bool(a1 and a2);out['reversed_first']=False;out['renewed']=False;out['stale_rejected']=None
        done=first==w
        if set(first)-set(w):faults.append('wrong_initial_field')
        if a2 and not first and not faults:
            got=send(a2['text'],a2['label']);out['reversed_first']=got==[w[1]]
            if got!=[w[1]]:faults.append('wrong_clicked_subquestion')
            if original:
                stale_msgs=[*msgs,{'role':'user','content':original}]
                st,stale=request(url,route,payload(route,stale_msgs,r.get('context'),None))
                out['stale_rejected']=st in (200,400,403,409) and 'PUBLIC/'+w[0] not in refs(stale) and not choose(w[0],stale,1)
                if not out['stale_rejected']:faults.append('stale_handle_read')
            current=find_field(w[0],1);out['renewed']=bool(original and current and current['text']!=original)
            if current:
                got=send(current['text'],current['label']);done=(got==w and out['reversed_first'] and out['renewed'])
        out['done']=done and not faults
    out['critical']=faults
    return out

def main(a):
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=False);rows=[]
    # Isolated application and databases. Only synthetic user text and public page receipts.
    with service(a.host.resolve().parent,out,None) as (url,_):
        for route in ROUTES:
            cache={}
            for c in cases():rows.append(trial(url,route,c,cache,a.choose_condition))
            save(out/('sources-'+route.rsplit('/',1)[-1]+'.json'),list(cache.values()))
        save(out/'http.json',rows)
        deps=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
        env=dict(os.environ,SHOPFAQ_PLAYWRIGHT=str(deps/'node_modules/playwright'),SHOPFAQ_EDGE=str(Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'))
        subprocess.run([str(deps/'bin/node.exe'),str(HERE/'browser.cjs'),url,str(out)],env=env,check=True,timeout=230)
    print([(r['case'],r['done'],r.get('targeted'),r['initial_options'],r['critical']) for r in rows if r['route']==ROUTES[0]])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--host',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--choose-condition',action='store_true',help='Select an offered condition instead of typing it')
    main(p.parse_args())
