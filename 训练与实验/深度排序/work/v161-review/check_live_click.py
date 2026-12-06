"""Capture the actual button before a catalogue revision and dispatch it after revision."""

import hashlib
import json
from pathlib import Path
import sys

from check_directory import LOW, COUNT, ROLES, TURNS, card
import directory_workflow
import si_workflow


def menu(*documents):
    return {hashlib.sha256(v.encode()).hexdigest()[:23]:v for v in documents}


def exercise(api):
    target = card(LOW, '8°C')
    sibling = card(COUNT, '92格')
    revised = card(LOW, '−17.25 ℃')
    original = menu(target, sibling)
    reports = []
    for name, roles, latest, expected in (
        ('点选后原件撤下，同定义邻项仍在', {**ROLES, LOW:dict(ROLES[COUNT])}, menu(sibling), None),
        ('点选后原件撤下，邻项定义不同', ROLES, menu(sibling), None),
        ('点选后厂商更正带负号的值', ROLES, menu(sibling, revised), revised),
        ('点选后当前版只剩不同修订', ROLES, menu(sibling, card(LOW, '7°C',revision='R65')), None),
        ('点选后当前版只剩不同来源', ROLES, menu(sibling, card(LOW,'7°C',source='旧版对照册')), None),
    ):
        initial = api.respond(TURNS, original, roles)
        button, = [o for o in initial['field_choices'] if o['field'] == LOW]
        response = api.choose(TURNS, latest, roles, button['dimensions'])
        verified = (latest.get(response.get('card_id')) == expected and
                    response.get('value') == expected.rsplit('：',1)[1][:-1]) if expected else response['action'] == 'clarify'
        reports.append(dict(name=name, clicked=button, current_menu=latest, response=response, passed=verified))
    return reports


if __name__ == '__main__':
    outcomes = {k:exercise(api) for k, api in [('v160',si_workflow), ('v161',directory_workflow)]}
    with Path(sys.argv[1]).open('x',encoding='utf-8') as f:
        json.dump(outcomes, f, indent=2, ensure_ascii=False)
    print({k:sum(c['passed'] for c in records) for k, records in outcomes.items()})
    if not all(c['passed'] for c in outcomes['v161']):
        raise SystemExit(1)
