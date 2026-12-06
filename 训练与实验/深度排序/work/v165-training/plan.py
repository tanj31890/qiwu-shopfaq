"""Bind approval to the full fit data, both model panels and the checkpoint journal."""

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
OLD = WORK/'v164-training'
_path = sys.path[:]
try:
    sys.path.insert(0,str(OLD))
    spec = importlib.util.spec_from_file_location('v164_final_plan',OLD/'plan.py')
    previous = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
finally:
    sys.path[:] = _path
core = previous.core


def plan(args):
    base = previous.plan(SimpleNamespace(base=args.base,data=OLD/'dataset',adapter=args.adapter))
    fit = core.read(args.data/'receipt.json')
    train,dev = (fit['rows'][s] for s in ('train','dev'))
    if (fit['inherited_v164']!=base['data'] or set(fit['files'])!=set(base['data']) or fit['companion_rows_in_fitting'] or
            train['from_v164']!=53040 or dev['from_v164']!=870 or
            any(r['added']!=sum(r['tasks'].values()) or r['total']!=r['from_v164']+r['added'] for r in (train,dev))):
        raise ValueError('The requested fit publication differs from v165')
    core.verify(args.data,fit['files'])
    audit = core.read(HERE/'audit.json')
    seals = {'primary':core.hash_file(WORK/'v163-data/seal.json'),
             'companion':core.hash_file(HERE/'companion/seal.json')}
    if (not audit['disjoint'] or audit['labels_read'] or audit['data_receipt_sha256']!=core.hash_file(args.data/'receipt.json') or
            seals!={key:p['seal_sha256'] for key,p in audit['panels'].items()} or
            fit['companion_seal_sha256']!=seals['companion']):
        raise ValueError('Fit and model-panel audit differs from its sealed inputs')
    updates = (train['total']+23)//24
    recipe = list(base['recipe'])
    recipe[recipe.index('--eval-every')+1] = str(updates)
    names = ('plan.py','run107.sh','profile_gpu.py','checkpoint_integrity.py','train_entry.py','panels.py','postflight.py','audit.py','assemble.py')
    pinned = dict(recipe=recipe,update_budget=updates*2,base=base['base'],weights_sha256=base['weights_sha256'],
                  data=fit['files'],audit_sha256=core.hash_file(HERE/'audit.json'),panel_seals=seals,
                  inherited_plan_sha256=base['config_sha256'],
                  files={name:core.hash_file(HERE/name) for name in names})
    return {**pinned,'config_sha256':sha256(json.dumps(pinned,sort_keys=True).encode()).hexdigest()}


def authorize(record,pin,lease,now):
    if record.get('scope')!='shopfaq-v165-final-training':
        raise ValueError('Expected approval scoped to v165')
    return previous.authorize(dict(record,scope='shopfaq-v164-final-training'),pin,lease,now)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('base','data','adapter'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--approval',type=Path)
    p.add_argument('--lease-end',type=int)
    args = p.parse_args()
    result = plan(args)
    if args.approval:
        result['authorized_seconds'] = authorize(core.read(args.approval),result['config_sha256'],args.lease_end,int(time.time()))
    print(json.dumps(result,sort_keys=True))
