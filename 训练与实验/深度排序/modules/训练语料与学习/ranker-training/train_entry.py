"""Run both profiling and training under the revised history renderer."""

from functools import partial
from pathlib import Path
import runpy
import sys

from history import render


WORK=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(WORK/'v166-training'))
from checkpoint_integrity import persist,restore
sys.path.insert(0,str(WORK/'v164-training'))
from probe_workload import run

entry=runpy.run_path(str(WORK/'v160-training/train_entry.py'))
engine=entry['engine']


def stack(rows,cards,tokenizer,args,rng=None):
    return entry['stack'](rows,cards,tokenizer,args,rng)


if __name__=='__main__':
    for name in ('calibrate','use_null','weight'):
        setattr(engine,name,entry[name])
    engine.stack=stack
    engine.render=render
    engine.probe=lambda args:run(engine,args)
    engine.persist=partial(persist,original=engine.persist)
    engine.restore=restore
    engine.main()
