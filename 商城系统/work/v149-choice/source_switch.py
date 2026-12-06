"""Keep source changes voluntary and re-sign the unanswered question after a click."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from urllib.parse import urlencode
from urllib.request import urlopen
from verify_catalogue import HERE,ROUTES,ask,request,running

def select(reply,*words):
    return next(a for a in reply.get('next_actions',()) if all(w in a['label'] for w in words))

def evidence(url,r):
    refs=[]
    for part in r.get('parts') or [r]:
        for citation in part.get('citations',[]):
            query=urlencode(dict(id=citation['id'],version=citation['version']))
            with urlopen(url+'/api/evidence?'+query) as f:
                e=json.load(f)
            assert e['source_url'] and e['source_section'] and e['source_record']['source_sha256']
            refs.append(citation['id'])
    return refs

def main(out):
    results=[]
    with running(SimpleNamespace(host=HERE/'host.py',host_arg=[],out=out)) as (url,_):
        for route in ROUTES:
            ts=['请在厂商使用手册里查，芯片成像用的点有几个？安装镜头靠哪种连接？']
            _,p=request(url,'/api/public-page-selection',dict(public_sku='v117-canon-eos-r50'))
            initial=ask(url,route,ts,p['page_selection'])
            switched=select(initial,'另查','全部厂商')
            scope=[*ts,switched['text']]
            alternate=ask(url,route,scope)
            one=select(alternate,'第1问','Effective pixels')
            old=select(alternate,'第2问','Lens mount')
            after=[*scope,one['text']]
            first=ask(url,route,after)
            renewed=select(first,'第2问','Lens mount')
            complete=[*after,renewed['text']]
            r=dict(route=route,initial=evidence(url,initial),alternate=evidence(url,alternate),first=evidence(url,first),
                   stale=evidence(url,ask(url,route,[*after,old['text']])),both=evidence(url,ask(url,route,complete)),
                   cross_route=evidence(url,ask(url,next(r for r in ROUTES if r!=route),complete)),
                   changed_transcript=evidence(url,ask(url,route,['另一个咨询。',*complete])))
            results.append(r)
    (out/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    for r in results:
        assert not any(r[k] for k in ('initial','alternate','stale','cross_route','changed_transcript'))
        assert r['first']==['PUBLIC/canon-r50-effective-pixels']
        assert r['both']==['PUBLIC/canon-r50-effective-pixels','PUBLIC/canon-r50-mount']
        print(r['route'],r['both'])

if __name__=='__main__':main(Path(sys.argv[1]))
