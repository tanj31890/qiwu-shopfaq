"""Replay previous public controls against the v163 candidate without loading a labelled panel."""

import hashlib
import json
from pathlib import Path
import sys

import exact_scope as api
from check_directory import run
from check_live_click import exercise
from check_si import controls

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK / 'v159-review'))
from probe import probe


def check():
    groups = {'v159_workflow':{r['name']:bool(r['passed']) for r in probe(api,True)},
              'v160_quantity_source':controls(api),
              'v161_directory':{r['name']:r['passed'] for r in run(api)['checks']},
              'v161_actual_click':{r['name']:r['passed'] for r in exercise(api)}}
    return dict(candidate_sha256=hashlib.sha256(Path(api.__file__).read_bytes()).hexdigest(),
                tests=groups, totals={k:[sum(rows.values()),len(rows)] for k,rows in groups.items()})


if __name__ == '__main__':
    report = check()
    with Path(sys.argv[1]).open('x',encoding='utf-8') as dest:
        json.dump(report,dest,ensure_ascii=False,indent=2,sort_keys=True)
    print(report['totals'])
    if not all(p == n for p, n in report['totals'].values()):
        raise SystemExit(1)
