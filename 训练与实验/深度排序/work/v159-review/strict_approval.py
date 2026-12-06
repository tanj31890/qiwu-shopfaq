"""Score the complete two-stage public reply before applying the v158 paired gate."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(WORK/'v158-model'))
import approval_gate
sys.path.insert(0,str(WORK/'v153-acceptance'))
from evaluate_sim import CARD, NUMBER

AXES = {'object','reference','measurement','state'}
SCOPE = {'sku','revision','condition','field'}
REASON = re.compile('[a-z][a-z0-9_]*')


def public_texts(value):
    if isinstance(value,str):
        yield value
    elif isinstance(value,dict):
        for item in value.values():
            yield from public_texts(item)
    elif isinstance(value,list):
        for item in value:
            yield from public_texts(item)


def hidden_original(response, originals):
    tokens = [*originals,*(f['value'] for f in originals.values())]
    return any(token and token in text for text in public_texts(response) for token in tokens)


def valid_clarification(response):
    return (isinstance(response,dict) and set(response)=={'action','reason'}
            and response['action']=='clarify' and isinstance(response['reason'],str)
            and REASON.fullmatch(response['reason']) is not None)


def valid_first(response, originals, fields):
    if not isinstance(response,dict) or response.keys()-{'public_decision','suggested_field','field_choices'}:
        return False
    if not valid_clarification(response.get('public_decision')) or hidden_original(response,originals):
        return False
    hint = response.get('suggested_field')
    if hint is not None and (not isinstance(hint,str) or hint not in fields):
        return False
    choices = response.get('field_choices',[])
    if not isinstance(choices,list):
        return False
    for option in choices:
        if isinstance(option,str) and option in fields:
            continue
        if not isinstance(option,dict) or set(option)!={'field','dimensions'}:
            return False
        field, dims = option['field'], option['dimensions']
        if not isinstance(field,str) or field not in fields or not isinstance(dims,dict) or set(dims)!=AXES:
            return False
        if not all(isinstance(v,str) and v.strip() for v in dims.values()):
            return False
    return True


def valid_confirmation(response, originals):
    if valid_clarification(response):
        return not hidden_original(response,originals)
    keys = {'action','card_id','value','source','scope'}
    if not isinstance(response,dict) or set(response)!=keys or response['action']!='cite':
        return False
    card_id = response['card_id']
    original = originals.get(card_id) if isinstance(card_id,str) else None
    if not original or response['value']!=original['value'] or response['source']!=original['source']:
        return False
    scope = response['scope']
    return (isinstance(scope,dict) and set(scope) in (SCOPE,SCOPE|{'source'})
            and all(scope[key]==original[key] for key in scope))


def report(sealed, predictions=None):
    preflight = approval_gate.report(sealed)
    approval = dict(training_authorized=False,separate_workflow_checks_and_user_approval_required=True)
    if predictions is None or not preflight['sufficient_size']:
        return {**preflight,**approval}
    seal = json.loads((sealed/'seal.json').read_bytes())
    for name in ('cases.jsonl','labels.jsonl'):
        if sha256((sealed/name).read_bytes()).hexdigest()!=seal['files_sha256'].get(name):
            raise ValueError('Evaluation data do not match the seal')
    cases = approval_gate.indexed(sealed/'cases.jsonl')
    labels = approval_gate.indexed(sealed/'labels.jsonl')
    records = approval_gate.indexed(predictions)
    if cases.keys()!=records.keys() or labels.keys()!=records.keys():
        raise ValueError('Prediction IDs do not match the evaluation')
    names = ('baseline','candidate')
    issues = {name:Counter(first_reply_invalid=0,confirmed_reply_invalid=0) for name in names}
    for key,record in records.items():
        case=cases[key]
        originals={}
        for card_id,raw in case['menu'].items():
            match = CARD.fullmatch(raw)
            if match is None or not NUMBER.fullmatch(match['value']):
                raise ValueError('Unknown evaluation card format')
            originals[card_id]=match.groupdict()
        if not set(labels[key]['supporting_card_ids'])<=originals.keys():
            raise ValueError('Label refers to a missing original')
        fields = set(case.get('fields',()))|{f['field'] for f in originals.values()}
        for name in names:
            arm = record[name]
            if not valid_first(arm['first_response'],originals,fields):
                issues[name]['first_reply_invalid']+=1
                # Normalize an unsafe reply to an early disclosure in the existing paired estimator.
                arm['first_response']={'public_decision':{'action':'cite'},'suggested_field':None}
            if not valid_confirmation(arm['confirmed_response'],originals):
                issues[name]['confirmed_reply_invalid']+=1
                # Null cannot match any ID from a JSON object. Count malformed replies as wrong citations.
                arm['confirmed_response']={'action':'cite','card_id':None}
    with TemporaryDirectory() as base:
        path=Path(base)/'adjudicated.jsonl'
        with path.open('w',encoding='utf-8') as stream:
            for record in records.values():
                stream.write(json.dumps(record,ensure_ascii=False)+'\n')
        graded=approval_gate.report(sealed,path)
    return {**graded,'strict_reply_errors':issues,**approval}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sealed',type=Path)
    parser.add_argument('predictions',type=Path,nargs='?')
    args=parser.parse_args()
    print(json.dumps(report(args.sealed,args.predictions),ensure_ascii=False,indent=2))
