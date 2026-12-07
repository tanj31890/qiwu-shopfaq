"""Extend the verified v161 kit with the immutable final blind panel and trainer."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED,ZipFile


WORK = Path(__file__).resolve().parents[1]
V161_SHA = '6cc33f9f7f2011ff2566d2483fe9830a1a52e73786c8ce43dea83de8874ed8e7'


def publication_files():
    additions = {
        'v163-data':'README.md build_panel.py verify_panel.py families.txt seal.json cases.jsonl catalogue.json labels.jsonl',
        'v163-training':('README.md package.py build_temporal.py check_release.py audit_separation.py separation.json '
                         'postflight.py plan.py profile_gpu.py train_entry.py run107.sh adapter_validation.py cpu-resume/result.json engine-input.json adapter-check.json '
                         'dataset/receipt.json dataset/cards.json dataset/descriptions.json dataset/train.jsonl dataset/dev.jsonl'),
    }
    selected = {f'{folder}/{name}' for folder,names in additions.items() for name in names.split()}
    selected.add('v159-review/probe.py')
    selected.update(f'v163-review/{p.name}' for p in (WORK/'v163-review').iterdir()
                    if p.is_file() and p.suffix in ('.json','.py','.md'))
    if 'v163-review/README.md' not in selected or 'v163-review/exact_scope.py' not in selected:
        raise ValueError('Expected final specification workflow and verification notes')
    return sorted(selected)


def assemble(parent, out):
    if sha256(parent.read_bytes()).hexdigest()!=V161_SHA:
        raise ValueError('Original v161 training kit differs from its verified hash')
    if out.exists():
        raise FileExistsError(out)
    staging = out.with_suffix('.partial')
    manifest = {}
    with ZipFile(parent) as old, ZipFile(staging,'x',ZIP_DEFLATED,compresslevel=4) as zip_out:
        def add(path,blob):
            if path in manifest:
                raise ValueError(f'Release file duplicated: {path}')
            zip_out.writestr(path,blob)
            manifest[path] = sha256(blob).hexdigest()

        base = json.loads(old.read('SHA256.json'))
        if set(old.namelist())!=base.keys()|{'SHA256.json'}:
            raise ValueError('Unexpected v161 archive layout')
        for path,pin in base.items():
            body = old.read(path)
            if sha256(body).hexdigest()!=pin:
                raise ValueError(f'Original archive file changed: {path}')
            add(path,body)
        for path in publication_files():
            add('work/'+path,(WORK/path).read_bytes())
        zip_out.writestr('SHA256.json',json.dumps(manifest,indent=2,sort_keys=True)+'\n')
    with ZipFile(staging) as built:
        if (built.testzip() or set(built.namelist())!=manifest.keys()|{'SHA256.json'} or
                any(sha256(built.read(path)).hexdigest()!=pin for path,pin in manifest.items())):
            raise ValueError('New training kit did not pass archive verification')
    staging.replace(out)
    print(f'{len(manifest)} verified files, {out.stat().st_size} bytes')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('parent',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    assemble(args.parent,args.out)
