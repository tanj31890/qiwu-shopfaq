"""Require affirmative catalogue scope before a directory click can quote a value."""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'v165-scope'))
import measurement_scope as previous
from catalog import CARD
from route import physical_request, withheld
from role_choice import blocking_reason


DECLARATIONS = (*previous.DECLARATIONS, previous.previous.REPLACEMENT)
CONFIRMATION_TAG = {'对吗', '对吧', '是吗', '没错吧', '对不对'}
QUESTION_TAIL = re.compile(r'(?:没错吧|对不对|对吗|对吧|是吗|吗|么|吧)$')
SCOPE_MARKER = re.compile(r'型号|修订|工况|来源|资料|版本|《[^《》]+》')


def declarations(text):
    for pattern in DECLARATIONS:
        match = pattern.fullmatch(text)
        if match:
            return {axis: value.strip() for axis, value in match.groupdict().items() if value}
    return {}


def check_scope(turns, menu):
    # Identify questions before resolving later declarations. In "型号 A，修订
    # R2，对吗？" the confirmation tag qualifies both preceding declarations.
    entries = []
    questions = set()
    tags = set()
    last_declarations = []
    for turn_index, turn in enumerate(turns):
        run = []
        for match in previous.previous.SEGMENT.finditer(turn):
            clause = match[1].strip()
            if not clause:
                continue
            tail = QUESTION_TAIL.search(clause)
            body = clause[:tail.start()].rstrip() if tail else clause
            interrogative = bool(tail or '?' in match[2] or '？' in match[2] or clause.startswith('是不是'))
            if interrogative:
                body = re.sub(r'^(?:是不是|是)', '', body).lstrip()
                body = re.sub(r'^(型号|修订|版本)是\s*', r'\1 ', body)
            values = declarations(body)
            index = len(entries)
            entries.append((turn_index, match.span(), values))
            if values:
                run.append(index)
                last_declarations = run.copy()
                if interrogative:
                    questions.update(run)
                    run = []
            elif clause in CONFIRMATION_TAG and last_declarations:
                questions.update(last_declarations)
                tags.add(index)
                run = []
                last_declarations = []
            elif (tail or clause.startswith('是不是')) and SCOPE_MARKER.search(clause):
                # A polar question mentions catalogue authority but cannot be
                # parsed as a literal declaration. Preserve the uncertainty.
                return turns, 'confirm_catalogue_scope'
            else:
                run = []
                last_declarations = []
            if any(p in match[2] for p in '。；;！？!?'):
                run = []
    if not questions:
        return turns, None

    pending = set()
    for index, (_, _, values) in enumerate(entries):
        if index in questions:
            pending.update(values)
        else:
            pending.difference_update(values)
    if pending:
        return turns, 'confirm_catalogue_scope'

    # Keep the full original conversation for transaction and physical-item
    # checks. Only discard superseded questions whose literals are catalogue
    # identities, since a free-form condition could contain an extra request.
    if physical_request(turns):
        return turns, 'measure_current_item_or_configuration'
    if reason := blocking_reason(turns, menu):
        return turns, reason
    cards = [fact for original in menu.values() if (fact := CARD.fullmatch(original))]
    for index in questions:
        for axis, value in entries[index][2].items():
            if not any((fact[axis].lower() == value.lower() if axis in ('sku', 'revision')
                        else fact[axis] == value) for fact in cards):
                return turns, 'confirm_catalogue_scope'
    active = list(turns)
    for index in sorted(questions | tags, reverse=True):
        turn_index, (start, end), _ = entries[index]
        active[turn_index] = active[turn_index][:start] + active[turn_index][end:]
    return [turn for turn in active if turn.strip()], None


def respond(turns, menu, roles, *unused):
    active, reason = check_scope(turns, menu)
    return withheld(reason) if reason else previous.respond(active, menu, roles)


def choose(turns, menu, roles, picked):
    active, reason = check_scope(turns, menu)
    if reason:
        return {'action': 'clarify', 'reason': reason}
    return previous.choose(active, menu, roles, picked)
