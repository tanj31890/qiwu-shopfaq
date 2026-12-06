"""Verify training inputs against the exact deployed catalogue and package the preflight handoff."""
import argparse
import ast
from collections import Counter
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from protocol import assert_disjoint, digest, flatten, label_counts, load_rows

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
ROOT = WORK.parent
DATA = WORK / 'v141-data'
HTTP = WORK / 'v141-model-http'
ORACLE = WORK / 'v141-oracle'
SITE = WORK / 'v133-astra-compiled-source-runtime/shopfaq'


def preflight():
    spec = importlib.util.spec_from_file_location('training_catalogue_cards', HTTP / 'candidate_text.py')
    renderer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(renderer)
    cards = renderer.load_candidates(SITE)
    filenames = ('train.jsonl', 'train-synthetic.jsonl', 'dev.jsonl', 'dev-contrast.jsonl', 'test.jsonl')
    train, synth, dev, dev_contrast, test = [load_rows(DATA / name) for name in filenames]
    sets = [train + synth, dev + dev_contrast, test]
    assert_disjoint(sets[0], sets[1])
    assert_disjoint(sets[0], sets[2])
    assert_disjoint(sets[1], sets[2])
    receipt = {}
    for name, rows in zip(filenames, (train, synth, dev, dev_contrast, test), strict=True):
        meta = Counter()
        for row in rows:
            for c in row['candidates']:
                if cards[c['id']]['text'] != c['text']:
                    raise ValueError(f'HTTP candidate text mismatch: {row["id"]} / {c["id"]}')
                meta['all'] += 1
            reviewed = [c for c in row['candidates'] if c.get('supervised', True)]
            texts = {}
            for c in reviewed:
                texts.setdefault(c['text'], set()).add(c['label'])
            if any(len(labels) > 1 for labels in texts.values()):
                raise ValueError(f'Identical candidate text has conflicting supervision: {row["id"]}')
        receipt[name] = {'rows': len(rows), 'groups': len({r['group'] for r in rows}), 'candidates': meta['all'],
                         'reviewed_labels': label_counts(flatten(rows, True)), 'sha256': digest(DATA / name)}
    for file in (*HERE.glob('*.py'), HTTP / 'candidate_text.py', HTTP / 'host.py', HTTP / 'rank_client.py'):
        ast.parse(file.read_text(encoding='utf-8-sig'), feature_version=10)
    (HERE / 'preflight-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf8')
    return receipt


def pack(target, files):
    files = sorted(set(files))
    hashes = {f.relative_to(ROOT).as_posix(): digest(f) for f in files}
    with ZipFile(target, 'x', ZIP_DEFLATED, compresslevel=6) as archive:
        for f in files:
            archive.write(f, f.relative_to(ROOT).as_posix())
        archive.writestr('manifest-sha256.json', json.dumps(hashes, indent=2, sort_keys=True) + '\n')
    import hashlib
    with ZipFile(target) as archive:
        if archive.testzip() or any(hashlib.sha256(archive.read(name)).hexdigest() != sha for name, sha in hashes.items()):
            raise ValueError('Archive verify failed')
    print(len(files), digest(target), target, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--training', type=Path)
    p.add_argument('--eval', type=Path)
    args = p.parse_args()
    print(json.dumps(preflight(), indent=2), flush=True)
    if args.training:
        docs = [HERE / name for name in ('README.md', 'requirements.txt', 'smoke-receipt.json', 'preflight-receipt.json')]
        fixed_data = [DATA / name for name in ('README.md', 'receipt.json', 'train.jsonl', 'train-spans.jsonl', 'train-synthetic.jsonl',
                                             'dev.jsonl', 'dev-spans.jsonl', 'dev-contrast.jsonl', 'dev-contrast-receipt.json')]
        adapter = [HTTP / name for name in ('candidate_text.py', 'host.py', 'rank_client.py', 'replay.py', 'compare.py')]
        checks = [HTTP / 'actual-bge-http/summary.json', HTTP / 'final-lora-http/summary.json',
                  HTTP / 'upper-all-independent/summary.json', HTTP / 'upper-all-historical/summary.json',
                  ORACLE / 'receipts/result.json', HERE / 'final-bge-cpu/run.json']
        checks.append(HERE / 'rank-only-receipt.json')
        pack(args.training, [*HERE.glob('*.py'), *docs, *fixed_data, *adapter, *checks])
    if args.eval:
        holdout = DATA / 'new-independent'
        pack(args.eval, [DATA / 'test.jsonl', DATA / 'test-spans.jsonl', *holdout.glob('*.json'), *holdout.glob('*.py'),
                         holdout / 'README.md', holdout / 'v140-baseline/score.json',
                         WORK / 'v140-commerce-context/verify.py', WORK / 'v139-catalogue-selection/audit.py'])


if __name__ == '__main__':
    main()




