"""Open the same-source menu on every eligible signed product page and read each actual field."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from urllib.parse import urlencode

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
sys.path.insert(0,str(WORK/'v147-audit'))
from evaluate import request,running
SITE=WORK/'v133-astra-compiled-source-runtime/shopfaq'
ROUTES=('/api/chat','/api/commerce/knowledge')


def ask(origin,route,turns,page=None):
    messages=[dict(role='user',content=t) for t in turns]
    payload={'messages':messages} if route==ROUTES[0] else dict(question=turns[-1],history=messages[:-1])
    if page:payload['page_selection']=page
    code,r=request(origin,route,payload)
    if code!=200:raise RuntimeError((route,code))
    return r


def cards():
    out=defaultdict(dict)
    for layer in json.loads((SITE/'native-catalogue-profile.json').read_bytes())['catalogues']:
        if not layer.get('contracts') or not layer.get('inventory'):continue
        inv=SITE/layer['inventory']['path']
        records=json.loads(inv.read_bytes())['sources']
        for row in map(json.loads,(SITE/layer['facts']['path']).read_bytes().splitlines()):
            source=records[row['source_record']]
            assert sha256((inv.parent/source['archive']).read_bytes()).hexdigest()==source['source_sha256']
            out[row['product_id']]['PUBLIC/'+row['id']]=(row,source['source_sha256'])
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--host',type=Path,default=HERE/'host.py')
    a=p.parse_args()
    by_sku=cards()
    totals={}
    with running(SimpleNamespace(host=a.host,host_arg=[],out=a.out)) as (url,out):
        for route in ROUTES:
            reports=[]
            for sku,wanted in by_sku.items():
                turns=['这个型号的厂商公开资料中收录了哪些字段？']
                _,p=request(url,'/api/public-page-selection',dict(public_sku=sku))
                initial=ask(url,route,turns,p['page_selection'])
                menu=initial.get('next_actions',())
                same=next((a for a in menu if '更多同来源字段' in a.get('label','')),None)
                if same:
                    turns.append(same['text'])
                    menu=ask(url,route,turns).get('next_actions',())
                # Opening a different source must never be necessary to pass this sweep.
                eligible=[a for a in menu if a.get('text','').startswith('选择厂商资料〔')
                          and not any(w in a['label'] for w in ('另查','更多同来源字段'))]
                found={};bad=[]
                for action in eligible:
                    reply=ask(url,route,[*turns,action['text']])
                    parts=reply.get('parts') or [reply]
                    if len(parts)!=1 or len(parts[0].get('citations',()))!=1:bad.append(action['label']);continue
                    part=parts[0];citation=part['citations'][0];rid=citation['id'];version=citation['version']
                    if rid not in wanted:bad.append(rid);continue
                    row,sha=wanted[rid]
                    from urllib.request import urlopen
                    from urllib.error import HTTPError
                    def get(v):
                        try:
                            with urlopen(url+'/api/evidence?'+urlencode(dict(id=rid,version=v))) as f:return f.status,json.load(f)
                        except HTTPError as ex:return ex.code,{}
                    ok,e=get(version);stale,_=get(version+'-old')
                    field=part['facts'].get('public_fields',{}).get(row['field'],{})
                    good=(ok==200 and stale==404 and part['facts'].get('public_product_id')==sku and
                          field=={'value':row['value'],'unit':row['unit']} and
                          e.get('source_url')==row['source_url'] and e.get('source_section')==row['source_section'] and
                          e.get('source_record',{}).get('source_sha256')==sha)
                    if good:found[rid]=dict(label=action['label'],value=field['value'],unit=field['unit'],sha=sha)
                    else:bad.append(rid)
                reports.append(dict(sku=sku,first_size=len(initial.get('next_actions',())),expanded=bool(same),
                                    full_count=len(eligible),verified=found,missing=sorted(wanted.keys()-found.keys()),bad=bad))
            totals[route]=reports
    (a.out/'coverage.json').write_text(json.dumps(totals,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for route,items in totals.items():
        print(route,'verified',sum(len(i['verified']) for i in items),'of',sum(map(len,by_sku.values())),
              'menus',[(v['first_size'],v['full_count']) for v in items])
    assert all(not v['missing'] and not v['bad'] for items in totals.values() for v in items)


if __name__=='__main__':main()
