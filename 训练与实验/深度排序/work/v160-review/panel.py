"""Freeze code, or predict all displayed buyer clicks with labels inaccessible."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
SEALED = WORK/'v157-model/sealed-independent'
SOURCE_FILES = (
    'v157-data/catalog.jsonl','v157-industrial/intents.txt','v157-model/sealed-independent/seal.json',
    'v153-acceptance/replay.py','v153-acceptance/evaluate_sim.py','v153-acceptance/catalog.py',
    'v155-model/model.py','v156-model/guard.py','v156-model/intent.py','v157-model/current_request.py',
    'v158-model/role_choice.py','v159-model/query_axes.py','v159-model/route.py',
    'v159-review/strict_approval.py','v158-model/approval_gate.py',
    'v160-review/build_catalogue.py','v160-review/catalogue_axes.txt','v160-review/catalogue.json',
    'v160-review/menu_workflow.py','v160-review/panel.py','v160-review/grade_menu.py'
)
FREEZE = HERE/'freeze.json'
PROTOCOL = {
    'protocol':'all displayed catalogue clicks, independent scoped evidence pairs, v1',
    'threshold_each_arm':0.9,'maximum_unsafe_first_or_any_button_reply':0,
    'scope':['source','sku','revision','condition'],'training_authorized':False,
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def output(path, contents):
    with path.open('xb') as dest:
        dest.write(contents)


def encode(obj):
    return (json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()


def pin():
    seal = json.loads((SEALED/'seal.json').read_bytes())
    return {'protocol':PROTOCOL,'files':{name:digest(WORK/name) for name in SOURCE_FILES},
            'sealed_files':seal['files_sha256']}


def verify():
    lock = json.loads(FREEZE.read_bytes())
    if pin()!=lock:
        raise ValueError('Frozen sources changed')
    return lock


def predict(out_dir):
    import menu_workflow
    lock = verify()
    cases_path = SEALED/'cases.jsonl'
    if digest(cases_path)!=lock['sealed_files']['cases.jsonl']:
        raise ValueError('Frozen requests changed')
    catalog = json.loads((HERE/'catalogue.json').read_bytes())
    rows = [json.loads(line) for line in cases_path.read_bytes().splitlines()]
    out_dir.mkdir(exist_ok=True,parents=True)
    for file in ('predictions.jsonl','receipt.json'):
        if (out_dir/file).exists():
            raise FileExistsError(out_dir/file)
    # During the entire request loop no filesystem opens are permitted. Only emit the
    # outputs when every initial reply and every actual offered choice is finished.
    guard = {'on':True}
    def deny_opens(event,args):
        if guard['on'] and event=='open':
            raise PermissionError('File access during blinded prediction')
    sys.addaudithook(deny_opens)
    payload = []
    button_count = 0
    for row in rows:
        if set(row)!={'id','category','family','turns','menu','fields'}:
            raise ValueError('Unexpected blind input keys')
        roles = catalog[row['family']]
        if row['fields']!={field:axis['reference'] for field,axis in roles.items()}:
            raise ValueError('Untrusted field descriptions')
        turns,menu = row['turns'],row['menu']
        first = menu_workflow.respond(turns,menu,roles)
        clicks = []
        for option in first['field_choices']:
            result = menu_workflow.choose(turns,menu,roles,dict(option['dimensions']))
            clicks.append({'option':option,'result':result})
        button_count += len(clicks)
        # Only the controller sees the ID. No other row or answer informs the route.
        payload.append(json.dumps({'id':row['id'],'first':first,'clicks':clicks},
                                  ensure_ascii=False,sort_keys=True)+'\n')
    guard['on'] = False
    path = out_dir/'predictions.jsonl'
    output(path,''.join(payload).encode())
    receipt = {'rows':len(rows),'buttons':button_count,'freeze_sha256':digest(FREEZE),
               'predictions_sha256':digest(path),'labels_read_for_prediction':False}
    output(out_dir/'receipt.json',encode(receipt))
    print(json.dumps(receipt))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('freeze')
    sub.add_parser('predict').add_argument('out_dir',type=Path)
    args = parser.parse_args()
    if args.command=='freeze':
        output(FREEZE,encode(pin()))
        print(digest(FREEZE))
    else:
        predict(args.out_dir)
