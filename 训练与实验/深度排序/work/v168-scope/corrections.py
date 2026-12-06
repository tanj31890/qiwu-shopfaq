"""Bind a confirmed scope correction before constructing or resolving field choices."""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'v166-scope'))
import question_scope as previous
from question_scope import CARD
from current_request import ACCOUNT


AXES = ('sku', 'revision', 'condition', 'source')
LABEL = {'sku': '型号 {}', 'revision': '修订 {}', 'condition': '工况是{}', 'source': '只看《{}》'}
SEGMENT = previous.previous.previous.SEGMENT
MARKER = re.compile(r'(?:刚才|前面|之前|我)?(?:看串了|看错了|说错了|记错了|选错了|更正一下|纠正一下)|我换个资料核对一下')
EDITS = re.compile(
    r'(?:型号(?:改为|更正为|换成)\s*(?P<sku>[A-Za-z][A-Za-z0-9-]{1,30})'
    r'|(?:修订|版本)(?:改为|更正为|换成)\s*(?P<revision>[A-Za-z][0-9]{1,8})'
    r'|工况(?:改为|更正为|换成)\s*(?P<condition>[^《》｜：:]{1,64})'
    r'|(?:来源(?:改为|更正为|换成)|改看|换看|改用)\s*《(?P<source>[^《》｜]{1,64})》)')
REVISION = re.compile(r'(?:修订|版本)\s*[:：]?\s*(?P<revision>[A-Za-z][0-9]{1,8})')


def field_scope(turns):
    values, pending = {}, set()
    edited = False
    for turn in turns:
        marker = False
        for match in SEGMENT.finditer(turn):
            clause, punctuation = match[1].strip(), match[2]
            if MARKER.fullmatch(clause):
                marker = '?' not in punctuation and '？' not in punctuation
                continue
            tail = previous.QUESTION_TAIL.search(clause)
            tentative = bool(tail or '?' in punctuation or '？' in punctuation)
            if tail:
                clause = clause[:tail.start()].rstrip()
            edit = EDITS.fullmatch(clause)
            revision = REVISION.fullmatch(clause)
            found = (edit or revision).groupdict() if (edit or revision) else previous.declarations(clause)
            for axis, value in found.items():
                if not value:
                    continue
                if axis in ('sku', 'revision'):
                    value = value.casefold()
                if tentative:
                    if marker or edit or (axis == 'revision' and revision and not value.startswith('r')):
                        edited = True
                    pending.add(axis)
                elif edit or marker:
                    if axis not in values:
                        return 'confirm_catalogue_scope', {}
                    values[axis] = value
                    pending.discard(axis)
                    edited = True
                elif axis in values and values[axis] != value:
                    pending.add(axis)
                else:
                    values[axis] = value
                    pending.discard(axis)
            if not found:
                marker = False
    if not edited:
        return None, None
    if pending or set(values) != set(AXES):
        return 'confirm_catalogue_scope', {}
    return None, values


def bind(turns, menu):
    reason, values = field_scope(turns)
    if values is None or reason:
        return turns, menu, reason, values is not None
    if previous.physical_request(turns):
        return turns, {}, 'measure_current_item_or_configuration', True
    if ACCOUNT.search('\n'.join(turns)):
        return turns, {}, 'order_or_item_requires_authority', True
    if reason := previous.blocking_reason(turns, menu):
        return turns, {}, reason, True
    chosen = {}
    for key, text in menu.items():
        record = CARD.fullmatch(text)
        if not record:
            return turns, {}, 'unrecognized_catalogue', True
        if all((record[axis].casefold() if axis in ('sku','revision') else record[axis]) == value
               for axis, value in values.items()):
            chosen[key] = text
    if not chosen:
        return turns, {}, 'unverified_current_scope', True
    active = [LABEL[name].format(values[name]) for name in AXES] + ['请列出可选字段']
    return active, chosen, None, True


def respond(turns, menu, roles, *unused):
    active, chosen, reason, corrected = bind(turns, menu)
    if reason:
        return previous.withheld(reason)
    if not corrected:
        return previous.respond(turns, menu, roles)
    return previous.previous.exact_scope.directory.respond(active, chosen, roles)


def choose(turns, menu, roles, picked):
    active, chosen, reason, corrected = bind(turns, menu)
    if reason:
        return {'action': 'clarify', 'reason': reason}
    if not corrected:
        return previous.choose(turns, menu, roles, picked)
    return previous.previous.exact_scope.directory.choose(active, chosen, roles, picked)
