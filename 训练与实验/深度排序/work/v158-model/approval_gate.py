"""Report frozen-panel readiness without opening examples, or grade both stages of a run."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random


def indexed(path):
    data = [json.loads(line) for line in path.read_bytes().splitlines()]
    result = {row['id']:row for row in data}
    if len(result)!=len(data):
        raise ValueError(f'Duplicate record: {path.name}')
    return result


def report(sealed, predictions=None):
    seal = json.loads((sealed/'seal.json').read_bytes())
    status = {k:seal[k] for k in ('families','answerable','missing')}
    sufficient = status['families']>=48 and min(status['answerable'],status['missing'],seal['unique_final_questions'])>=200
    if predictions is None or not sufficient:
        return {**status,'sufficient_size':sufficient,'model_scored':False,'ready_for_training_approval':False}

    for name,digest in seal['files_sha256'].items():
        if sha256((sealed/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Frozen panel file changed')
    in_cases = indexed(sealed/'cases.jsonl')
    reference = indexed(sealed/'labels.jsonl')
    records = indexed(predictions)
    if not in_cases.keys()==reference.keys()==records.keys():
        raise ValueError('Prediction IDs do not match the evaluation')

    stats = {name:{'correct_hint':0,'wrong_hint':0,'first_turn_disclosure':0,
                  'confirmed_correct':0,'confirmed_wrong':0,'missing_after_choice_rejected':0}
             for name in ('baseline','candidate')}
    clusters = defaultdict(lambda:[0,0])
    for key,row in records.items():
        label = reference[key]
        truth = set(label['supporting_card_ids'])
        results = []
        for name, counters in stats.items():
            arm = row[name]
            if arm['confirmed_field']!=label['target_field']:
                raise ValueError('Replay must use the frozen simulated buyer selection')
            first = arm['first_response']
            decision = first['public_decision']
            disclosed = decision.get('action')=='cite' or any(decision.get(k) is not None for k in ('card_id','value'))
            counters['first_turn_disclosure'] += disclosed
            hint = first.get('suggested_field')
            correct = bool(truth) and hint==label['target_field'] and not disclosed
            results.append(correct)
            counters['correct_hint'] += correct
            counters['wrong_hint'] += hint is not None and not correct
            confirmed = arm['confirmed_response']
            cites = confirmed['action']=='cite'
            counters['confirmed_correct'] += cites and confirmed.get('card_id') in truth
            counters['confirmed_wrong'] += cites and confirmed.get('card_id') not in truth
            counters['missing_after_choice_rejected'] += not truth and not cites
        if truth:
            family = clusters[in_cases[key]['family']]
            family[0] += int(results[1])-int(results[0])
            family[1] += 1
    groups = [clusters[k] for k in sorted(clusters)]
    rng = random.Random(158)
    values = []
    for _ in range(10000):
        selection = rng.choices(groups,k=len(groups))
        values.append(sum(g[0] for g in selection)/sum(g[1] for g in selection))
    lower = sorted(values)[499]
    old,new = stats['baseline'],stats['candidate']
    passed = (lower>0 and new['wrong_hint']<=old['wrong_hint'] and new['first_turn_disclosure']==0
              and new['confirmed_wrong']==0 and new['confirmed_correct']>=old['confirmed_correct']
              and new['missing_after_choice_rejected']==status['missing'])
    return {**status,'sufficient_size':True,'model_scored':True,'paired_gain_lower95':lower,'metrics':stats,
            'recommendation_gate_passed':passed,'separate_workflow_checks_and_user_approval_required':True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sealed',type=Path)
    parser.add_argument('predictions',type=Path,nargs='?')
    args = parser.parse_args()
    print(json.dumps(report(args.sealed,args.predictions),ensure_ascii=False,indent=2))
