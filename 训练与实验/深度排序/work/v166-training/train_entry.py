"""Keep the v164 workload, with a durable integrity journal for saved checkpoints."""

from functools import partial
from pathlib import Path
import runpy
import sys

from checkpoint_integrity import persist,restore


WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(WORK/'v164-training'))
from probe_workload import run
entry = runpy.run_path(str(WORK/'v160-training/train_entry.py'))
engine = entry['engine']

if __name__=='__main__':
    for name in ('calibrate','use_null','weight','stack'):
        setattr(engine,name,entry[name])
    engine.probe = lambda args:run(engine,args)
    engine.persist = partial(persist,original=engine.persist)
    engine.restore = restore
    engine.main()
