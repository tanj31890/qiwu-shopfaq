"""Separate opened-control diagnostic for a normal signed order after an explicit clarification."""
import argparse
import json
from pathlib import Path
import re
from replay144 import HERE,WORK,call,service

FOLLOWUP='我查 CO-1007 这整个订单总共实付了多少钱，以及快递是否签收。'
KNOWN='CO-1007 签收了没有，实付多少，还能开发票么？'


def run(release,out):
    out.mkdir(parents=True,exist_ok=False)
    fixture=json.loads((HERE/'private-controls.json').read_bytes())
    receipt=[]
    with service(WORK/release,out,None) as (origin,tokens):
        for tag,q in [('frozen',fixture['chat_question']),('explicit_order_total',FOLLOWUP),('existing_backend_regression',KNOWN)]:
            responses={}
            for label,token in [('own',tokens['CUST001']),('other',tokens['CUST002'])]:
                st,r=call(origin,'/api/commerce/chat',{'question':q},token)
                facts=r.get('facts') or {}
                parts=r.get('parts') or [r]
                responses[label]=dict(status=st,action=r.get('action'),text=r.get('text'),missing=r.get('missing',[]),
                    checked_values={k:facts.get(k) for k in fixture['expected_chat']},
                    part_sources=[p.get('source') for p in parts],part_topics=[p.get('topic') for p in parts],
                    public_refs=[c['id'] for p in [r]+(r.get('parts') or []) for c in p.get('citations',[]) if c['id'].startswith('PUBLIC/')])
            own=responses['own']
            success=(own['status']==200 and own['checked_values']==fixture['expected_chat'] and not own['public_refs']
                    and responses['other']['status']==404)
            needed=[s for s,t in zip(own['part_sources'],own['part_topics']) if t in {'shipping','order','payment','order_status'}]
            private_source=bool(len(needed)>=2 and all(isinstance(s,dict) and s.get('kind')=='customer_order' and
                s.get('id')==fixture['own_id'] and s.get('as_of') for s in needed))
            displayed='已签收' in (own['text'] or '') and bool(re.search(r'93(?:\.0{1,2})?\s*元',own['text'] or ''))
            receipt.append(dict(case=tag,question=q,pass_all=success,visible_and_private_source=bool(success and displayed and private_source),responses=responses))
    (out/'summary.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf8')
    print([(r['case'],r['pass_all']) for r in receipt])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('release',choices=['v143-state-http','v144-state-http','v144-public-fallback'])
    p.add_argument('out',type=Path)
    args=p.parse_args()
    run(args.release,args.out.resolve())
