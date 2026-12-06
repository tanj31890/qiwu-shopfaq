"""Pin correction-turn fitting and the per-panel model acceptance policy."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import time
from types import SimpleNamespace


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
DATA = WORK/'v169-fit/dataset'
OLDER_DATA = WORK/'v168-fit/dataset'
spec = importlib.util.spec_from_file_location('v168_final_plan', WORK/'v168-training/plan.py')
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
core = previous.core


def describe(prior, data):
    fit = core.read(data/'receipt.json')
    expected = {'train':dict(from_v168=53700, added=240, total=53940),
                'dev':dict(from_v168=924, added=0, total=924)}
    if (fit['inherited_v168'] != prior['data'] or set(fit['files']) != set(prior['data']) or
            fit['rows'] != expected or fit['model_holdout_rows_in_fitting'] or
            fit['calibration_seal_sha256'] != prior['calibration_seal_sha256'] or
            any(fit['files'][name] != prior['data'][name] for name in prior['data'] if name != 'train.jsonl')):
        raise ValueError('Unexpected correction fit lineage')
    core.verify(data,fit['files'])
    audit_path = WORK/'v169-fit/audit.json'
    audit = core.read(audit_path)
    pin = core.hash_file(data/'receipt.json')
    if (not audit['disjoint'] or audit['labels_read'] or audit['data_receipt_sha256'] != pin or
            audit['fit']['train'] != expected['train']['total'] or audit['fit']['dev'] != expected['dev']['total'] or
            prior['model_panel_seals'] != {name:panel['seal_sha256'] for name,panel in audit['panels'].items()}):
        raise ValueError('The blind separation audit is stale')
    recipe = list(prior['recipe'])
    batch = int(recipe[recipe.index('--batch')+1])
    epochs = int(recipe[recipe.index('--epochs')+1])
    steps = (expected['train']['total']+batch-1)//batch
    recipe[recipe.index('--eval-every')+1] = str(steps)
    names = ('v169-training/plan.py','v169-training/run107.sh','v169-training/postflight.py','v169-fit/build.py',
             'v168-model/quality_gate.py','v169-training/history.py','v169-training/train_entry.py',
             'v169-training/profile_gpu.py','v169-training/completion.py')
    config = dict(recipe=recipe, update_budget=steps*epochs, base=prior['base'], weights_sha256=prior['weights_sha256'],
                  data=fit['files'], fit_receipt_sha256=pin, calibration_seal_sha256=prior['calibration_seal_sha256'],
                  model_panel_seals=prior['model_panel_seals'], prior_plan_sha256=prior['config_sha256'],
                  audit_sha256=core.hash_file(audit_path), files={name:core.hash_file(WORK/name) for name in names})
    return dict(config, config_sha256=sha256(json.dumps(config,sort_keys=True).encode()).hexdigest())


def plan(args):
    prior = previous.plan(SimpleNamespace(base=args.base,data=OLDER_DATA,adapter=args.adapter))
    return describe(prior,args.data)


def authorize(entry, pin, lease, now):
    if entry.get('scope') != 'shopfaq-v169-final-training':
        raise ValueError('Expected explicit v169 approval')
    return previous.authorize(dict(entry,scope='shopfaq-v168-final-training'),pin,lease,now)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('base','adapter'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--data',type=Path,default=DATA)
    p.add_argument('--approval',type=Path)
    p.add_argument('--lease-end',type=int)
    a=p.parse_args()
    result=plan(a)
    if a.approval:
        result['authorized_seconds']=authorize(core.read(a.approval),result['config_sha256'],a.lease_end,int(time.time()))
    print(json.dumps(result,sort_keys=True))
