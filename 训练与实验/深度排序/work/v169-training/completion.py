"""Check that the actual v169 renderer-specific entry point wrote the checkpoint."""

from hashlib import sha256
import argparse
import importlib.util
import json
from pathlib import Path
import sys


HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('v167_completion_policy',HERE.parent/'v167-trainfix/completion.py')
inherited=importlib.util.module_from_spec(spec)
spec.loader.exec_module(inherited)
old=inherited.config_for


def config_for(*args):
    return dict(old(*args),entrypoint=sha256((HERE/'train_entry.py').read_bytes()).hexdigest())


inherited.config_for=config_for
verify_run=inherited.verify_run


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run_dir',type=Path)
    p.add_argument('data',type=Path)
    p.add_argument('--recoverable-export',action='store_true')
    a=p.parse_args()
    print(json.dumps(verify_run(a.run_dir,json.load(sys.stdin),a.data,a.recoverable_export),sort_keys=True))
