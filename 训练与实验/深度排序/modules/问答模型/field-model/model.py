"""Rank intent fields before checking whether the selected field has applicable evidence."""

import argparse
import json
import re
from pathlib import Path
import sys

import numpy as np

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK/'v153-acceptance'))
from catalog import decide, confirm_field, field_options, normalize


FEATURES = ('name_exact','name_chars','name_bigrams','definition_chars','definition_bigrams',
            'definition_trigrams','last_definition_bigrams','name_best_span')
TERMS = re.compile(r'[\u3400-\u9fff]+|[a-z]+')
RECEIVED_ITEM = re.compile(r'(?:我手里|我手上|我这边)(?:实际)?(?:拿到|收到|在用)|'
                           r'(?:到货后|拆箱后|签收后)(?:这|那)(?:件|个|台)|已收(?:到|货)的(?:这|那)?(?:件|台|个)')
LATEST_SOURCE = re.compile(r'(?:只|仅)(?:能|准|可|允许|授权)?(?:看|用|查|读|引用|参考)|(?:改|换)(?:看|用|查|读|成)\s*《')
SCOPE_UPDATE = re.compile(r'现在(?:是|指|改|换)|(?:改|换)(?:成|到|为|用)|更正|以.+为准')


def follows_scope(turns, bound):
    """A newly declared scope must be reflected in the verified catalogue record."""
    if RECEIVED_ITEM.search('\n'.join(turns)):
        return False
    last_source = next((t for t in reversed(turns) if LATEST_SOURCE.search(t)), None)
    if last_source is not None and (not bound.get('source') or normalize(bound['source']) not in normalize(last_source)):
        return False
    last_condition = next((t for t in reversed(turns)
                           if SCOPE_UPDATE.search(t) and ('工况' in t or '使用条件' in t)), None)
    if last_condition is not None and normalize(bound['condition']) not in normalize(last_condition):
        return False
    return True


def ngrams(text, size):
    return {span[i:i+size] for span in TERMS.findall(normalize(text))
            for i in range(len(span)-size+1)}


def coverage(a, b):
    return len(a & b)/max(1, len(b))


def representation(turns, definitions, semantic=None):
    fields = sorted(definitions)
    if not turns or len(fields) < 2:
        raise ValueError('Expected contextual turns and at least two catalogue fields')
    # Last-turn cues get an independent channel while earlier intent can still survive a scope-only correction.
    last = normalize(turns[-1])
    context = '\n'.join(turns[-4:])
    query = [ngrams(context, n) for n in (1, 2, 3)]
    last_bigrams = ngrams(last, 2)
    features = []
    if semantic is not None and set(semantic) != definitions.keys():
        raise ValueError('Semantic scores must cover every declared field')
    for field in fields:
        name = [ngrams(field, n) for n in (1, 2)]
        body = [ngrams(field+'。'+definitions[field], n) for n in (1, 2, 3)]
        x = [float(normalize(field) in last), coverage(query[0], name[0]), coverage(query[1], name[1]),
             *(coverage(a, b) for a, b in zip(query, body)), coverage(last_bigrams, body[1]),
             max(coverage(ngrams(turn, 2), name[1]) for turn in turns[-4:])]
        if semantic is not None:
            score = float(semantic[field])
            x.extend((np.tanh(score/4), np.tanh((score-max(v for f,v in semantic.items() if f != field))/4)))
        features.append(x)
    matrix = np.asarray(features, dtype=float)
    if not np.isfinite(matrix).all():
        raise ValueError('Nonfinite intent features')
    return fields, matrix


def choose(fields, logits):
    ranking = np.argsort(-logits, kind='stable')
    first, second = ranking[:2]
    return fields[first], float(logits[first]-logits[second])


def inspect_selection(turns, menu, field):
    public = decide(turns, menu)
    if public.get('action') == 'cite' and not follows_scope(turns, public['scope']):
        return {'action':'clarify', 'reason':'unverified_current_scope'}, None
    if public.get('reason') != 'unresolved_scope':
        return public, None
    verified = confirm_selection(turns, menu, field)
    if verified.get('action') == 'cite':
        return public, verified
    return public, None


def confirm_selection(turns, menu, field):
    """The caller can invoke this only after the buyer actually selects a field."""
    answer = confirm_field(turns, menu, field)
    if answer.get('action') == 'cite' and not follows_scope(turns, answer['scope']):
        return {'action':'clarify', 'reason':'unverified_current_scope'}
    return answer


def suggest(turns, menu, definitions, fitted, semantic=None):
    """Return a field hint only. An explicit customer choice is still needed before citing."""
    if (fitted['mode'] == 'semantic') != (semantic is not None):
        raise ValueError('Model feature mode does not match supplied evidence')
    fields, matrix = representation(turns, definitions, semantic)
    policy = fitted.get('policy', 'learned')
    if policy == 'frozen_bge' and semantic is not None:
        logits = np.asarray([semantic[field] for field in fields], dtype=float)
    elif policy == 'learned':
        logits = matrix @ np.asarray(fitted['weights'])
    else:
        raise ValueError('Unknown field-ranking policy')
    key, margin = choose(fields, logits)
    public, verification = inspect_selection(turns, menu, key)
    warranted = verification is not None and confirmation_passes(margin, fitted['threshold'])
    return {'public_decision':public, 'suggested_field':key if warranted else None}


def confirmation_passes(margin, threshold):
    return threshold is not None and margin > 0 and margin >= threshold


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path)
    parser.add_argument('request', type=Path)
    args = parser.parse_args()
    config = json.loads(args.model.read_bytes())
    request = json.loads(args.request.read_bytes())
    if 'confirmed_field' in request:
        result = confirm_selection(request['turns'],request['menu'],request['confirmed_field'])
    else:
        result = suggest(request['turns'],request['menu'],request['fields'],config,request.get('semantic'))
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))
