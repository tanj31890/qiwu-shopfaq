"""Bind the v163 final training authorization to its immutable data and new panel."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import time
from types import SimpleNamespace

from adapter_validation import validate_files


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
OLD = WORK/'v161-training'
spec = importlib.util.spec_from_file_location('v161_final_plan',OLD/'plan.py')
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)
core = previous.base_plan


def final_plan(args):
    old = previous.final_plan(SimpleNamespace(base=args.base,data=OLD/'dataset',adapter=args.adapter))
    validate_files(args.base,[args.adapter])
    source = core.read(args.data/'receipt.json')
    tally = source['rows']['train']
    if (source['inherited_v161']!=old['data'] or set(source['files'])!=set(old['data']) or
            source['heldout_rows_in_training'] or tally['from_v161']!=52845 or
            tally['added']!=sum(tally['by_contrast'].values()) or tally['added']<=0):
        raise ValueError('Invalid v163 data lineage')
    core.verify(args.data,source['files'])
    audit = core.read(HERE/'separation.json')
    panel = core.hash_file(WORK/'v163-data/seal.json')
    if (audit['panel_seal_sha256']!=panel or audit['data_receipt_sha256']!=core.hash_file(args.data/'receipt.json') or
            not audit['fit_and_model_panel_disjoint']):
        raise ValueError('Data split audit does not match these training and panel receipts')
    per_epoch = (tally['from_v161']+tally['added']+23)//24
    recipe = list(old['recipe'])
    recipe[recipe.index('--eval-every')+1] = str(per_epoch)
    names = ('plan.py','run107.sh','postflight.py','build_temporal.py','audit_separation.py',
             'separation.json','train_entry.py','profile_gpu.py','adapter_validation.py')
    final = {'base':old['base'],'weights_sha256':old['weights_sha256'],'data':source['files'],
             'data_receipt_sha256':audit['data_receipt_sha256'],'postflight_seal_sha256':panel,
             'inherited_plan_sha256':old['config_sha256'],'recipe':recipe,'update_budget':2*per_epoch,
             'files':{name:core.hash_file(HERE/name) for name in names}}
    return dict(final,config_sha256=sha256(json.dumps(final,sort_keys=True).encode()).hexdigest())


def authorize(record, pin, lease, now):
    if record.get('scope')!='shopfaq-v163-final-training':
        raise ValueError('Expected explicit approval scoped to v163')
    return previous.authorize(dict(record,scope='shopfaq-v161-final-training'),pin,lease,now)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('base','data','adapter'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--approval',type=Path)
    p.add_argument('--lease-end',type=int)
    args = p.parse_args()
    result = final_plan(args)
    if args.approval:
        result['authorized_seconds'] = authorize(core.read(args.approval),result['config_sha256'],args.lease_end,int(time.time()))
    print(json.dumps(result,sort_keys=True))
