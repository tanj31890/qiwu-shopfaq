"""Enumerate actual visible source choices on an opened panel. Counts represent reachable options."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from run_controls import controls,WORK,actions
sys.path.insert(0,str(WORK/'v146-audit'))
import audit


def options(url,route,turns,result,wanted,meta):
    found={}
    queue=deque([(turns,(),a) for a in actions(result)])
    while queue and set(found)!=wanted:
        past,labels,a=queue.popleft()
        text=a['text']
        current=[*past,text]
        hop=(*labels,a['label'])
        status,r=audit.request(url,route,controls.replay.body(route,current))
        if status!=200:continue
        for p in r.get('parts') or [r]:
            ids=[c['id'].removeprefix('PUBLIC/') for c in p.get('citations',())]
            if len(ids)!=1 or ids[0] not in wanted:continue
            cache={}
            audit.evidence_for(url,p['citations'][0],cache)
            if audit.judge(ids[0],p,cache,meta)['correct']:
                found[ids[0]]={'buttons':hop,'proof':controls.replay.readbacks(url,r)}
        if len(hop)<3:
            queue.extend((current,hop,a) for a in actions(r))
    return found


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path);p.add_argument('--model',type=Path,required=True)
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    met=audit.gold()
    answer=[]
    with controls.app(out,'verified',a.model.resolve(),'v147') as (url,_):
        for route in audit.ROUTES:
            for g in audit.load():
                for n,arm in enumerate(g['arms']):
                    expected={v for v in arm['asks'] if not v.startswith('?')}
                    if not expected:continue
                    turns=arm['turns']
                    body=controls.replay.body(route,turns)
                    if arm.get('page'):body['page_selection']=controls.page(url,arm['page'])
                    status,r=audit.request(url,route,body)
                    cache={};direct=set()
                    for idx,(p,w) in enumerate(zip(r.get('parts') or [r],arm['asks'])):
                        if w not in expected:continue
                        for c in p.get('citations',()):audit.evidence_for(url,c,cache)
                        if audit.judge(w,p,cache,met)['correct']:direct.add(w)
                    reached=options(url,route,turns,r,expected-direct,met)
                    answer.append(dict(route=route,group=g['group'],arm=n,status=status,targets=sorted(expected),
                                       direct=sorted(direct),reachable_after_choice=reached,
                                       first_choices=[x['label'] for x in actions(r)]))
    (out/'results.json').write_text(json.dumps(answer,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for route in audit.ROUTES:
        rows=[r for r in answer if r['route']==route]
        print(route,'direct',sum(len(r['direct']) for r in rows),'reachable after choice',
              sum(len(r['reachable_after_choice']) for r in rows),'of',sum(len(r['targets']) for r in rows))
