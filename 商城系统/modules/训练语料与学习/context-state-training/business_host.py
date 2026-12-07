"""Force the verified catalogue bridge during the existing business HTTP replay."""
from pathlib import Path
import runpy
import sys

host=Path(__file__).resolve().parent.parent/'v142-state-http/host.py'
sys.path.insert(0,str(host.parent))
sys.argv=[str(host),*sys.argv[1:],'--state-mode','verified','--state-provider','catalogue']
runpy.run_path(str(host),run_name='__main__')

