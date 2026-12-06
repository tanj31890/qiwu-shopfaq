"""Observation-only diagnostics on the pinned host; no user text or signed tokens in its log."""
from hashlib import sha256
from importlib.abc import MetaPathFinder
from importlib.util import spec_from_file_location
import json
from pathlib import Path
import sys
from threading import Lock,settrace

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
SNAP=HERE/'diagnostic-frozen'
ORIG=WORK/'v147-route'
log=Path(sys.argv[1]).parent/'trace.jsonl'
lock=Lock()
class Frozen(MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname in ('context_route','field_state'):
            return spec_from_file_location(fullname,SNAP/(fullname+'.py'))
sys.meta_path.insert(0,Frozen())

def finger(turns):return sha256(json.dumps(turns,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def trace(f,event,arg):
    if event!='call' or f.f_code.co_name!='apply' or Path(f.f_code.co_filename).name!='context_route.py':return
    ls=set()
    def inner(fr,ev,arg):
        if ev=='line':ls.add(fr.f_lineno)
        if ev=='return':
            v=fr.f_locals;payload=v['payload']
            turns=[t['content'] for t in payload.get('messages',payload.get('history',[])) if t['role']=='user']
            if 'question' in payload:turns.append(payload['question'])
            row=dict(route=v['route'],digest=finger(turns),steps=len(turns),last=fr.f_lineno,lines=sorted(ls),
                page=bool(v.get('page')),presented_page=bool(payload.get('page_selection')),layout=len(v.get('layout') or []),
                parts=len(v['ordinary'].get('parts') or [v['ordinary']]),bound=bool(v.get('bound')),rows=len(v.get('rows') or {}),
                eligible=len(v.get('eligible') or {}),proved=len(v.get('proved') or []),has_field=bool(v.get('field')),safe=v.get('safe'),
                displays=[a.get('label') for a in (arg or {}).get('next_actions',[])])
            with lock,log.open('a',encoding='utf8') as s:s.write(json.dumps(row,ensure_ascii=False)+'\n')
        return inner
    return inner
settrace(trace)
host=SNAP/'host.py'
for name in ['host.py','context_route.py','field_state.py']:
    rows=json.loads((HERE/'pins-pre.json').read_bytes())
    pin=next(r['sha256'] for r in rows if r['path'].endswith('/'+name))
    assert sha256((SNAP/name).read_bytes()).hexdigest()==pin
exec(compile(host.read_bytes(),str(ORIG/'host.py'),'exec'),{'__name__':'__main__','__file__':str(ORIG/'host.py')})
