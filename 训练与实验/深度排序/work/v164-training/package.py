"""Build the verified training kit without changing its pinned v163 parent."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED,ZipFile


WORK = Path(__file__).resolve().parents[1]
BASE_SHA256 = '61db12c8a6f29bea8466b202f2d8e6687568b151f4e33573a7863f80d7a6a1ce'


def selected():
    groups = {
        'v164-data':'README.md round-1.txt round-2.txt build.py cases.jsonl receipt.json seal.json',
        'v164-training':('README.md assemble_data.py authority_metrics.py check_reserve.py check.py plan.py postflight.py '
                         'probe_workload.py profile_gpu.py run107.sh train_entry.py package.py separation.json engine-input.json '
                         'reserve.json profile-smoke/mb2.json profile-smoke/mb4.json cpu-resume/result.json '
                         'dataset/cards.json dataset/descriptions.json dataset/train.jsonl dataset/dev.jsonl dataset/receipt.json'),
    }
    names = {f'{folder}/{name}' for folder,entries in groups.items() for name in entries.split()}
    review = WORK/'v164-scope'
    if not (review/'README.md').is_file():
        raise ValueError('Expected final scope release notes')
    names.update(f'v164-scope/{p.name}' for p in review.iterdir() if p.is_file() and p.suffix in ('.py','.md','.json'))
    if (review/'exposed/grade.json').is_file():
        names.add('v164-scope/exposed/grade.json')
    return sorted(names)


def pack(base,out):
    if sha256(base.read_bytes()).hexdigest()!=BASE_SHA256:
        raise ValueError('The v163 training kit differs from its recorded SHA-256')
    files = selected()
    partial = out.with_suffix('.partial')
    if out.exists():
        raise FileExistsError(out)
    manifest = {}
    with ZipFile(base) as previous, ZipFile(partial,'x',ZIP_DEFLATED,compresslevel=4) as target:
        def save(path,data):
            if path in manifest:
                raise ValueError(f'Duplicate output {path}')
            manifest[path] = sha256(data).hexdigest()
            target.writestr(path,data)
        inherited = json.loads(previous.read('SHA256.json'))
        if set(previous.namelist())!=inherited.keys()|{'SHA256.json'}:
            raise ValueError('Unexpected v163 file list')
        for path,pin in inherited.items():
            data = previous.read(path)
            if sha256(data).hexdigest()!=pin:
                raise ValueError(f'Modified inherited member: {path}')
            save(path,data)
        for name in files:
            save('work/'+name,(WORK/name).read_bytes())
        target.writestr('SHA256.json',json.dumps(manifest,indent=2,sort_keys=True)+'\n')
    with ZipFile(partial) as result:
        if result.testzip() or set(result.namelist())!=manifest.keys()|{'SHA256.json'} or any(
                sha256(result.read(path)).hexdigest()!=pin for path,pin in manifest.items()):
            raise ValueError('The new training ZIP failed checksum validation')
    partial.replace(out)
    print(f'{len(manifest)} files verified, {out.stat().st_size} bytes')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    pack(args.base,args.out)
