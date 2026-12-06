"""Run the unchanged, previously verified v160 training implementation."""

from pathlib import Path
import runpy
import sys


ENTRY = Path(__file__).resolve().parents[1]/'v160-training/train_entry.py'
if __name__=='__main__':
    runpy.run_path(str(ENTRY),run_name='__main__')
else:
    sys.path.insert(0,str(ENTRY.parent))
    restore = runpy.run_path(str(ENTRY))['restore']
