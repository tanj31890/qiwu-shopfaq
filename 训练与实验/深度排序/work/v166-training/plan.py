"""Bind v166 approval to the ranking data and all-field calibration."""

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
OLD = WORK/'v165-training'
_path = sys.path[:]
try:
    sys.path.insert(0,str(OLD))
    spec = importlib.util.spec_from_file_location('v165_final_plan',OLD/'plan.py')
    previous = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
finally:
    sys.path[:] = _path
core = previous.core


def plan(args):
    prior = previous.plan(SimpleNamespace(base=args.base,data=OLD/'dataset',adapter=args.adapter))
    fit = core.read(args.data/'receipt.json')
    train,dev = (fit['rows'][name] for name in ('train','dev'))
    if (fit['inherited_v165']!=prior['data'] or set(fit['files'])!=set(prior['data']) or fit['model_holdout_rows_in_fitting'] or
            train['from_v165']!=53166 or dev['from_v165']!=924 or not train['added'] or
            any(row['total']!=row['from_v165']+row['added'] for row in (train,dev))):
        raise ValueError('v166 fit lineage does not match the verified publication')
    core.verify(args.data,fit['files'])
    cal = HERE/'calibration'
    seal = core.hash_file(cal/'seal.json')
    if seal!=fit['calibration_seal_sha256']:
        raise ValueError('The declared calibration panel changed')
    core.verify(cal,core.read(cal/'seal.json')['files_sha256'])
    digest = core.hash_file(args.data/'receipt.json')
    audit = core.read(HERE/'audit.json')
    if (not audit['disjoint'] or audit['labels_read'] or audit['data_receipt_sha256']!=digest or
            prior['panel_seals']!={name:p['seal_sha256'] for name,p in audit['panels'].items()}):
        raise ValueError('The fit and model-test separation audit is stale')
    epoch = (train['total']+23)//24
    recipe = list(prior['recipe'])
    recipe[recipe.index('--eval-every')+1] = str(epoch)
    names = ('assemble_intents.py','calibrate.py','authority_metrics.py','postflight.py','plan.py','run107.sh','profile_gpu.py',
             'checkpoint_integrity.py','train_entry.py')
    config = dict(recipe=recipe,update_budget=2*epoch,base=prior['base'],weights_sha256=prior['weights_sha256'],
                  data=fit['files'],fit_receipt_sha256=digest,calibration_seal_sha256=seal,
                  audit_sha256=core.hash_file(HERE/'audit.json'),model_panel_seals=prior['panel_seals'],
                  prior_plan_sha256=prior['config_sha256'],files={name:core.hash_file(HERE/name) for name in names})
    return dict(config,config_sha256=sha256(json.dumps(config,sort_keys=True).encode()).hexdigest())


def authorize(record,pin,lease,now):
    if record.get('scope')!='shopfaq-v166-final-training':
        raise ValueError('Expected approval for v166 final training')
    return previous.authorize(dict(record,scope='shopfaq-v165-final-training'),pin,lease,now)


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
