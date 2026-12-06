"""Commit approval to the v164 workload, data and model-only test."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
OLD = WORK/'v163-training'
_path = sys.path[:]
try:
    sys.path.insert(0,str(OLD))
    spec = importlib.util.spec_from_file_location('v163_final_plan',OLD/'plan.py')
    inherited = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inherited)
finally:
    sys.path[:] = _path
core = inherited.core


def plan(args):
    prior = inherited.final_plan(SimpleNamespace(base=args.base,data=OLD/'dataset',adapter=args.adapter))
    info = core.read(args.data/'receipt.json')
    train = info['rows']['train']
    dev = info['rows']['dev']
    if (info['inherited_v163']!=prior['data'] or set(info['files'])!=set(prior['data']) or
            info['reserve_rows_in_training'] or train['from_v163']!=52905 or dev['from_v163']!=816 or
            any(r['added']!=sum(r['tasks'].values()) or r['total']!=r['from_v163']+r['added'] for r in (train,dev))):
        raise ValueError('Invalid v164 fit data lineage')
    core.verify(args.data,info['files'])
    audit = core.read(HERE/'separation.json')
    seal = core.hash_file(WORK/'v163-data/seal.json')
    if (not audit['fit_and_model_panel_disjoint'] or audit['model_panel_labels_read'] or
            audit['panel_seal_sha256']!=seal or audit['data_receipt_sha256']!=core.hash_file(args.data/'receipt.json')):
        raise ValueError('Cross-split audit is stale or the test isolation failed')
    epoch = (train['total']+23)//24
    recipe = list(prior['recipe'])
    recipe[recipe.index('--eval-every')+1] = str(epoch)
    names = ('plan.py','run107.sh','postflight.py','authority_metrics.py','assemble_data.py','separation.json',
             'train_entry.py','profile_gpu.py','probe_workload.py')
    config = {'recipe':recipe,'update_budget':epoch*2,'inherited_plan_sha256':prior['config_sha256'],
              'base':prior['base'],'weights_sha256':prior['weights_sha256'],'data':info['files'],
              'data_receipt_sha256':audit['data_receipt_sha256'],'postflight_seal_sha256':seal,
              'files':{name:core.hash_file(HERE/name) for name in names}}
    return {**config,'config_sha256':sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()}


def authorize(record,pin,lease,now):
    if record.get('scope')!='shopfaq-v164-final-training':
        raise ValueError('Expected approval for v164 final training')
    return inherited.authorize(dict(record,scope='shopfaq-v163-final-training'),pin,lease,now)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('base','data','adapter'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--approval',type=Path)
    p.add_argument('--lease-end',type=int)
    a = p.parse_args()
    result = plan(a)
    if a.approval:
        result['authorized_seconds'] = authorize(core.read(a.approval),result['config_sha256'],a.lease_end,int(time.time()))
    print(json.dumps(result,sort_keys=True))
