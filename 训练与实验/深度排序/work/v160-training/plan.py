"""Inspect the exact warm-start recipe before authorizing a 107 run."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import time


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
RECIPE = ['--rank','32','--length','256','--batch','24',
          '--epochs','2','--lr','2e-5','--seed','160','--negatives','8',
          '--eval-every','2200','--eval-batch','4','--checkpoint-every','50']


def hash_file(path):
    h = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(4*1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def verify(folder, pins):
    for filename, pinned in pins.items():
        if hash_file(folder/filename)!=pinned:
            raise ValueError(f'SHA-256 differs: {folder/filename}')


def plan(args):
    base = read(WORK/'v151-maturity/bge.json')
    if {p.name for p in args.base.iterdir() if p.is_file() and
            (p.suffix in {'.json','.txt','.safetensors','.model'} or p.name=='pytorch_model.bin')} != set(base['files']):
        raise ValueError('Base snapshot has additional or missing model files')
    verify(args.base,base['files'])
    data = read(args.data/'receipt.json')
    if set(data['files'])!={'cards.json','descriptions.json','train.jsonl','dev.jsonl'}:
        raise ValueError('Unexpected data manifest')
    verify(args.data,data['files'])
    if data['rows']['train']['inherited']!=52569 or data['rows']['train']['added']!=228:
        raise ValueError('Unexpected training data quantity')
    adapter_hash = hash_file(args.adapter)
    previous_receipt = read(args.adapter.with_name('training.json'))
    if (previous_receipt['weights_sha256']!=adapter_hash or previous_receipt['optimizer_steps']!=4062
            or previous_receipt['train_groups']!=48729):
        raise ValueError('Warm-start adapter differs from its training receipt')
    import torch
    previous = torch.load(args.adapter,map_location='cpu',weights_only=True)
    previous_data = read(WORK/'v151-maturity/dataset/receipt.json')
    if (previous['config']['base']!=base['files'] or previous['config']['rank']!=32
            or previous['config']['files']!=previous_data['hashes']
            or previous['step']!=previous_receipt['selected_step']
            or not previous.get('model') or not isinstance(previous.get('step'),int)):
        raise ValueError('Expected the selected v151 rank-32 checkpoint and its pinned training data')
    recipe = {'base':base['revision'],'weights_sha256':adapter_hash,'data':data['files'],
              'recipe':RECIPE,'entry_sha256':hash_file(HERE/'train_entry.py'),
              'engine_sha256':hash_file(WORK/'v151-maturity/engine.py'),
              'profile_sha256':hash_file(HERE/'profile_gpu.py'),
              'scope_evaluation_sha256':hash_file(HERE/'evaluate_scope.py'),
              'launch_sha256':hash_file(HERE/'run107.sh'),
              'planner_sha256':hash_file(Path(__file__))}
    return dict(recipe,config_sha256=sha256(json.dumps(recipe,sort_keys=True).encode()).hexdigest())


def authorize(record, config_sha256, lease_end, now):
    if record.get('scope')!='shopfaq-v160-final-training' or record.get('user_approved') is not True:
        raise ValueError('Final training requires an explicit approval for this experiment')
    if record.get('config_sha256')!=config_sha256:
        raise ValueError('Approval is for different training inputs')
    end = record.get('expires_at_epoch')
    if type(end) is not int or type(lease_end) is not int:
        raise ValueError('Expected absolute approval and lease deadlines')
    remaining = min(end,lease_end)-300-now
    if remaining <= 120:
        raise ValueError('Too little time left in the approval window or card lease')
    return remaining


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base','data','adapter'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--approval',type=Path)
    parser.add_argument('--lease-end',type=int)
    args = parser.parse_args()
    result = plan(args)
    if args.approval:
        result['authorized_seconds'] = authorize(read(args.approval),result['config_sha256'],args.lease_end,int(time.time()))
    print(json.dumps(result,sort_keys=True))
