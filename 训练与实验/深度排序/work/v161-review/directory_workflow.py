"""Resolve a click against the trusted field directory, then quote the current original."""

from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'v160-review'))
import si_workflow
from catalog import CARD, normalize
from role_choice import AXES


# Only normalize glyphs with a single explicit numeric or unit interpretation.
# In particular, NFKC on the whole value would turn a superscript into a digit.
QUANTITY = re.compile(r'([+＋−－-]?[0-9０-９]+(?:[.．][0-9０-９]+)?)[ \u00a0\u202f]?'
                      r'(℃|℉|％|[\u4e00-\u9fff]+|[A-Za-zμµ%°/]+)')
ASCII_MAGNITUDE = str.maketrans('０１２３４５６７８９．＋－−', '0123456789.+--')
UNIT = {'℃':'°C', '℉':'°F', '％':'%'}


def catalogue_view(menu):
    records, visible = {}, {}
    for key, original in menu.items():
        record = CARD.fullmatch(original)
        body = original
        if record:
            records[key] = record
            quantity = QUANTITY.fullmatch(record['value'])
            if quantity:
                magnitude, unit = quantity.groups()
                start, end = record.span('value')
                value = magnitude.translate(ASCII_MAGNITUDE) + UNIT.get(unit, unit)
                body = original[:start] + value + original[end:]
        visible[key] = body
    return records, visible


def respond(turns, menu, roles, *unused):
    _, visible = catalogue_view(menu)
    first = si_workflow.respond(turns, visible, roles)
    if not first['field_choices']:
        return first
    # The existing gate has opened this family's menu. A directory entry can be
    # meaningful to a buyer even when its page has been withdrawn or conflicts.
    choices = [{'field': field, 'dimensions': {axis: role[axis] for axis in AXES}}
               for field, role in sorted(roles.items())]
    return {**first, 'field_choices': choices}


def choose(turns, menu, roles, picked):
    if (not isinstance(picked, dict) or not picked or
            any(axis not in AXES or not isinstance(v, str) or not v.strip() for axis, v in picked.items())):
        return {'action':'clarify', 'reason':'select_measurement_scope'}
    # Resolve the customer's action over the full directory first. Removing a
    # page must never make an ambiguous selector point uniquely to its sibling.
    candidates = [field for field, role in roles.items() if all(
        isinstance(role.get(axis), str) and normalize(role[axis]) == normalize(value)
        for axis, value in picked.items())]
    if len(candidates) != 1:
        return {'action':'clarify', 'reason':'measurement_scope_not_unique'}
    field = candidates[0]
    records, visible = catalogue_view(menu)
    if not any(rec['field'] == field for rec in records.values()):
        first = si_workflow.respond(turns, visible, roles)
        reason = 'no_applicable_fact' if first['field_choices'] else first['public_decision']['reason']
        return {'action':'clarify', 'reason':reason}
    answer = si_workflow.choose(turns, visible, roles, {axis: roles[field][axis] for axis in AXES})
    if answer['action'] != 'cite':
        return answer
    original = records[answer['card_id']]
    if original['field'] != field:
        return {'action':'clarify', 'reason':'unverified_current_scope'}
    return {**answer, 'value':original['value']}
