"""Bind the final approved v161 run to its data, trainer and independent panel."""

import argparse
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
import time
from types import SimpleNamespace


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
OLD = WORK/'v160-training'
spec = importlib.util.spec_from_file_location('v160_training_plan',OLD/'plan.py')
base_plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base_plan)


def final_plan(args):
    original = base_plan.plan(SimpleNamespace(base=args.base,data=OLD/'dataset',adapter=args.adapter))
    payload = base_plan.read(args.data/'receipt.json')
    if payload['inherited_v160']!=original['data'] or set(payload['files'])!=set(original['data']):
        raise ValueError('Unexpected v161 dataset ancestry')
    base_plan.verify(args.data,payload['files'])
    train = payload['rows']['train']
    if (train['from_v160']!=52797 or train['added']<=0 or train['added']!=sum(train['tasks'].values())
            or payload['heldout_scope_rows_in_training']!=0):
        raise ValueError('Invalid final data receipt')
    recipe = list(original['recipe'])
    groups = train['from_v160']+train['added']
    recipe[recipe.index('--eval-every')+1] = str(math.ceil(groups/24))
    frozen_panel = WORK/'v160-independent/seal.json'
    final = {'base':original['base'],'weights_sha256':original['weights_sha256'],'data':payload['files'],
             'data_receipt_sha256':base_plan.hash_file(args.data/'receipt.json'),
             'source_sha256':payload['source_sha256'],'original_plan_sha256':original['config_sha256'],
             'postflight_test_sha256':base_plan.hash_file(frozen_panel),
             'recipe':recipe,'update_budget':2*math.ceil(groups/24),
             'files':{name:base_plan.hash_file(HERE/name) for name in
                      ('plan.py','run107.sh','postflight.py','build_extension.py','train_entry.py','profile_gpu.py')}}
    return dict(final,config_sha256=sha256(json.dumps(final,sort_keys=True).encode()).hexdigest())


def authorize(record, config_sha256, lease_end, now):
    if record.get('scope')!='shopfaq-v161-final-training':
        raise ValueError('Expected explicit approval for the v161 experiment')
    return base_plan.authorize(dict(record,scope='shopfaq-v160-final-training'),config_sha256,lease_end,now)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('base','data','adapter'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--approval',type=Path)
    p.add_argument('--lease-end',type=int)
    args = p.parse_args()
    result = final_plan(args)
    if args.approval:
        result['authorized_seconds'] = authorize(base_plan.read(args.approval),result['config_sha256'],args.lease_end,int(time.time()))
    print(json.dumps(result,sort_keys=True))
