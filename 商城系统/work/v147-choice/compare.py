"""Summarize the pinned one-shot receipts without exporting buyer utterances."""
from collections import Counter
import hashlib
import json
from seal import HERE,WORK,panel,write,digest

def compare():
    files=json.loads((HERE/'pins-pre.json').read_text(encoding='utf-8-sig'))
    assert all(digest(WORK.parent/r['path'])==r['sha256'] for r in files)
    arms={(g['group'],i):a for g in panel() for i,a in enumerate(g['arms'])}
    result={}
    for dirname in ('default-final','previous-final','final'):
        path=HERE/dirname
        receipts=[json.loads(l) for l in (path/'http/responses.jsonl').read_bytes().splitlines()]
        f=path/'events-model.jsonl'
        events=[json.loads(l) for l in f.read_bytes().splitlines()] if f.exists() else []
        report=json.loads((path/'http/summary.json').read_bytes())
        routes={}
        for route in report['routes']:
            n=Counter()
            for r in receipts:
                if r['route']!=route:continue
                arm=arms[r['group'],r['arm']]
                fingerprint=hashlib.sha256(json.dumps(arm['turns'],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
                ev=[e for e in events if e['route']==route and e['request_digest']==fingerprint and
                    ('page' not in arm or e.get('sku')==arm['page'])]
                for e in ev:n['first_event_'+e['outcome']]+=1
                for ok,w,p in zip(r['checks'],arm['asks'],r['parts']):
                    if ok and not w.startswith('?'):
                        learned=p.get('facts',{}).get('verified_nlu_selection')=='PUBLIC/'+w
                        n['matching_model_direct']+=learned and any(e['outcome']=='direct_model' and e['id']=='PUBLIC/'+w for e in ev)
                n['verified_with_user_selection']+=sum(len(s['verified']) for s in r['steps'] if s['choice'] not in ('buyer_supplies_condition','buyer_repeats_remaining_question') and not s['wrong_or_leak'])
                n['finished_through_user_selection']+=bool(r.get('finished') and any(s['verified'] and s['choice'] not in ('buyer_supplies_condition','buyer_repeats_remaining_question') for s in r['steps']))
                n['broadened_source_with_visible_action']+=any('可选其他资料来源' in s['choice'] for s in r['steps'])
            routes[route]=dict(metrics=report['routes'][route],model_and_clicks=n)
        result[dirname]=dict(passes=report['passes_gate'],routes=routes)
    return {'files_remained_identical':True,'runs':result}
if __name__=='__main__':
    out=HERE/'comparison.json';assert not out.exists();write(out,compare())
