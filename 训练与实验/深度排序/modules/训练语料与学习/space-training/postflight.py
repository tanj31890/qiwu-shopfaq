"""Verify the terminal v168 run and score sealed panels under the new policy."""

import argparse
import importlib.util
import os
from pathlib import Path
import sys
from types import SimpleNamespace

from plan import core, DATA, plan, WORK


GUARD=WORK/'v167-trainfix/completion.py'


def load(name, path):
    before=sys.path[:]
    try:
        sys.path.insert(0,str(path.parent))
        spec=importlib.util.spec_from_file_location(name,path)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:]=before


def evaluator():
    runner=load('v166_blind_scoring',WORK/'v166-training/postflight.py')
    runner.sealed_fit=lambda:core.read(DATA/'receipt.json')
    underlying=runner.receipt

    def receipt(*args):
        return dict(underlying(*args),release_runner_sha256=core.hash_file(Path(__file__)),
                    completion_guard_sha256=core.hash_file(GUARD), fit_receipt_sha256=core.hash_file(DATA/'receipt.json'))

    runner.receipt=receipt
    return load('v168_panel_quality',WORK/'v168-model/quality_gate.py').attach(runner)


def predict(args, runner):
    directory=args.candidate.resolve().parent
    if args.candidate.resolve()!=directory/'selected.pt':
        raise ValueError('Expected selected.pt from a verified v168 training run')
    config=plan(SimpleNamespace(base=args.base,adapter=args.incumbent,data=DATA))
    guard=load('v167_completion',GUARD)
    completed=guard.verify_run(directory,config,DATA)
    if core.read(directory/'completion.json')!=completed:
        raise ValueError('Terminal training receipt has changed')
    args.data=DATA
    runner.predict(args)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    perf,score=sub.add_parser('predict'),sub.add_parser('grade')
    for command,fields in ((perf,'base incumbent candidate out receipt'),(score,'predictions receipt out')):
        for name in fields.split():
            command.add_argument('--'+name,type=Path,required=True)
    perf.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    args=parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    runner=evaluator()
    if args.action=='predict':
        predict(args,runner)
    else:
        runner.grade(args)


if __name__=='__main__':
    main()
