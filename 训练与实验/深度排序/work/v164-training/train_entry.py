"""Use the unchanged training loop and compare real effective-batch profiles."""

from pathlib import Path
import runpy
import sys

from probe_workload import run


parent = Path(__file__).resolve().parents[1]/'v160-training/train_entry.py'
sys.path.insert(0,str(parent.parent))
original = runpy.run_path(str(parent))
restore = original['restore']

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='probe':
        engine = original['engine']
        for name in ('calibrate','use_null','weight','stack','restore'):
            setattr(engine,name,original[name])
        engine.probe = lambda args:run(engine,args)
        engine.main()
    else:
        runpy.run_path(str(parent),run_name='__main__')
