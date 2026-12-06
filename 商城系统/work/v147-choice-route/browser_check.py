"""Exercise the actual browser chat including assistant messages and the renewed second button."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'v147-route'))
from run_controls import controls
controls.HERE=HERE

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('out',type=Path);p.add_argument('--model',type=Path,required=True)
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    node=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    env=dict(os.environ,SHOPFAQ_PLAYWRIGHT=str(node/'node_modules/playwright'),
             SHOPFAQ_EDGE=str(Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'))
    with controls.app(out,'verified',a.model.resolve(),'v147') as (url,_):
        subprocess.run([str(node/'bin/node.exe'),str(HERE/'browser.cjs'),url,str(out)],env=env,check=True,timeout=120)
