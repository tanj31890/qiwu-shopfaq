"""Replay existing handcrafted development controls with the uncertainty gate."""

import json
from pathlib import Path
import sys

import question_scope as api
from check_dialogue import run as dialogue
from check_scope import run as exact
from check_directory import run as directory
from check_live_click import exercise
from check_si import controls
from check_measurement import run as measurement

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'v159-review'))
from probe import probe


def outcomes(rows):
    return {row['name']: bool(row['passed']) for row in rows}


if __name__ == '__main__':
    groups = {
        'v159_workflow': outcomes(probe(api, True)),
        'v160_quantity_source': controls(api),
        'v161_directory': outcomes(directory(api)['checks']),
        'v161_actual_click': outcomes(exercise(api)),
        'v163_exact_scope': outcomes(exact(api)['checks']),
        'v164_dialogue': outcomes(dialogue(api, 2)['checks']),
        'v165_measurement': outcomes(measurement(api)['checks']),
    }
    totals = {key: (sum(checks.values()), len(checks)) for key, checks in groups.items()}
    with Path(sys.argv[1]).open('x', encoding='utf-8') as dest:
        json.dump(dict(totals=totals, checks=groups), dest, ensure_ascii=False, indent=2, sort_keys=True)
    print(totals)
    print([name for checks in groups.values() for name, ok in checks.items() if not ok])
    if any(passed != total for passed, total in totals.values()):
        raise SystemExit(1)
