"""Bind a catalogue scope with a conversational measurement request to current originals."""

from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'v163-review'))
import exact_scope as previous
from route import blocking_reason, physical_request

COURTESY = re.compile(r'(?:(?:麻烦|请)(?:帮我)?(?:看|查|核对)(?:一下|下)|(?:麻烦|请)问一下)')
NEUTRAL = '请列出当前范围可以核对的字段'
NATURAL_BINDING = re.compile(
    r'(?:我想查的型号是\s*(?P<sku>[A-Za-z][A-Za-z0-9-]{1,30})'
    r'|用的是\s*(?P<revision>[Rr][0-9]+)\s*版'
    r'|按“(?P<condition>[^“”《》｜]{1,64})”这个工况查'
    r'|只按《(?P<source>[^《》｜]{1,64})》核对)')
REPLACEMENT = re.compile(r'(?:工况改为(?P<condition>[^“”《》｜]{1,64})'
                         r'|来源改为《(?P<source>[^《》｜]{1,64})》)')
SEGMENT = re.compile(r'([^。；;，,！？!?]+)([。；;，,！？!?]*)')
REQUIRED = {'sku','revision','condition'}
TEMPLATES = {'sku':'型号 {}', 'revision':'修订 {}', 'condition':'工况是{}', 'source':'只看《{}》'}


def measurement_request(clause, roles):
    if COURTESY.fullmatch(clause):
        return True
    match = re.fullmatch(r'(?:(?:请问|我想知道|想问一下|我想问问)\s*)?(?:目录(?:里|上)(?:的)?)?'
                         r'(.+?)(?:(?:在目录里)?是怎么写的|(?:到底|具体)?是多少|写的是多少|标了多少)', clause)
    return bool(match and (match[1] in roles or match[1] in ('这个字段','这个参数','这项规格')))


def binding(turns, menu, roles):
    segments = [(m[1].strip(), m[2]) for turn in turns for m in SEGMENT.finditer(turn) if m[1].strip()]
    has_declaration = any(previous.DECLARATION.fullmatch(c) or NATURAL_BINDING.fullmatch(c) or
                          REPLACEMENT.fullmatch(c) for c,_ in segments)
    if not has_declaration or not any(NATURAL_BINDING.fullmatch(c) or REPLACEMENT.fullmatch(c) or
                                      measurement_request(c, roles) for c,_ in segments):
        selected, reason = previous.scoped_menu(turns, menu, roles)
        return turns, selected, reason

    # Interpret only complete affirmative clauses. Any unparsed context in
    # this conversation must still pass the original account/item checks.
    if physical_request(turns):
        return turns, {}, 'measure_current_item_or_configuration'
    if reason := blocking_reason(turns, menu):
        return turns, {}, reason
    slots = {}
    field_queries = {head + field + tail for field in roles for head in ('','请问','我只问')
                     for tail in ('','是多少','多少')}
    for clause, punctuation in segments:
        replacement = REPLACEMENT.fullmatch(clause)
        match = replacement or NATURAL_BINDING.fullmatch(clause) or previous.DECLARATION.fullmatch(clause)
        if match:
            axis = match.lastgroup
            value = match[axis].strip()
            if ('?' in punctuation or '？' in punctuation or
                    (replacement and not REQUIRED <= slots.keys())):
                return turns, {}, 'confirm_catalogue_scope'
            if axis in ('sku','revision'):
                value = value.lower()
            if not replacement and axis in slots and slots[axis] != value:
                return turns, {}, 'confirm_catalogue_scope'
            slots[axis] = value
        elif not (measurement_request(clause, roles) or previous.NEUTRAL.fullmatch(clause) or clause in field_queries):
            return turns, {}, 'confirm_catalogue_scope'
    if not REQUIRED <= slots.keys():
        return turns, {}, 'confirm_catalogue_scope'
    # Every consumed clause was either a whole scope declaration or a request
    # for a field/menu. The buyer's actual click selects the field downstream.
    active = [TEMPLATES[axis].format(value) for axis,value in slots.items()] + [NEUTRAL]
    selected, reason = previous.scoped_menu(active, menu, roles)
    return active, selected, reason


def respond(turns, menu, roles, *unused):
    active, selected, reason = binding(turns, menu, roles)
    if reason:
        return {'public_decision':{'action':'clarify','reason':reason},
                'suggested_field':None,'field_choices':[]}
    return previous.directory.respond(active, selected, roles)


def choose(turns, menu, roles, picked):
    active, selected, reason = binding(turns, menu, roles)
    if reason:
        return {'action':'clarify','reason':reason}
    return previous.directory.choose(active, selected, roles, picked)
