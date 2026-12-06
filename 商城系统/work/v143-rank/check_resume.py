"""Fit a full reference and a stopped/resumed run and verify tensor equality."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import torch

from features import digest

HERE=Path(__file__).resolve().parent
WORK=HERE.parent


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cache',type=Path,default=HERE/'features.pt')
    p.add_argument('--data',type=Path,default=WORK/'v143-train-data')
    args=p.parse_args()
    root=args.out.resolve()
    root.mkdir(parents=True,exist_ok=False)
    data=args.data.resolve()
    command=[sys.executable,'-B','-X','utf8',str(HERE/'fit.py'),'--cache',str(args.cache.resolve()),
             '--train',str(data/'train.jsonl'),'--dev',str(data/'dev.jsonl'),'--test',str(data/'test.jsonl')]
    uninterrupted=root/'full'
    resumed=root/'resumed'
    for directory,extra,log in ((uninterrupted,[],'full.log'),(resumed,['--stop-after','7'],'pause.log'),
                                (resumed,['--resume'],'resume.log')):
        with (root/log).open('w',encoding='utf-8') as stream:
            subprocess.run([*command,'--out',str(directory),*extra],stdout=stream,stderr=subprocess.STDOUT,check=True,timeout=100)
    load=lambda path:torch.load(path/'latest.pt',weights_only=True,map_location='cpu')
    whole,resume=map(load,(uninterrupted,resumed))
    assert whole['config']==resume['config'] and whole['step']==resume['step']==40
    assert all(torch.equal(whole['head'][k],resume['head'][k]) for k in whole['head'])
    assert whole['optimizer']['param_groups']==resume['optimizer']['param_groups']
    for key, state in whole['optimizer']['state'].items():
        for name,value in state.items():
            assert torch.equal(value,resume['optimizer']['state'][key][name])
    assert (uninterrupted/'result.json').read_bytes()==(resumed/'result.json').read_bytes()
    result=dict(cpu_resume_equal=True,paused_step=7,final_step=40,
                fitted=digest(uninterrupted/'best.pt'),report=json.loads((uninterrupted/'result.json').read_bytes()))
    (root/'receipt.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result),flush=True)

if __name__=='__main__':
    main()
