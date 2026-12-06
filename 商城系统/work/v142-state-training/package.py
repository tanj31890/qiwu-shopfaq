"""Assemble the tested v142 source/data overlay and optional local checkpoints."""
from hashlib import sha256
from pathlib import Path
import argparse
import ast
import json
from zipfile import ZIP_DEFLATED, ZipFile

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
ROOT=WORK.parent
DOMAIN=WORK/'v142-domain-data'
PRODUCT=WORK/'v142-product-data'
HTTP=WORK/'v142-state-http'


def digest(path):
    result=sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b''):
            result.update(block)
    return result.hexdigest()


def files(folder):
    return [p for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts and not p.name.startswith('.')]


def zip_verified(target, payload):
    payload=sorted(set(payload))
    check={p.relative_to(ROOT).as_posix():digest(p) for p in payload}
    with ZipFile(target,'x',ZIP_DEFLATED,compresslevel=3) as archive:
        for p in payload:
            archive.write(p,p.relative_to(ROOT).as_posix())
        archive.writestr('v142-sha256.json',json.dumps(check,indent=2,sort_keys=True)+'\n')
    with ZipFile(target) as archive:
        for name,expected in check.items():
            checksum=sha256()
            with archive.open(name) as source:
                for block in iter(lambda:source.read(4*1024*1024),b''):
                    checksum.update(block)
            if checksum.hexdigest()!=expected:
                raise ValueError(f'Published archive differs for {name}')
    print(target,len(payload),digest(target),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--weights',type=Path)
    args=parser.parse_args()
    scripts=[*HERE.glob('*.py'),*HTTP.glob('*.py')]
    for path in scripts:
        ast.parse(path.read_text(encoding='utf-8-sig'),feature_version=10)
    receipts=[HERE/'business.log',HERE/'contrast-probe.json',HERE/'paired-contrast.json',HERE/'bge-contrast.json',
              HERE/'model-http-check/model-receipt.json',HERE/'paired-http-check/model-receipt.json',HTTP/'acceptance.json',
              HTTP/'final-controls/control-summary.json']
    receipts.extend(HTTP/f'final-{suite}/summary.json' for suite in ('independent','fresh','historical'))
    arms=['operation-r1','product-base','product-transfer','product-paired']
    for run in arms:
        receipts.extend(HERE/run/f for f in ('settings.json','metrics.jsonl'))
    # The old opened benchmark is for evaluation only. State model training never reads it.
    old=files(WORK/'v141-model-http/evaluation-only')
    zip_verified(args.out,[*scripts,*files(DOMAIN),*files(PRODUCT),*receipts,*old,
                           HERE/'README.md',HERE/'product-augmentation.jsonl',HERE/'product-dev.jsonl',
                           HERE/'rbt3/model-manifest.json'])
    if args.weights:
        zip_verified(args.weights,[*files(HERE/'rbt3'),HERE/'operation-r1/best.pt',HERE/'product-paired/portable.pt'])


if __name__=='__main__':
    main()

