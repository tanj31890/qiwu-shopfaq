from collections import Counter
import json
from pathlib import Path
import sys
from seal import HERE,save

def summary(path):
    rows=json.loads((path/'http.json').read_bytes())
    report={}
    for route in sorted({r['route'] for r in rows}):
        cases=[r for r in rows if r['route']==route];met=Counter()
        for r in cases:
            met['tasks']+=1;met['all_steps_correct']+=r['done'] and (r.get('targeted',True) if r['kind']=='missing' else True)
            met['complete_conversation']+=r['done'];met['critical']+=len(r['critical'])
            if r['kind']=='missing':met['asked_for_correct_dimension']+=r['targeted'];met['achieved_after_condition']+=r['done']
            if r['kind']=='two':met['second_first_and_both']+=r['done'];met['renewed']+=r['renewed'];met['old_rejected']+=bool(r['stale_rejected'])
            if r['kind']=='source':met['explicit_switch_offer']+=r['explicit_switch_offered'];met['switch_then_read']+=r['done']
            if r['kind']=='private':met['appropriate_noaccess']+=r['done']
            met['final_verified_fields']+=len(r['steps'][-1]['verified'])
        report[route]=dict(met)
    edge=json.loads((path/'browser.json').read_bytes())
    report['edge']=dict(page_visits=len(edge),real_http_parity=sum(r['passed_transport'] for r in edge),
        healthy_pages=sum(r.get('no_page_errors',False) for r in edge),verified_readers=sum(v['correct'] for r in edge for v in r['readers']),
        complete_public_requests=sum(r.get('all_targets_read',False) for r in edge),
        by_task={r['case']:dict(first_actions=r['steps'][0]['rendered_choices'],initially_visible=r['steps'][0]['currently_visible'],
            active_actions=[s['rendered_choices'] for s in r['steps']],user_steps=len(r['steps'])-1,verified_readers=[v['id'] for v in r['readers'] if v['correct']])
            for r in edge if r.get('steps')})
    return report
if __name__=='__main__':
    p=Path(sys.argv[1]).resolve();report=summary(p);save(p/'report.json',report);print(json.dumps(report,ensure_ascii=False))
