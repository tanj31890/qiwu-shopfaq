"""Recheck the v146 opened regression panel; no answer IDs are transmitted to the host."""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace
from run_controls import controls,WORK

sys.path.insert(0,str(WORK/'v146-audit'))
import audit


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,required=True)
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    with controls.app(out,'verified',a.model.resolve(),'v147') as (url,_):
        audit.run(SimpleNamespace(origin=url,label='v147 '+a.model.name,out=out/'http'))
