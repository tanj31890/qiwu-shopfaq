"""Publish the final data, evaluator, launcher and verification receipts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED,ZipFile


WORK = Path(__file__).resolve().parents[1]


def paths():
    groups = {
        'v151-maturity':'bge.json engine.py dataset/receipt.json',
        'v159-model/combined':'cases.jsonl scores.json',
        'v160-data':'README.md ABCD-LICENSE.txt build_abcd.py manifest.json train.dialogue.jsonl dev.dialogue.jsonl train.action.jsonl dev.action.jsonl',
        'v160-independent':'README.md build_panel.py families.txt seal.json catalogue.json cases.jsonl labels.jsonl',
        'v160-review':'fresh-code.json fresh-run/grade.json',
        'v160-training':'README.md build.py evaluate_scope.py plan.py profile_gpu.py run107.sh train_entry.py dataset/receipt.json dataset/train.jsonl dataset/dev.jsonl dataset/cards.json dataset/descriptions.json external-intent-svc.json',
        'v161-data':'README.md authoring.txt build.py cases.jsonl receipt.json seal.json',
        'v161-review/exposed-regression':'grade.json receipt.json bound.json',
        'v161-training':'README.md build_extension.py check_extension.py check_postflight.py package.py plan.py postflight.py profile_gpu.py run107.sh train_entry.py reserve.json cpu-resume/result.json dataset/receipt.json dataset/train.jsonl dataset/dev.jsonl dataset/cards.json dataset/descriptions.json',
    }
    selected = {f'{folder}/{name}' for folder,names in groups.items() for name in names.split()}
    for lock in ('v160-review/fresh-code.json','v161-review/code.json'):
        pinned = json.loads((WORK/lock).read_bytes())['files']
        for name,pin in pinned.items():
            if sha256((WORK/name).read_bytes()).hexdigest()!=pin:
                raise ValueError(f'Pinned evaluation source changed: {name}')
        selected.update(pinned)
    final_checks = WORK/'v161-review'
    selected.update(f'v161-review/{file.name}' for file in final_checks.iterdir() if file.is_file()
                    and file.suffix in ('.py','.md','.json'))
    return sorted(selected)


def pack(out):
    partial = out.with_suffix('.partial')
    if out.exists():
        raise FileExistsError(out)
    manifest = {}
    with ZipFile(partial,'x',ZIP_DEFLATED) as archive:
        for name in paths():
            data = (WORK/name).read_bytes()
            entry = f'work/{name}'
            archive.writestr(entry,data)
            manifest[entry] = sha256(data).hexdigest()
        archive.writestr('SHA256.json',json.dumps(manifest,indent=2)+'\n')
    with ZipFile(partial) as archive:
        if archive.testzip() or set(archive.namelist())!=(manifest.keys()|{'SHA256.json'}):
            raise ValueError('Archive listing failed verification')
        for name,pin in manifest.items():
            if sha256(archive.read(name)).hexdigest()!=pin:
                raise ValueError(f'SHA failed for {name}')
    partial.replace(out)
    print(f'{len(manifest)} files verified, {out.stat().st_size} bytes')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    pack(p.parse_args().out)
