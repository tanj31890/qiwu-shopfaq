"""Build the verified training kit and retain all immutable v164 dependencies."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED,ZipFile


WORK = Path(__file__).resolve().parents[1]
BASE_SHA256 = '140ee611025a9d8f5cda3c01decdae84aeedbf52dd488071f7e6863cf7b3fc63'


def selected():
    lists = {
        'v165-data':'README.md round-1.txt round-2.txt build.py check_release.py cases.jsonl receipt.json seal.json',
        'v165-training':('README.md checkpoint_integrity.py train_entry.py profile_gpu.py run107.sh assemble.py panels.py audit.py '
                         'postflight.py plan.py check.py package.py engine-input.json audit.json cpu-resume/result.json '
                         'dataset/cards.json dataset/descriptions.json dataset/train.jsonl dataset/dev.jsonl dataset/receipt.json '
                         'companion/cases.jsonl companion/catalogue.json companion/labels.jsonl companion/seal.json'),
    }
    additions = {f'{directory}/{name}' for directory,files in lists.items() for name in files.split()}
    scope = WORK/'v165-scope'
    names = ('README.md','measurement_scope.py','check_measurement.py','check_regressions.py','replay_exposed.py',
             'baseline-expanded.json','first-expanded.json','candidate.json','prior.json')
    additions.update('v165-scope/'+name for name in names)
    for name in ('bound.json','code.json','grade.json','receipt.json','predictions.jsonl'):
        if not (scope/'verified'/name).is_file():
            raise ValueError(f'Missing finalized scope receipt: {name}')
        additions.add(f'v165-scope/verified/{name}')
    return sorted(additions)


def pack(base,out):
    if sha256(base.read_bytes()).hexdigest()!=BASE_SHA256 or out.exists():
        raise ValueError('Expected original v164 training ZIP and new output')
    files = selected()
    pending = out.with_suffix('.partial')
    manifest = {}
    with ZipFile(base) as old, ZipFile(pending,'x',ZIP_DEFLATED,compresslevel=4) as archive:
        def add(name,data):
            if name in manifest:
                raise ValueError(f'Duplicated archive member {name}')
            archive.writestr(name,data)
            manifest[name] = sha256(data).hexdigest()
        expected = json.loads(old.read('SHA256.json'))
        if set(old.namelist())!=expected.keys()|{'SHA256.json'}:
            raise ValueError('Unexpected predecessor file set')
        for name,pin in expected.items():
            payload = old.read(name)
            if pin!=sha256(payload).hexdigest():
                raise ValueError(f'A v164 member differs from its receipt: {name}')
            add(name,payload)
        for name in files:
            add('work/'+name,(WORK/name).read_bytes())
        archive.writestr('SHA256.json',json.dumps(manifest,indent=2,sort_keys=True)+'\n')
    with ZipFile(pending) as released:
        if released.testzip() or set(released.namelist())!=manifest.keys()|{'SHA256.json'} or any(
                sha256(released.read(name)).hexdigest()!=pin for name,pin in manifest.items()):
            raise ValueError('v165 archive verification failed')
    pending.replace(out)
    print(f'{len(manifest)} files verified, {out.stat().st_size} bytes')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    pack(args.base,args.out)
