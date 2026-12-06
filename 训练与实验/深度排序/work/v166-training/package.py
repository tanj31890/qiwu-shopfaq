"""Package the complete simulated acceptance and separately sealed model assets."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED,ZipFile


WORK = Path(__file__).resolve().parents[1]
BASE = '9cb5c97f93ea0b248fac3d47a29ab1f8612f75bb5b63c2b32e39238305095867'


def files():
    new = {
        'v166-training':('README.md package.py assemble_intents.py calibrate.py authority_metrics.py postflight.py plan.py check.py '
                          'run107.sh profile_gpu.py train_entry.py checkpoint_integrity.py audit.json engine-input.json cpu-resume/result.json '
                          'dataset/cards.json dataset/descriptions.json dataset/train.jsonl dataset/dev.jsonl dataset/receipt.json '
                          'calibration/cases.jsonl calibration/catalogue.json calibration/labels.jsonl calibration/seal.json'),
        'v166-test':'README.md benchmark.py scenarios.py self_check.py',
    }
    selected = {f'{folder}/{name}' for folder,names in new.items() for name in names.split()}
    path = WORK/'v166-scope'
    if not (path/'README.md').exists():
        raise ValueError('Expected final specification review notes')
    selected.update(f'v166-scope/{p.name}' for p in path.iterdir() if p.is_file() and p.suffix in ('.md','.py','.json'))
    return sorted(selected)


def pack(base,out):
    if sha256(base.read_bytes()).hexdigest()!=BASE or out.exists():
        raise ValueError('Expected the previous certified package and a new output filename')
    added = files()
    draft = out.with_suffix('.partial')
    manifest = {}
    with ZipFile(base) as original, ZipFile(draft,'x',ZIP_DEFLATED,compresslevel=4) as packaged:
        def push(path,content):
            if path in manifest:
                raise ValueError(f'Duplicate archive entry: {path}')
            manifest[path] = sha256(content).hexdigest()
            packaged.writestr(path,content)
        previous = json.loads(original.read('SHA256.json'))
        if set(original.namelist())!=previous.keys()|{'SHA256.json'}:
            raise ValueError('Prior archive differs from its manifest')
        for path,pin in previous.items():
            blob = original.read(path)
            if sha256(blob).hexdigest()!=pin:
                raise ValueError(f'Prior archive member changed: {path}')
            push(path,blob)
        for path in added:
            push('work/'+path,(WORK/path).read_bytes())
        packaged.writestr('SHA256.json',json.dumps(manifest,indent=2,sort_keys=True)+'\n')
    with ZipFile(draft) as ready:
        if (ready.testzip() or set(ready.namelist())!=manifest.keys()|{'SHA256.json'} or
                any(sha256(ready.read(path)).hexdigest()!=pin for path,pin in manifest.items())):
            raise ValueError('Archive self-check failed')
    draft.replace(out)
    print(f'{len(manifest)} verified files, {out.stat().st_size} bytes')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    pack(args.base,args.out)
