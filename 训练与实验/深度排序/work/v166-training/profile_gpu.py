"""Pick the fastest safe microbatch for the fixed effective batch on the allocated GPU."""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
MICROBATCHES = (8,12,24)
MAX_RESERVED = .88
EFFECTIVE_BATCH = 24


def choose(records):
    safe = [r for r in records if r['status']=='measured' and
            r['peak_reserved']<=MAX_RESERVED*r['memory_bytes'] and
            math.isfinite(r['pairs_per_second']) and r['pairs_per_second']>0]
    if not safe:
        raise RuntimeError('No tested microbatch met the memory and throughput bounds')
    if len({(r['benchmark_pairs'],r['stress_pairs']) for r in safe})!=1:
        raise RuntimeError('Profiles processed inconsistent representative or stress workloads')
    return max(safe,key=lambda r:(r['pairs_per_second'],-r['peak_reserved']))['microbatch']


def run(args):
    records = []
    deadline = time.monotonic()+args.budget
    for batch in MICROBATCHES:
        remaining = int(deadline-time.monotonic())
        if remaining<60:
            raise RuntimeError('Insufficient approved time to finish the GPU profile')
        cmd = [sys.executable,'-B','-u',str(HERE/'train_entry.py'),'probe','--base',str(args.base),
               '--data',str(args.data),'--out',str(args.out.parent),'--rank','32','--length','256',
               '--init',str(args.init),'--negatives','8','--lr','2e-5','--seed','160',
               '--batch',str(EFFECTIVE_BATCH),'--microbatch',str(batch)]
        result = subprocess.run(cmd,text=True,capture_output=True,timeout=min(240,remaining))
        if result.returncode:
            if 'out of memory' in result.stderr.casefold():
                records.append({'microbatch':batch,'status':'oom'})
                continue
            raise RuntimeError(result.stderr or result.stdout)
        measured = json.loads(result.stdout.splitlines()[-1])
        if (measured['effective_batch']!=EFFECTIVE_BATCH or measured['microbatch']!=batch or
                not measured['memory_bytes']):
            raise RuntimeError('Unexpected profile report')
        records.append({'status':'measured',**measured})
    micro = choose(records)
    partial = args.out.with_suffix('.pending')
    with partial.open('w',encoding='utf-8') as f:
        json.dump({'config_sha256':args.pin,'max_reserved_ratio':MAX_RESERVED,
                   'selected_microbatch':micro,'attempts':records},f,indent=2)
        f.flush()
        os.fsync(f.fileno())
    partial.replace(args.out)
    print(micro)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('base','data','out','init'):
        parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--pin',required=True)
    parser.add_argument('--budget',type=int,required=True)
    run(parser.parse_args())
