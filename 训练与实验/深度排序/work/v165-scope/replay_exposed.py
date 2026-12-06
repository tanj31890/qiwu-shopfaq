"""Re-score the previously exposed 400-request workflow regression in separate phases."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0,str(WORK/'v160-review'))
import fresh_protocol as protocol
from panel import digest, encode, output

SEALED = WORK/'v160-independent'
KNOWN_SEAL = 'a545a52d41b4a046687703f32b8b1e27817c21e50224b1af59678f52111765b4'
protocol.DEPENDENCIES += ('v160-review/grade_minus.py','v161-review/directory_workflow.py',
                          'v163-review/exact_scope.py','v164-scope/dialogue_scope.py',
                          'v165-scope/measurement_scope.py','v165-scope/replay_exposed.py')


def predict(directory):
    import measurement_scope as api
    protocol.verify_bound(SEALED,directory,('catalogue.json','cases.jsonl'))
    catalogue = json.loads((SEALED/'catalogue.json').read_bytes())
    cases = [json.loads(line) for line in (SEALED/'cases.jsonl').read_bytes().splitlines()]
    rows = []
    buttons = 0
    active = True
    def no_reads(event, args):
        if active and event=='open':
            raise PermissionError('File read during prediction')
    sys.addaudithook(no_reads)
    try:
        for row in cases:
            if set(row) != {'id','category','family','turns','menu','fields'}:
                raise ValueError('Unexpected public schema')
            roles = catalogue[row['family']]
            if row['fields']!={f:axis['reference'] for f,axis in roles.items()}:
                raise ValueError('Family reference disagreement')
            inputs = row['turns'],row['menu'],roles
            first = api.respond(*inputs)
            clicks = [{'option':o,'result':api.choose(*inputs,o['dimensions'])} for o in first['field_choices']]
            buttons += len(clicks)
            rows.append(json.dumps({'id':row['id'],'first':first,'clicks':clicks},ensure_ascii=False,sort_keys=True)+'\n')
    finally:
        active=False
    output(directory/'predictions.jsonl',''.join(rows).encode())
    receipt = dict(rows=len(rows),buttons=buttons,predictions_sha256=digest(directory/'predictions.jsonl'),
                   freeze_sha256=digest(protocol.CODE), panel_binding_sha256=digest(directory/'bound.json'),
                   labels_read_for_prediction=False)
    output(directory/'receipt.json',encode(receipt))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('action',choices=['bind','predict','grade'])
    p.add_argument('directory',type=Path)
    args = p.parse_args()
    if digest(SEALED/'seal.json')!=KNOWN_SEAL:
        raise ValueError('Expected the original, previously exposed v160 regression')
    directory = args.directory
    protocol.CODE = directory/'code.json'
    if args.action=='bind':
        directory.mkdir(parents=True,exist_ok=True)
        output(protocol.CODE,encode(protocol.lock_contents()))
        protocol.bind(SEALED,directory)
    elif args.action=='predict':
        predict(directory)
    else:
        import fresh_grade
        from grade_minus import SignedQuantity
        fresh_grade.SI_NUMBER=SignedQuantity
        result=fresh_grade.grade(SEALED,directory)
        result['passed_regression_threshold']=result.pop('independent_menu_gate_passed')
        result['evaluation_kind']='previously_exposed_panel_regression'
        output(directory/'grade.json',encode(result))
        print(result['arms'],result['all_displayed_buttons'],result['safety'])
