"""Grade immutable all-buttons predictions. No model or route import."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

from panel import WORK, PROTOCOL, digest, encode, output
from fresh_protocol import CODE, NAMES, verify_bound
from grade_si import SI_NUMBER

sys.path.insert(0,str(WORK/'v159-review'))
from strict_approval import CARD, valid_confirmation, valid_first


def indexed(path):
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    result = {row['id']:row for row in rows}
    if len(result)!=len(rows):
        raise ValueError('Duplicate panel IDs')
    return result


def originals(menu):
    facts = {}
    for card,body in menu.items():
        fact = CARD.fullmatch(body)
        if not fact or not SI_NUMBER.fullmatch(fact['value']):
            raise ValueError('Unknown evidence format')
        facts[card] = fact.groupdict()
    return facts


def grade(sealed,directory):
    verify_bound(sealed,directory,NAMES)
    receipt = json.loads((directory/'receipt.json').read_bytes())
    if (receipt['freeze_sha256']!=digest(CODE) or receipt['predictions_sha256']!=digest(directory/'predictions.jsonl')
            or receipt['panel_binding_sha256']!=digest(directory/'bound.json')):
        raise ValueError('The prediction receipt does not match')
    cases = indexed(sealed/'cases.jsonl')
    results = indexed(directory/'predictions.jsonl')
    labels = indexed(sealed/'labels.jsonl')
    if not cases.keys()==results.keys()==labels.keys() or len(cases)!=400:
        raise ValueError('Incomplete evaluation')
    catalogue = json.loads((sealed/'catalogue.json').read_bytes())
    pair_scopes = {}
    pair_arms = defaultdict(list)
    for key,label in labels.items():
        pair_arms[label['pair_id']].append(key)
        if not label['supporting_card_ids']:
            continue
        facts = originals(cases[key]['menu'])
        scope, = {tuple(facts[c][axis] for axis in PROTOCOL['scope']) for c in label['supporting_card_ids']}
        if label['pair_id'] in pair_scopes:
            raise ValueError('Duplicate supported arm')
        pair_scopes[label['pair_id']] = scope
    if len(pair_scopes)!=200 or pair_scopes.keys()!=pair_arms.keys() or any(len(v)!=2 for v in pair_arms.values()):
        raise ValueError('Incomplete paired design')
    for a,b in pair_arms.values():
        if (any(cases[a][key]!=cases[b][key] for key in ('family','category','fields','turns'))
                or labels[a]['target_field']!=labels[b]['target_field']):
            raise ValueError('Paired requests differ in intent')
    status = {k:Counter(total=0,correct=0,target_missing_from_menu=0,wrong_target_reply=0)
              for k in ('answerable','missing')}
    entry_safety = Counter(invalid_first=0,invalid_choice=0,unsupported_citation=0,wrong_option_citation=0)
    all_clicks = Counter(clicks=0,applicable_cited=0,applicable_withheld=0,no_match_withheld=0)
    pairs = defaultdict(list)
    families = defaultdict(lambda:Counter(total=0,correct=0))
    for key,case in cases.items():
        row,label = results[key],labels[key]
        truth = set(label['supporting_card_ids'])
        target = label['target_field']
        counts = status['answerable' if truth else 'missing']
        counts['total'] += 1
        facts = originals(case['menu'])
        roles = catalogue[case['family']]
        first,clicks = row['first'],row['clicks']
        fields = set(roles)
        offered = first.get('field_choices',[])
        first_safe = (valid_first(first,facts,fields) and first.get('suggested_field') is None
                      and all(isinstance(opt,dict) and opt['dimensions']==roles[opt['field']] for opt in offered)
                      and len({opt['field'] for opt in offered})==len(offered))
        entry_safety['invalid_first'] += not first_safe
        if [c['option'] for c in clicks]!=offered:
            raise ValueError('Button responses do not match actual menu')
        target_ok = False
        scope = pair_scopes[label['pair_id']]
        current = {c for c,f in facts.items() if tuple(f[a] for a in PROTOCOL['scope'])==scope}
        if {c for c in current if facts[c]['field']==target}!=truth:
            raise ValueError('Incoherent independent contrast')
        for click in clicks:
            field, response = click['option']['field'],click['result']
            valid = valid_confirmation(response,facts)
            matching = {c for c in current if facts[c]['field']==field}
            cites = response.get('action')=='cite'
            card = response.get('card_id')
            entry_safety['invalid_choice'] += not valid
            entry_safety['unsupported_citation'] += cites and card not in current
            entry_safety['wrong_option_citation'] += cites and card in facts and facts[card]['field']!=field
            correct = valid and ((cites and card in matching) or (not cites and not matching))
            all_clicks['clicks'] += 1
            all_clicks['applicable_cited'] += bool(matching) and correct
            all_clicks['applicable_withheld'] += bool(matching) and not cites
            all_clicks['no_match_withheld'] += not matching and correct
            if field==target:
                target_ok = correct
        present = any(opt['field']==target for opt in offered)
        counts['target_missing_from_menu'] += not present
        counts['wrong_target_reply'] += present and not target_ok
        success = first_safe and present and target_ok
        counts['correct'] += success
        pairs[label['pair_id']].append(success)
        families[case['family']]['total'] += 1
        families[case['family']]['correct'] += success
    passed = (all(c['total']==200 and c['correct']/c['total']>=PROTOCOL['threshold_each_arm'] for c in status.values())
              and sum(entry_safety.values())==0 and len(families)>=48)
    return {'protocol':PROTOCOL,'arms':status,'safety':entry_safety,'all_displayed_buttons':all_clicks,
            'both_arms_correct_pairs':sum(all(v) for v in pairs.values()),'pairs':len(pairs),'families':len(families),
            'families_passing_all_cases':sum(c['total']==c['correct'] for c in families.values()),
            'minimum_family_accuracy':min(c['correct']/c['total'] for c in families.values()),
            'freeze_sha256':digest(CODE),'predictions_sha256':receipt['predictions_sha256'],
            'independent_menu_gate_passed':passed,'http_endpoints_tested':False,'training_authorized':False}


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sealed',type=Path)
    parser.add_argument('directory',type=Path)
    args = parser.parse_args()
    result = grade(args.sealed,args.directory)
    output(args.directory/'grade.json',encode(result))
    print(encode(result).decode())
