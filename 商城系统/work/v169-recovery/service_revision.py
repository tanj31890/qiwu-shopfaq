"""Use a continued classifier only once a withdrawn read has a clear replacement."""

from functools import lru_cache
import json
from pathlib import Path
import re

from service_intent import ASK, CLAUSES, READ_REQUEST, classify_service_intent
from service_intent_model import FORMAT, LABELS, rank


WEIGHT = Path(__file__).with_name('service-intent-revision.json')
WITHDRAWN = re.compile(
    r'^(?:(?:我|也|还|这次|暂时|今天|现在|先|算了|还是|请|麻烦)\s*)*'
    r'(?:不(?:用|必|要|再|想|打算)?|别(?:再)?|不是(?:要|想)?|暂缓)'
    r'(?:查询|查|看|核实|核对|问|了解|管|提|对账)'
)
REPLACEMENT = re.compile(r'^(?:(?:我|那|现在|今天|这次)\s*)*(?:改(?:查|看|问)|只(?:想|要|问|看|查)|换个问题)')
THIRD_PARTY = re.compile(r'(?:他|她|同学|朋友|同事|其他人)(?:们)?(?:本人|自己)(?:所)?(?:选|买|拍|订|下单|申请)(?:中|了|过)?的')


def revised_read(text):
    parts = [part.strip() for part in CLAUSES.split(text) if part.strip()]
    discarded = [i for i, part in enumerate(parts) if WITHDRAWN.match(part)]
    if not discarded:
        return None
    if discarded[-1] == len(parts) - 1:
        return '' if len(discarded) == len(parts) else None
    index = discarded[-1]
    after = parts[index + 1:]
    if (any(ASK.search(part) or READ_REQUEST.search(part) for i, part in enumerate(parts[:index]) if i not in discarded)
            and not REPLACEMENT.match(after[0])):
        return None
    return '，'.join(after)


@lru_cache(maxsize=1)
def revision_model():
    model = json.loads(WEIGHT.read_bytes())
    if model['format'] != FORMAT or tuple(model['labels']) != LABELS:
        raise ValueError('Unexpected service continuation format')
    return model


def proposal(text, model):
    label, margin = rank(text, model)
    threshold = model['minimum_margin'].get(label)
    return label if threshold is not None and margin >= threshold else None


def route(text, *, enable_continuation=True, candidate=None, on_model=None, on_revision_model=None):
    focused = revised_read(text)
    if focused is None:
        return classify_service_intent(text, on_model=on_model)
    if not focused or THIRD_PARTY.search(focused):
        return None
    parent = classify_service_intent(focused, on_model=on_model)
    if parent is not None or not enable_continuation:
        return parent
    model = revision_model() if candidate is None else candidate
    return classify_service_intent(focused, proposal=lambda message: proposal(message, model),
                                   on_model=on_revision_model or on_model)
