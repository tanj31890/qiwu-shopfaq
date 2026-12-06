"""Use existing audited cards to train current-scope selection after corrections."""

import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
BASE = WORK/'v167-data/dataset'
sys.path.insert(0, str(WORK/'v168-scope'))
from corrections import bind, AXES, LABEL, CARD

spec = importlib.util.spec_from_file_location('v167_fit_data', WORK/'v167-data/build.py')
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)


EDIT = {'sku': '型号更正为{}。', 'revision': '修订改为{}。',
        'condition': '工况换成{}。', 'source': '改用《{}》。'}
TRANSITION = ('刚才看串了。', '我更正一下。', '前面记错了。')


def contrasts():
    rows, cards, _ = prior.contrasts()
    additions, by_axis = [], Counter()
    for offset in range(0, len(rows), 2):
        yes, no = rows[offset:offset+2]
        old, = yes['gold']
        new, = set(no['ids']) - set(yes['ids'])
        scopes = (CARD.fullmatch(cards[id]).groupdict() for id in (old, new))
        first, second = scopes
        axis, = [name for name in AXES if first[name] != second[name]]
        paired = set(yes['ids']) | set(no['ids'])
        question = yes['turns'][-1]
        for direction, (before, after, chosen) in enumerate(((first,second,new), (second,first,old))):
            style = (offset//2 + direction) % 4
            correction = (EDIT[axis].format(after[axis]) if style == 0 else
                          TRANSITION[style-1]+LABEL[axis].format(after[axis])+'。')
            if axis == 'sku' and style == 0:
                correction += '。'.join(LABEL[name].format(after[name]) for name in AXES if name != axis)+'。'
            original = '，'.join(LABEL[name].format(before[name]) for name in AXES)+'。'
            turns = [original, correction, question]
            for menu,want in ((paired,[chosen]), (paired-{chosen},[])):
                _, visible, reason, edited = bind(turns, {key:cards[key] for key in menu})
                if not edited or (set(visible) != set(want) and set(visible) != (set(want) | (paired-{old,new}))) or (want and reason):
                    raise ValueError(f'Current scope did not isolate the authored card: {yes["scope_intent"]}/{axis}, {reason}')
                if (old in visible) != (old in want) or (new in visible) != (new in want):
                    raise ValueError('Opposite authority survived the catalogue scope filter')
                additions.append(dict(turns=turns, focus=yes['focus'], scenario=yes['scenario'],
                                      scope_family=yes['scope_family'], ids=sorted(menu), gold=want,
                                      scope_intent=yes['scope_intent'].replace('v167-', 'v168-correction-'), correction_axis=axis))
        by_axis[axis] += 4
    menus = Counter((r['scope_intent'], tuple(r['ids'])) for r in additions if r['gold'])
    if len(additions) != 240 or len(menus) != 60 or set(menus.values()) != {2}:
        raise ValueError('Correction pack is missing an opposite-order or unavailable-evidence control')
    return additions, by_axis


def build(out):
    earlier = prior.read(BASE/'receipt.json')
    for name, pin in earlier['files'].items():
        if prior.digest(BASE/name) != pin:
            raise ValueError(f'v167 fitting source changed: {name}')
    additions, axes = contrasts()
    existing = {tuple(row['turns']) for row in map(json.loads, (BASE/'train.jsonl').read_bytes().splitlines())}
    if any(tuple(row['turns']) in existing for row in additions):
        raise ValueError('New multi-turn history is already in the inherited fit')
    out.mkdir(parents=True, exist_ok=False)
    for name in ('cards.json', 'descriptions.json', 'dev.jsonl'):
        (out/name).write_bytes((BASE/name).read_bytes())
    payload = ''.join(json.dumps(row, ensure_ascii=False, sort_keys=True)+'\n' for row in additions).encode()
    (out/'train.jsonl').write_bytes((BASE/'train.jsonl').read_bytes().rstrip(b'\n')+b'\n'+payload)
    old = earlier['rows']['train']['total']
    receipt = dict(files={name:prior.digest(out/name) for name in earlier['files']}, inherited_v167=earlier['files'],
                   rows={'train':dict(from_v167=old, added=len(additions), total=old+len(additions)),
                         'dev':dict(from_v167=924, added=0, total=924)},
                   correction_axes=dict(axes), added_family_count=len({row['scope_family'] for row in additions}),
                   calibration_seal_sha256=earlier['calibration_seal_sha256'],
                   model_holdout_rows_in_fitting=0, additions_sha256=sha256(payload).hexdigest())
    prior.write(out/'receipt.json', receipt)
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    print(json.dumps(build(parser.parse_args().out), ensure_ascii=False))
