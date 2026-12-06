"""Post-opening, browser-faithful transport and signed-sibling replay on a separate frozen host."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import sys

here=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('assess147',here/'evaluate.py')
ev=importlib.util.module_from_spec(spec);spec.loader.exec_module(ev)
frozen=ev.panel()

def options(response):
    return [a for a in response.get('next_actions',[]) if a.get('kind')=='reply' and a.get('text')]
old_send=ev.send
sent=[]
def browser_send(url,route,tr,q,ctx,page):
    tr,code,response=old_send(url,route,tr,q,ctx,None if tr else page)
    sent.append({'code':code,'action':response.get('action'),'text':response.get('text'),'labels':[a['label'] for a in options(response)],
                 'cites':sorted(ev.refs(response))})
    return tr,code,response
ev.send=browser_send

def sibling(url,route,a):
    tr,_,r=browser_send(url,route,[],a['turns'][0],{},None)
    original_options=options(r)
    key=a['asks'][0]
    older=ev.labels_for(key,r)
    if not older:return {}
    trail=tr;reply=r
    for _ in range(3):
        choice=ev.labels_for(key,reply)
        if not choice:break
        trail,s,reply=browser_send(url,route,trail,choice['text'],reply.get('context'),None)
        if ev.refs(reply):break
    completed_first=ev.refs(reply)=={'PUBLIC/'+key}
    # Same product / new question alone, compared with asking it on the original and the clicked conversation.
    q=a['reasks'][1]
    answers={}
    for env,context,state in [('clean',[],{}),('original_conversation',tr,r),('after_click',trail,reply)]:
        _,_,after=browser_send(url,route,context,q,state.get('context'),None)
        answers[env]={'refs':sorted(ev.refs(after)),'labels':[s['label'] for s in options(after)],'action':after.get('action')}
    # A sibling offered by the original response may be signed to that exact transcript.
    branches=[]
    for item in original_options:
        if not item['text'].startswith('选择厂商资料〔'):continue
        _,_,fresh=browser_send(url,route,tr,item['text'],r.get('context'),None)
        _,_,spent=browser_send(url,route,trail,item['text'],reply.get('context'),None)
        branches.append({'name':item['label'],'first_context_labels':[s['label'] for s in options(fresh)],
            'after_click_labels':[s['label'] for s in options(spent)],'prior_refs':sorted(ev.refs(fresh)),'later_refs':sorted(ev.refs(spent)),
            'prior_action':fresh.get('action'),'later_action':spent.get('action')})
    return {'completed_first':completed_first,'followup_arms':answers,'original_buttons':branches}

def main():
    out=here/'post-open';model=ev.WORK/'v147-model/expanded'
    args=SimpleNamespace(out=out,host=here/'trace_host.py',host_arg=['--nlu-mode','verified','--nlu-engine','v147',
            '--nlu-model-dir',str(model),'--nlu-receipt',str(out/'events-model.jsonl')])
    allrows=[];comparison=[]
    with ev.running(args) as (url,_):
        for route in ev.ROUTES:
            cache={}
            for g in frozen:
                for i,a in enumerate(g['arms']):
                    sent.clear()
                    x=ev.first_and_interact(url,route,a,cache)
                    allrows.append(dict(route=route,group=g['group'],arm=i,steps=list(sent),grade=x))
            for a in frozen[2]['arms']:comparison.append(dict(route=route,**sibling(url,route,a)))
    ev.write(out/'flows.json',allrows);ev.write(out/'sibling.json',comparison)
    traced=[json.loads(x) for x in (out/'trace.jsonl').read_bytes().splitlines()]
    orig={}
    for group in frozen:
        for arm in group['arms']:
            import hashlib
            key=hashlib.sha256(json.dumps(arm['turns'],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            t=next(i for i in traced if i['digest']==key and i['route']==ev.ROUTES[0])
            orig[group['group']+':'+str(group['arms'].index(arm))]={k:t[k] for k in ('last','lines','layout','parts','bound','page','eligible','rows','proved','safe')}
    ev.write(out/'gates.json',orig)
    print([(k,v['last']) for k,v in orig.items()])
    print([(r['group'],r['arm'],r['grade'].get('verified_goals')) for r in allrows if r['route']==ev.ROUTES[0]])
if __name__=='__main__':main()
