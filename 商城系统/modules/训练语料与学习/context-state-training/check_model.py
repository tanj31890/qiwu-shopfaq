"""Test the fitted checkpoint through the real product API with frozen thresholds."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from fit import hash_file

HERE=Path(__file__).resolve().parent
WORK=HERE.parent


def best_dev(run):
    rows=[json.loads(line) for line in (run/'metrics.jsonl').read_bytes().splitlines()]
    return max(r['macro_f1'] for r in rows if r['split']=='dev')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--base',type=Path,default=HERE/'rbt3')
    p.add_argument('--paired',action='store_true')
    args=p.parse_args()
    choices=[HERE/'product-base',HERE/'product-transfer']
    selected=max(choices,key=best_dev)
    checkpoint=selected/'best.pt'
    if args.paired:
        selected=HERE/'product-paired'
        checkpoint=selected/'portable.pt'
    command=[sys.executable,'-B','-X','utf8',str(HERE/'serve.py'),'--base',str(args.base),'--checkpoint',str(checkpoint)]
    destination=args.out.resolve()
    with subprocess.Popen(command, stdout=subprocess.PIPE,encoding='utf8', env=dict(os.environ,OMP_NUM_THREADS='2')) as server:
        try:
            line=server.stdout.readline().strip()
            if not line.startswith('Local state http://127.0.0.1:'):
                raise RuntimeError('The fitted state service did not start')
            verify=WORK/'v142-state-http/verify.py'
            subprocess.run([sys.executable,'-B','-X','utf8',str(verify),'--suite','independent','--mode','verified',
                            '--url',line.split()[-1],'--timeout','30','--out',str(destination)],check=True,timeout=250)
        finally:
            server.terminate()
            server.wait(timeout=15)
    result=json.loads((destination/'summary.json').read_bytes())
    result.update(selection=('paired run: top development macro F1, tied checkpoint with most exact visible owner positions' if args.paired else 'best development macro F1; ties prefer unadapted base'),checkpoint=selected.name,
                  checkpoint_sha256=hash_file(checkpoint),decision_minimum=.75,decision_margin=.10)
    (destination/'model-receipt.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    assert sum(x['http_200'] for x in result['routes'].values())==48
    assert not any(x['wrong_public_citations'] for x in result['routes'].values())
    assert result['state_calls']>0
    print(json.dumps(result),flush=True)

if __name__=='__main__':
    main()

