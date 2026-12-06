"""Start or resume the dependency-locked v143 rank-head fit with its sealed BGE cache."""
import argparse
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--resume',action='store_true')
    p.add_argument('--stop-after',type=int,default=0)
    p.add_argument('--cache',type=Path,default=HERE/'features.pt')
    args=p.parse_args()
    data=WORK/'v143-train-data'
    command=[sys.executable,'-B','-X','utf8',str(HERE/'fit.py'),'--cache',str(args.cache.resolve()),
             '--train',str(data/'train.jsonl'),'--dev',str(data/'dev.jsonl'),'--test',str(data/'test.jsonl'),
             '--out',str(args.out.resolve()),'--stop-after',str(args.stop_after)]
    if args.resume:
        command.append('--resume')
    return subprocess.call(command)

if __name__=='__main__':
    raise SystemExit(main())
