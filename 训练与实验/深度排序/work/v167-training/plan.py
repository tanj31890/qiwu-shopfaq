"""Bind the expanded fit data, model controls and final-run verifier to approval."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import time
from types import SimpleNamespace


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
OLD = WORK/'v166-training'
DATA = WORK/'v167-data/dataset'
spec = importlib.util.spec_from_file_location('v166_final_plan', OLD/'plan.py')
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
core = previous.core


def describe(prior, data):
    receipt = core.read(data/'receipt.json')
    train, dev = (receipt['rows'][name] for name in ('train', 'dev'))
    if (receipt['inherited_v166'] != prior['data'] or receipt['model_holdout_rows_in_fitting'] or
            set(receipt['files']) != set(prior['data']) or
            receipt['calibration_seal_sha256'] != prior['calibration_seal_sha256'] or
            train != {'total': 53460, 'from_v166': 53340, 'added': 120, 'families': 20} or
            dev != {'total': 924, 'from_v166': 924, 'added': 0}):
        raise ValueError('v167 no longer matches the verified training-data expansion')
    core.verify(data, receipt['files'])
    fit_pin = core.hash_file(data/'receipt.json')
    audit_path = WORK/'v167-data/disjointness.json'
    audit = core.read(audit_path)
    if (not audit['disjoint'] or audit['labels_read'] or audit['data_receipt_sha256'] != fit_pin or
            audit['fit']['train'] != train['total'] or audit['fit']['dev'] != dev['total'] or
            prior['model_panel_seals'] != {name: panel['seal_sha256'] for name, panel in audit['panels'].items()}):
        raise ValueError('v167 fit and model-test audit is stale')
    recipe = list(prior['recipe'])
    effective = int(recipe[recipe.index('--batch') + 1])
    epochs = int(recipe[recipe.index('--epochs') + 1])
    steps = (train['total'] + effective - 1) // effective
    recipe[recipe.index('--eval-every') + 1] = str(steps)
    sources = ('v167-training/plan.py', 'v167-training/run107.sh', 'v167-training/postflight.py',
               'v167-trainfix/completion.py', 'v167-data/build.py', 'v167-data/catalogue.txt')
    pins = {name: core.hash_file(WORK/name) for name in sources}
    if pins['v167-data/catalogue.txt'] != receipt['catalogue_sha256']:
        raise ValueError('The source catalogue changed after fit construction')
    config = dict(recipe=recipe, update_budget=steps*epochs, base=prior['base'],
                  weights_sha256=prior['weights_sha256'], data=receipt['files'],
                  fit_receipt_sha256=fit_pin, audit_sha256=core.hash_file(audit_path),
                  calibration_seal_sha256=prior['calibration_seal_sha256'], model_panel_seals=prior['model_panel_seals'],
                  prior_plan_sha256=prior['config_sha256'], files=pins)
    return dict(config, config_sha256=sha256(json.dumps(config, sort_keys=True).encode()).hexdigest())


def plan(args):
    prior = previous.plan(SimpleNamespace(base=args.base, data=OLD/'dataset', adapter=args.adapter))
    return describe(prior, args.data)


def authorize(record, pin, lease, now):
    if record.get('scope') != 'shopfaq-v167-final-training':
        raise ValueError('Expected v167 approval')
    return previous.authorize(dict(record, scope='shopfaq-v166-final-training'), pin, lease, now)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'adapter'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--data', type=Path, default=DATA)
    parser.add_argument('--approval', type=Path)
    parser.add_argument('--lease-end', type=int)
    args = parser.parse_args()
    result = plan(args)
    if args.approval:
        result['authorized_seconds'] = authorize(core.read(args.approval), result['config_sha256'], args.lease_end, int(time.time()))
    print(json.dumps(result, sort_keys=True))
