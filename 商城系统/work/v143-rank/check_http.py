"""Use the fitted rank model in the real two-route shadow replay."""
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
    p.add_argument('--base',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--checkpoint',type=Path,default=HERE/'final-fit/full/best.pt')
    p.add_argument('--calibration',type=Path,default=HERE/'calibration-receipt.json')
    args=p.parse_args()
    command=[sys.executable,'-B','-X','utf8',str(HERE/'serve.py'),'--base',str(args.base.resolve()),
             '--checkpoint',str(args.checkpoint.resolve()),'--calibration',str(args.calibration.resolve())]
    with subprocess.Popen(command,stdout=subprocess.PIPE,encoding='utf8') as provider:
        try:
            line=provider.stdout.readline().strip()
            if not line.startswith('Local ranker http://127.0.0.1:'):
                raise RuntimeError('Ranking process did not start')
            cmd=[sys.executable,'-B','-X','utf8',str(WORK/'v141-model-http/replay.py'),'--suite','smoke','--out',
                 str(args.out.resolve()),'--model-mode','shadow','--model-rank-url',line.split()[-1],'--model-timeout','30']
            subprocess.run(cmd,check=True,timeout=220)
        finally:
            provider.terminate()
            provider.wait(timeout=15)
    receipt=json.loads((args.out/'summary.json').read_bytes())
    assert receipt['model_status'].get('ok',0)>0
    assert sum(r['http_200'] for r in receipt['routes'].values())==14
    assert not any(r['wrong_public_citations'] for r in receipt['routes'].values())
    checkpoint_out=torch.load(args.checkpoint,map_location='cpu',weights_only=True)
    receipt.update(checkpoint_sha256=digest(args.checkpoint),checkpoint_step=checkpoint_out['step'],calibration_sha256=digest(args.calibration))
    (args.out/'model-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8')
    print(json.dumps(receipt),flush=True)

if __name__=='__main__':
    main()

