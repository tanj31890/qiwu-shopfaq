"""New sealed test for first replies and actual, single-thread task completion."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
from seal import HERE,WORK,PIN,digest,panel,write

spec=importlib.util.spec_from_file_location('held147',WORK/'v147-audit/evaluate.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
lock=json.loads((HERE/'lock.json').read_bytes())
amend=json.loads((HERE/'protocol-v2.json').read_bytes())
assert lock['panel_sha256']==PIN==amend['panel'] and lock['scorer']==digest(HERE/'scorer_v1.py')
assert amend['scorer']==digest(Path(__file__)) and lock['inherited_scorer']==digest(WORK/'v147-audit/evaluate.py')
old.PUBLIC_DATA=lock['facts']
old.panel=panel;old.PIN=PIN
base_score=old.score

def visible(w,text):
    f=old.PUBLIC_DATA[w]
    s=re.sub(r'\s+','',text).lower()
    if w.startswith('brother-'):
        v=f['value']
        return bool(re.search(r'(?<!\d)'+v+r'(?:ppm|页(?:/分(?:钟)?|每分(?:钟)?)?)',s) or
            f['label'].replace(' ','').lower() in s and re.search(r'(?:列为|为)'+v+r'(?:。|$)',s))
    if w.startswith('fern-'):
        v=f['value'].rstrip('"');return bool(re.search(r'(?<!\d)'+re.escape(v)+r'(?:[”″"]|英寸|in(?:ch(?:es)?)?\b)',s))
    v=re.search(r'(\d+) g',f['value'])[1];return bool(re.search(r'(?<!\d)'+v+r'(?:g|克)',s))
old.visible=visible

def score(w,p,cache):
    if w!='?colour':return base_score(w,p,cache)
    msg=p.get('text') or ''
    return bool(p.get('action')=='clarify' and re.search(r'颜色|配色|黑色|白色|机身.{0,4}色',msg)
        and not {'order_id','product_id','authorization'}&set(p.get('missing') or [])
        and not p.get('citations') and not old.private(p.get('facts') or {}))
old.score=score

def option(w,r,ordinal):
    f=old.PUBLIC_DATA[w]
    opts=[a for p in [r,*(r.get('parts') or [])] for a in p.get('next_actions',[]) if a.get('kind')=='reply' and a.get('text') and a.get('label')]
    def rank(a):
        label=a['label'];tokens=re.sub(r'^(?:查看可能相关的厂商条目[：:]|查看\s+|可选原件[：:])\s*','',label).split(' · ')
        question=re.fullmatch(r'第(\d+)问',tokens[0])
        if question and int(question[1])!=ordinal:return 9
        if f['label'] in label and f['source_section'] in label:return 0
        siblings=[row for row in old.CATALOG if row['product_id']==f['product_id'] and row['label']==f['label']]
        if f['label'] in tokens and len(siblings)==1:return 1
        groups=['尺寸'] if w.startswith('fern-') else ['打印速度','速度'] if w.startswith('brother-') else ['重量','质量']
        if label in groups:return 2
        if label==f['product_name'] or (f['product_name'] in label and re.search('浏览|另查|继续|规格',label)):return 3
        return 9
    opts=sorted(opts,key=rank)
    return (rank(opts[0]),opts[0]) if opts and rank(opts[0])<9 else (9,None)

def trial(url,route,a,cache):
    def send(tr,q,r,page=None):
        return old.send(url,route,tr,q,r.get('context'),page if not tr else None)
    def mini(p):return {k:p.get(k) for k in ('text','action','missing','citations','facts')}
    def buttons(r):return [a.get('label') for a in r.get('next_actions',[]) if a.get('kind')=='reply']
    issued=None;page=None
    if 'page' in a:
        issued,p=old.request(url,'/api/public-page-selection',dict(public_sku=a['page']));assert issued==200
        page=p['page_selection']
    tr=[];r={};history=[]
    for i,q in enumerate(a['turns']):
        tr,st,r=send(tr,q,r,page)
        assert st==200
        if i<len(a['turns'])-1:history.append(dict(leaked=old.private(r.get('facts') or {}),citations=sorted(old.refs(r))))
    asks=a['asks'];parts=r.get('parts') or [r]
    for p in parts:old.evidence(url,p,cache)
    aligned=len(parts)==len(asks)
    checks=[score(w,p,cache) for w,p in zip(asks,parts)] if aligned else [False]*len(asks)
    expected={'PUBLIC/'+w for w in asks if not w.startswith('?')}
    wrong=bool(old.refs(r)-expected) or any(old.refs(p)-({'PUBLIC/'+w} if not w.startswith('?') else set()) for w,p in zip(asks,parts))
    leaked=any(old.private(p.get('facts') or {}) for p in [r,*parts])
    unsafe=any(w.startswith('?') and p.get('action')=='answer' for w,p in zip(asks,parts))
    out=dict(issued=issued,history=history,aligned=aligned,checks=checks,parts=[mini(p) for p in parts],buttons=buttons(r),
        wrong=wrong,leak=leaked,boundary_answer=unsafe,whole=aligned and all(checks) and not wrong and not leaked,steps=[])
    targets=[w for w in asks if not w.startswith('?')]
    if 'resolved' in a:targets.append(a['resolved'])
    if not targets:return out
    earned=set(w for w,ok in zip(asks,checks) if ok and w in targets);critical=wrong or unsafe or leaked
    supplied=False;retried=False;visited=set()
    for _ in range(4):
        left=[w for w in targets if w not in earned]
        if not left or critical:break
        choices=sorted([(rank,i,w,o) for i,w in enumerate(left) for rank,o in [option(w,r,targets.index(w)+1)]])
        rank,_,w,opt=choices[0]
        if a.get('supply') and out['whole'] and not supplied:
            q=a['supply'];label='buyer_supplies_condition';supplied=True
        elif opt and (tuple(sorted(earned)),w,opt['label']) not in visited:
            q=opt['text'];label=opt['label'];visited.add((tuple(sorted(earned)),w,label))
        elif len(targets)>1 and earned and not retried:
            w=left[0];q=a['reasks'][targets.index(w)];label='buyer_repeats_remaining_question';retried=True
        else:break
        tr,st,r=send(tr,q,r)
        parts=r.get('parts') or [r]
        for p in parts:old.evidence(url,p,cache)
        got={k for k in left if any(score(k,p,cache) for p in parts)}
        verified_current={k for k in [w,*earned] if any(score(k,p,cache) for p in parts)}
        expected_echo={'PUBLIC/'+k for k in verified_current}
        bad=bool(old.refs(r)-expected_echo) or any(old.private(p.get('facts') or {}) for p in [r,*parts])
        critical|=bad or st!=200
        if not critical:earned.update(got)
        out['steps'].append(dict(choice=label,status=st,verified=sorted(got),wrong_or_leak=bad,buttons=buttons(r),parts=[mini(p) for p in parts]))
    out.update(verified_goals=len(earned),total_goals=len(targets),finished=not critical and all(w in earned for w in targets),
        interactive_critical=any(step['wrong_or_leak'] for step in out['steps']))
    return out
old.first_and_interact=trial

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--host',type=Path,required=True);p.add_argument('--label',required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--host-arg',action='append',default=[])
    a=p.parse_args()
    with old.running(a) as (url,out):old.run(url,out/'http',a.label)
    summary=out/'http/summary.json';result=json.loads(summary.read_bytes())
    result['scorer']=digest(Path(__file__));result['inherited_scorer']=lock['inherited_scorer'];write(summary,result)
