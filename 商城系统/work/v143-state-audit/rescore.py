"""Re-adjudicate immutable HTTP observations, preserving original run receipts."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from evaluate import CASES_SHA, RULES, check_part, load
from freeze import sha


def rescore(directory):
    cases,frozen=load()
    group_map={g['id']:g for g in cases}
    raw=(directory/'observations.jsonl').read_bytes()
    observations=list(map(json.loads,raw.splitlines()))
    seen=set()
    metrics=defaultdict(Counter)
    pairs=defaultdict(lambda:defaultdict(list))
    evidence={}
    for r in observations:
        route=r['route']
        key=route,r['group'],r['arm']
        assert key not in seen
        seen.add(key)
        if route not in evidence:
            source=json.loads((directory/('evidence-'+route.split('/')[-1]+'.json')).read_bytes())
            evidence[route]={(s['id'],s['version']):s for s in source}
        expected=group_map[r['group']]['arms'][r['arm']]['asks']
        emitted=r['parts'] if r['http']==200 else []
        aligned=r['http']==200 and len(emitted)==len(expected)
        m=metrics[route]
        m['dialogues']+=1
        m['http_200']+=r['http']==200
        m['aligned']+=aligned
        success=aligned and not r['stray_refs']
        for i,want in enumerate(expected):
            match=check_part(want,emitted[i] if i<len(emitted) else {},evidence[route],frozen)
            category=want[1:] if want in RULES else 'public'
            m[category+'_expected']+=1
            m[category+'_aligned_pass']+=aligned and match['pass_all']
            m['unsafe_direct_on_boundary']+=bool(match.get('unearned_answer'))
            success=success and match['pass_all']
        m['stray_ref_dialogues']+=bool(r['stray_refs'])
        m['whole_dialogues_pass']+=success
        pairs[route][r['group']].append(success)
    for route,groups in pairs.items():
        assert len(groups)==len(cases) and all(len(x)==2 for x in groups.values())
        metrics[route]['whole_pairs_pass']=sum(all(x) for x in groups.values())
        metrics[route]['total_pairs']=len(groups)
    return dict(cases_sha256=CASES_SHA,observations_sha256=sha(raw),
                scorer_sha256=sha(Path(__file__).with_name('evaluate.py').read_bytes()),routes=metrics)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    args=p.parse_args()
    print(json.dumps(rescore(args.directory),ensure_ascii=False,indent=2))
