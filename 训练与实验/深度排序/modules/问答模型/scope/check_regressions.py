"""Replay earlier development controls through the public candidate API."""

import hashlib
import json
from pathlib import Path
import sys

import measurement_scope as api
from check_dialogue import run as conversational_controls
from check_scope import run as exact_controls
from check_directory import run as directory_controls
from check_live_click import exercise
from check_si import controls

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK/'v159-review'))
from probe import probe


def by_name(rows):
    return {row['name']:bool(row['passed']) for row in rows}


groups = {
    'v164_dialogue':by_name(conversational_controls(api,2)['checks']),
    'v159_workflow':by_name(probe(api,True)),
    'v160_quantity_source':controls(api),
    'v161_directory':by_name(directory_controls(api)['checks']),
    'v161_actual_click':by_name(exercise(api)),
    'v163_exact_scope':by_name(exact_controls(api)['checks']),
}
report = dict(candidate_sha256=hashlib.sha256(Path(api.__file__).read_bytes()).hexdigest(),
              tests=groups, totals={k:[sum(rows.values()),len(rows)] for k,rows in groups.items()})
with Path(sys.argv[1]).open('x',encoding='utf-8') as dest:
    json.dump(report,dest,ensure_ascii=False,indent=2,sort_keys=True)
print(report['totals'])
if not all(p == n for p, n in report['totals'].values()):
    raise SystemExit(1)
