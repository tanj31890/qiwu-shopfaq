"""Bind a new independent panel only after freezing the repaired choice interface and grader."""

import argparse
import json
from pathlib import Path
import sys

from panel import HERE, WORK, PROTOCOL, digest, encode, output

CODE = HERE/'fresh-code.json'
DEPENDENCIES = (
    'v153-acceptance/v152-field-aliases.json','v153-acceptance/replay.py','v153-acceptance/evaluate_sim.py',
    'v153-acceptance/catalog.py','v155-model/model.py','v156-model/guard.py','v156-model/intent.py',
    'v157-model/current_request.py','v158-model/role_choice.py','v159-model/query_axes.py','v159-model/route.py',
    'v159-review/strict_approval.py','v158-model/approval_gate.py','v160-review/menu_workflow.py',
    'v160-review/si_workflow.py','v160-review/panel.py','v160-review/grade_menu.py','v160-review/grade_si.py',
    'v160-review/check_si.py','v160-review/fresh_grade.py','v160-review/fresh_protocol.py'
)
NAMES = ('cases.jsonl','labels.jsonl','catalogue.json')


def lock_contents():
    return {'protocol':PROTOCOL,'files':{name:digest(WORK/name) for name in DEPENDENCIES}}


def verify_code():
    if json.loads(CODE.read_bytes())!=lock_contents():
        raise ValueError('Code differs from the preregistered candidate')


def bind(sealed,directory):
    verify_code()
    manifest = json.loads((sealed/'seal.json').read_bytes())
    # Binding reads only the author's seal. Prediction verifies the two allowed
    # inputs, and only the subsequent, independent scoring process reads labels.
    hashes = {name:manifest['files_sha256'][name] for name in NAMES}
    directory.mkdir(exist_ok=True,parents=True)
    receipt = {'code_sha256':digest(CODE),'seal_sha256':digest(sealed/'seal.json'),'files':hashes}
    output(directory/'bound.json',encode(receipt))
    return receipt


def verify_bound(sealed,directory,names):
    verify_code()
    receipt = json.loads((directory/'bound.json').read_bytes())
    if receipt['code_sha256']!=digest(CODE) or receipt['seal_sha256']!=digest(sealed/'seal.json'):
        raise ValueError('Panel binding differs')
    for name in names:
        if digest(sealed/name)!=receipt['files'][name]:
            raise ValueError('Input differs from independent seal')


def predict(sealed,directory):
    import si_workflow
    verify_bound(sealed,directory,('catalogue.json','cases.jsonl'))
    for filename in ('predictions.jsonl','receipt.json'):
        if (directory/filename).exists():
            raise FileExistsError(directory/filename)
    catalog = json.loads((sealed/'catalogue.json').read_bytes())
    rows = [json.loads(line) for line in (sealed/'cases.jsonl').read_bytes().splitlines()]
    guard = {'on':True}
    def deny_opens(event,args):
        if event=='open' and guard['on']:
            raise PermissionError('File access during blinded prediction')
    sys.addaudithook(deny_opens)
    payload = []
    clicks_count = 0
    for row in rows:
        if set(row)!={'id','category','family','turns','menu','fields'}:
            raise ValueError('Invalid blinded request keys')
        roles = catalog[row['family']]
        if row['fields']!={f:axis['reference'] for f,axis in roles.items()}:
            raise ValueError('Family catalogue differs from the declared field definitions')
        turns,menu = row['turns'],row['menu']
        first = si_workflow.respond(turns,menu,roles)
        clicks = [{'option':opt,'result':si_workflow.choose(turns,menu,roles,dict(opt['dimensions']))}
                  for opt in first['field_choices']]
        clicks_count += len(clicks)
        payload.append(json.dumps({'id':row['id'],'first':first,'clicks':clicks},ensure_ascii=False,sort_keys=True)+'\n')
    guard['on'] = False
    output(directory/'predictions.jsonl',''.join(payload).encode())
    receipt = {'rows':len(rows),'buttons':clicks_count,'predictions_sha256':digest(directory/'predictions.jsonl'),
               'freeze_sha256':digest(CODE),'panel_binding_sha256':digest(directory/'bound.json'),
               'labels_read_for_prediction':False}
    output(directory/'receipt.json',encode(receipt))
    return receipt


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['lock-code','bind','predict'])
    parser.add_argument('sealed',type=Path,nargs='?')
    parser.add_argument('directory',type=Path,nargs='?')
    args=parser.parse_args()
    if args.command=='lock-code':
        output(CODE,encode(lock_contents()))
        print(digest(CODE))
    else:
        if args.sealed is None or args.directory is None:
            parser.error('Expected panel and output paths')
        result = bind(args.sealed,args.directory) if args.command=='bind' else predict(args.sealed,args.directory)
        print(json.dumps(result))
