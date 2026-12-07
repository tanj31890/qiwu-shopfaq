"""Evaluate SI-spaced catalogue quantities while quoting the selected original verbatim."""

import re
import menu_workflow
from catalog import CARD

MAGNITUDE_UNIT = re.compile(r'([-+]?\d+(?:\.\d+)?)[ \u00a0\u202f]?([\u4e00-\u9fff]+|[A-Za-zμµ%°/]+)')
REQUIRED = {'sku','revision','condition','field'}


def normalized_menu(menu):
    normalized = {}
    for key,body in menu.items():
        matched = CARD.fullmatch(body)
        quantity = MAGNITUDE_UNIT.fullmatch(matched['value']) if matched else None
        if quantity:
            left,right = matched.span('value')
            body = body[:left]+''.join(quantity.groups())+body[right:]
        normalized[key] = body
    return normalized


def respond(turns,menu,roles):
    return menu_workflow.respond(turns,normalized_menu(menu),roles)


def choose(turns,menu,roles,picked):
    original = dict(menu)
    response = menu_workflow.choose(turns,normalized_menu(original),roles,picked)
    if response.get('action')!='cite':
        return response
    scope = response['scope']
    if not REQUIRED<=scope.keys() or scope.keys()-REQUIRED-{'source'}:
        return {'action':'clarify','reason':'unverified_current_scope'}
    matching = {}
    for key,body in original.items():
        fact = CARD.fullmatch(body)
        if fact is None:
            return {'action':'clarify','reason':'unrecognized_catalogue'}
        if all(fact[a]==v for a,v in scope.items()):
            matching[key]=fact
    selected = matching.get(response['card_id'])
    if selected is None or selected['source']!=response['source']:
        return {'action':'clarify','reason':'unverified_current_scope'}
    if len({f['source'] for f in matching.values()})!=1:
        return {'action':'clarify','reason':'select_catalogue_source'}
    for fact in matching.values():
        quantity = MAGNITUDE_UNIT.fullmatch(fact['value'])
        if not quantity or ''.join(quantity.groups())!=response['value']:
            return {'action':'clarify','reason':'conflicting_values'}
    return {**response,'value':selected['value']}
