"""Bind explicit catalogue scope declarations to whole identities before field selection."""

from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'v161-review'))
import directory_workflow as directory
from catalog import CARD


# A closed catalogue form can be entered as dialogue across turns. Other
# utterances retain their full history and the ordinary language workflow.
CLAUSES = re.compile(r'[。；;，,！？!?]')
DECLARATION = re.compile(
    r'(?:型号\s*[:：]?\s*(?P<sku>[A-Za-z][A-Za-z0-9-]{1,30})'
    r'|修订\s*[:：]?\s*(?P<revision>[Rr][0-9]+)'
    r'|工况(?:是|为|[:：])\s*(?P<condition>[^《》｜：:]{1,64})'
    r'|(?:只看|仅看|只查|只引用|来源[:：])\s*《(?P<source>[^《》｜]{1,64})》)')
NEUTRAL = re.compile(r'(?:(?:请|先)?列出(?:可选)?字段|请列出当前范围可以核对的字段|'
                     r'(?:我|让我)自己(?:点|选)|给我字段菜单|列选项)')


def scoped_menu(turns, menu, roles):
    """Keep originals matching the declared scope; an omitted source stays unbound."""
    slots = {}
    field_queries = {head + field + tail for field in roles for head in ('','请问','我只问')
                     for tail in ('','是多少','多少')}
    for turn in turns:
        for raw in CLAUSES.split(turn):
            clause = raw.strip()
            if not clause or NEUTRAL.fullmatch(clause) or clause in field_queries:
                continue
            match = DECLARATION.fullmatch(clause)
            if match is None:
                return menu, None
            axis = match.lastgroup
            literal = match[axis].strip()
            slots.setdefault(axis, set()).add(literal.lower() if axis in ('sku','revision') else literal)
    if not {'sku','revision','condition'} <= slots.keys():
        return menu, None
    if any(len(values) != 1 for values in slots.values()):
        return {}, 'confirm_catalogue_scope'
    scope = {axis:next(iter(values)) for axis, values in slots.items()}
    selected = {}
    for key, text in menu.items():
        fact = CARD.fullmatch(text)
        if fact is None:
            return {}, 'unrecognized_catalogue'
        if all((fact[axis].lower() if axis in ('sku','revision') else fact[axis]) == wanted
               for axis, wanted in scope.items()):
            selected[key] = text
    return (selected, None) if selected else ({}, 'unverified_current_scope')


def respond(turns, menu, roles, *unused):
    selected, reason = scoped_menu(turns, menu, roles)
    if reason:
        return {'public_decision':{'action':'clarify','reason':reason},
                'suggested_field':None, 'field_choices':[]}
    return directory.respond(turns, selected, roles)


def choose(turns, menu, roles, picked):
    selected, reason = scoped_menu(turns, menu, roles)
    if reason:
        return {'action':'clarify','reason':reason}
    return directory.choose(turns, selected, roles, picked)
