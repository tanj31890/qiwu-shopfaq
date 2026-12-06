"""Compare the original answer's rendered controls with a fresh homepage product selection."""
from collections import Counter
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.request import urlopen
from urllib.parse import urljoin
from replay144 import HERE,WORK,SITE,ROUTES,call,evidence_for,judge,panels,service


def send(url,route,old,question,ctx=None):
    messages=old+[{'role':'user','content':question}]
    payload=({'messages':messages,**({'context':ctx} if ctx else {})} if route==ROUTES[0] else
             {'history':messages[:-1],'question':question})
    code,r=call(url,route,payload)
    return messages+[{'role':'assistant','content':r.get('text','')}],r,code


def labels(response):
    return [a for a in response.get('next_actions',[]) if a.get('kind')=='reply' and a.get('label') and a.get('text')]


def run(release,out,browser):
    out.mkdir(parents=True,exist_ok=False)
    _,groups,frozen=next(p for p in panels() if p[0]=='new-two-brands')
    catalogue={}
    for layer in json.loads((SITE/'native-catalogue-profile.json').read_bytes())['catalogues']:
        for row in map(json.loads,(SITE/layer['facts']['path']).read_bytes().splitlines()):
            catalogue[row['id']]=row
    result={}
    with service(WORK/release,out,None) as (url,_):
        with urlopen(url+'/') as r:
            html=r.read().decode('utf8')
        src=next(s for s in re.findall(r'<script\b[^>]*\bsrc="([^"]+)"',html) if 'app.js' in s)
        with urlopen(urljoin(url+'/',src)) as r:
            javascript=r.read().decode('utf8')
        command=re.search(r'const productPickerRequest = "([^"]+)"',javascript)[1]
        assert 'button("选择商品，查厂商资料", "suggestion", openManufacturerInquiry)' in javascript
        _,boot=call(url,'/api/bootstrap')
        generic={p['name'] for p in boot.get('products',[])}
        for route in ROUTES:
            cache={}
            seen_fields={}
            offered={}
            def verified(want,r):
                for p in r.get('parts') or [r]:
                    for c in p.get('citations',[]):
                        if c['id'].startswith('PUBLIC/'):
                            evidence_for(url,c,cache)
                    check=judge('new-two-brands',want,p,cache,frozen)
                    citations=p.get('citations',[])
                    if any(c['id']=='PUBLIC/'+want for c in citations):
                        first=next(c for c in citations if c['id']=='PUBLIC/'+want)
                        e=cache[first['id'],first['version']]
                        row=catalogue[want]
                        if row['source_record'].startswith('brother-') and not check['pass_all']:
                            # The supplier publishes the unit in the column heading.
                            # Validate that exact heading paired with the numeric cell.
                            marker='「'+row['label']+'」列为 '+row['value']+'。'
                            unit_in_heading=row['unit'].lower() in row['label'].lower()
                            table_ok=(unit_in_heading and marker in (p.get('text') or '') and marker in e['body']
                                      and e['status']==200 and e['stale']==404 and e['id']==first['id']
                                      and e['version']==first['version'] and e['section']==row['source_section']
                                      and e['url']==row['source_url'] and e['sha256']==frozen['facts'][want]['source_sha256'])
                            check=dict(check,header_and_cell_verified=table_ok,
                                pass_all=bool(table_ok and p.get('action')=='answer' and check['refs_ok'] and check['structured']))
                        seen_fields[want]=dict(check=check,part_text=p.get('text'),facts=p.get('facts'),
                            evidence=cache.get((first['id'],first['version'])))
                    if check['pass_all']:
                        return True
                return False
            def path_for(want,transcript,r,path,depth=0):
                if verified(want,r):
                    return path
                if depth>=3:
                    return None
                f=catalogue[want]
                opts=labels(r)
                if path and opts:
                    offered[' > '.join(path)]=[a['label'] for a in opts]
                exact=[a for a in opts if f['label'] in a['label'] and f['source_record'] in a['label']
                       and f['source_section'] in a['label']]
                # Only customer-visible controls. A different named source field cannot be the same target.
                choices=exact or [a for a in opts if ' · ' not in a['label'] and
                    (a['text'].startswith('选择厂商资料〔') or a['text'] in (r.get('facts') or {}).get('source_options',{}).get('questions',[]))]
                for a in choices:
                    tr,nxt,st=send(url,route,transcript,a['text'],r.get('context'))
                    if st==200:
                        reached=path_for(want,tr,nxt,path+[a['label']],depth+1)
                        if reached is not None:
                            return reached
                return None
            home,root,status=send(url,route,[],command)
            assert status==200 and root.get('facts',{}).get('manufacturer_product_picker')
            names={a['label']:a for a in labels(root)}
            paths={}
            for want in frozen['facts']:
                name=catalogue[want]['product_name']
                if name not in names:
                    paths[want]=None
                    continue
                tr,nxt,st=send(url,route,home,names[name]['text'],root.get('context'))
                paths[want]=path_for(want,tr,nxt,[name]) if st==200 else None
            rows=[]
            m=Counter()
            for g in groups:
                for i,a in enumerate(g['arms']):
                    targets=[s for s in a['asks'] if not s.startswith('?')]
                    if not targets:continue
                    turns=a['turns']
                    orig,r,st=send(url,route,[dict(role='user',content=t) for t in turns[:-1]],turns[-1])
                    actions=r.get('next_actions',[])
                    reset=any(x.get('kind')=='new_public_inquiry' and x.get('text')==command for x in actions)
                    for target in targets:
                        name=catalogue[target]['product_name']
                        inline=path_for(target,orig,r,[]) if st==200 else None
                        if inline is None and 'product_id' in r.get('missing',[]) and name in generic:
                            tr,rr,_=send(url,route,orig,'咨询商品是'+name+'。',r.get('context'))
                            inline=path_for(target,tr,rr,['确认咨询商品 '+name])
                        rows.append(dict(case=g['id'],arm=i,target=target,inline_path=inline,reset_offered=reset,
                            via_reset=bool(reset and paths[target]),homepage_path=paths[target],product_in_home=name in names,
                            response_controls=[(x.get('kind'),x.get('label')) for x in actions],legacy_product_select=name in generic))
                        m['supported']+=1
                        m['original_inline']+=inline is not None
                        m['original_offers_new_session']+=reset
                        m['reachable_after_offered_reset']+=bool(reset and paths[target])
                        m['original_any_visible_path']+=inline is not None or bool(reset and paths[target])
                        m['homepage_reachable']+=bool(paths[target])
            result[route]=dict(counts=m,home_product_names=list(names),unique_field_paths=paths,rows=rows,
                observed_target_leaves=seen_fields,displayed_groups=offered)
        (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        if browser:
            nodehome=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
            env=dict(os.environ,SHOPFAQ_PLAYWRIGHT=str(nodehome/'node_modules/playwright'),
                     SHOPFAQ_EDGE=str(Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'))
            paths=[dict(ref=target,labels=path,value=frozen['facts'][target]['value']) for target,path in result[ROUTES[0]]['unique_field_paths'].items() if path]
            (out/'browser-paths.json').write_text(json.dumps(paths,ensure_ascii=False),encoding='utf8')
            subprocess.run([str(nodehome/'bin/node.exe'),str(HERE/'clicks.cjs'),url,str(out)],env=env,check=True,timeout=170)
    print({k:v['counts'] for k,v in result.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('release',choices=['v143-state-http','v144-state-http','v144-public-fallback'])
    p.add_argument('out',type=Path)
    p.add_argument('--browser',action='store_true')
    a=p.parse_args()
    run(a.release,a.out.resolve(),a.browser)
