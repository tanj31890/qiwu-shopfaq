"""Lock the candidate, predict all clicks without labels, then reuse the v160 grader."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / 'v160-review'))
import fresh_protocol as protocol
from panel import digest, encode, output

CODE = HERE / 'code.json'
protocol.CODE = CODE
protocol.DEPENDENCIES = (*protocol.DEPENDENCIES, 'v160-review/grade_minus.py',
                         'v161-review/directory_workflow.py', 'v161-review/check_directory.py',
                         'v161-review/replay.py')


def predict(sealed, directory):
    import directory_workflow as api
    protocol.verify_bound(sealed, directory, ('catalogue.json', 'cases.jsonl'))
    catalogue = json.loads((sealed / 'catalogue.json').read_bytes())
    rows = [json.loads(line) for line in (sealed / 'cases.jsonl').read_bytes().splitlines()]
    replies = []
    active = True

    def no_reads(event, args):
        if active and event == 'open':
            raise PermissionError('File access during prediction')

    sys.addaudithook(no_reads)
    count = 0
    try:
        for row in rows:
            if set(row) != {'id','category','family','turns','menu','fields'}:
                raise ValueError('Unexpected public request metadata')
            roles = catalogue[row['family']]
            if row['fields'] != {f:axes['reference'] for f, axes in roles.items()}:
                raise ValueError('Catalogue binding mismatch')
            turns, menu = row['turns'], row['menu']
            first = api.respond(turns, menu, roles)
            clicks = [{'option':opt, 'result':api.choose(turns, menu, roles, dict(opt['dimensions']))}
                      for opt in first['field_choices']]
            count += len(clicks)
            replies.append(json.dumps({'id':row['id'],'first':first,'clicks':clicks},
                                      ensure_ascii=False, sort_keys=True) + '\n')
    finally:
        active = False
    output(directory / 'predictions.jsonl', ''.join(replies).encode())
    receipt = dict(rows=len(rows), buttons=count, freeze_sha256=digest(CODE),
                   panel_binding_sha256=digest(directory / 'bound.json'),
                   predictions_sha256=digest(directory / 'predictions.jsonl'), labels_read_for_prediction=False)
    output(directory / 'receipt.json', encode(receipt))
    return receipt


def grade(sealed, directory):
    import fresh_grade
    from grade_minus import SignedQuantity
    fresh_grade.SI_NUMBER = SignedQuantity
    fresh_grade.CODE = CODE
    result = fresh_grade.grade(sealed, directory)
    result['evaluation_kind'] = 'previously_exposed_panel_regression'
    result['passed_regression_threshold'] = result.pop('independent_menu_gate_passed')
    output(directory / 'grade.json', encode(result))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['freeze','bind','predict','grade'])
    parser.add_argument('sealed', type=Path, nargs='?')
    parser.add_argument('directory', type=Path, nargs='?')
    args = parser.parse_args()
    if args.action == 'freeze':
        output(CODE, encode(protocol.lock_contents()))
        print(digest(CODE))
    else:
        if args.sealed is None or args.directory is None:
            parser.error('Directory of sealed inputs and a run directory are required')
        fn = {'bind':protocol.bind, 'predict':predict, 'grade':grade}[args.action]
        print(encode(fn(args.sealed, args.directory)).decode())
