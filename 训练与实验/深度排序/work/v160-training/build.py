"""Add field selection and evidence applicability groups to the inherited ranker data."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


WORK = Path(__file__).resolve().parents[1]
STAGED = WORK/'v152-sim-rank/staged'
SCOPES = WORK/'v159-model/combined'
SPLITS = {'train': 'train', 'calibration': 'dev'}
AXES = {'object':'测量部件','reference':'参照边界','measurement':'测量方向和量','state':'测量状态'}
sys.path.insert(0, str(WORK/'v157-model'))
from current_request import confirm


def digest(path):
    with path.open('rb') as f:
        return sha256(f.read()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'))+'\n', encoding='utf-8', newline='\n')


def scope_groups(source, splits=SPLITS):
    source_pin = read(SCOPES/'scores.json')['cases_sha256']
    if digest(source) != source_pin:
        raise ValueError('Changed v159 development source')
    groups = defaultdict(list)
    category_splits = {}
    family_splits = {}
    for line in source.read_bytes().splitlines():
        row = json.loads(line)
        for mapping, key in ((category_splits,'category'),(family_splits,'family')):
            if mapping.setdefault(row[key], row['split']) != row['split']:
                raise ValueError('Product families or categories cross the split')
        if row['split'] in splits:
            groups[row['pair_id']].append(row)
    return groups, source_pin


def masked(turns, fields):
    pattern = re.compile('|'.join(re.escape(name) for name in sorted(fields, key=len, reverse=True)))
    return [pattern.sub('【规格】', turn) for turn in turns]


def add_groups(groups, cards, splits=SPLITS):
    added = defaultdict(list)
    counts = defaultdict(Counter)
    for pair, arms in groups.items():
        if len(arms) != 2 or sum(bool(r['supporting_card_ids']) for r in arms) != 1:
            raise ValueError(f'Invalid positive/negative pair {pair}')
        a,b = arms
        shared = ('turns','fields','roles','target_field','category','family','split')
        if any(a[k] != b[k] for k in shared) or set(a['fields']) != set(a['roles']):
            raise ValueError(f'Unmatched field query {pair}')
        split = splits[a['split']]
        target = a['target_field']
        scope_cards = {}
        for i, (field, text) in enumerate(sorted(a['fields'].items())):
            k = f'v160-role/{pair}/{i}'
            scope_cards[field] = k
            scope = '。'.join(f'{label}：{a["roles"][field][axis]}' for axis,label in AXES.items())
            cards[k] = f'商品规格字段：{field}。含义：{text}。{scope}'
        history = masked(a['turns'],a['fields'])
        added[split].append({'turns':history,'focus':'选择顾客所指的规格字段。'+history[-1],
                             'ids':list(scope_cards.values()),'gold':[scope_cards[target]],
                             'scenario':'v160_scope_role','scope_family':a['family'],'scope_intent':pair})
        counts[split]['role_groups'] += 1
        for row in arms:
            proof = confirm(row['turns'],row['menu'],target)
            gold = row['supporting_card_ids']
            if (gold and proof.get('card_id') not in gold) or (not gold and proof.get('action') == 'cite'):
                raise ValueError(f'Cannot verify supervised evidence through catalogue: {row["id"]}')
            ids = []
            for old, raw in sorted(row['menu'].items()):
                key = f'v160-proof/{old}'
                if cards.setdefault(key,raw) != raw:
                    raise ValueError(f'Evidence ID changed content: {old}')
                ids.append(key)
            added[split].append({'turns':row['turns'],
                                 'focus':f'顾客已选择规格字段“{target}”。查找当前适用原件。'+row['turns'][-1],
                                 'ids':ids,'gold':[f'v160-proof/{k}' for k in gold],
                                 'scenario':'v160_scope_proof','scope_family':row['family'],'scope_intent':pair})
            counts[split]['proof_available' if gold else 'proof_missing'] += 1
    return added, counts


def build(out):
    base = read(STAGED/'receipt.json')
    for name, pin in base['sha256'].items():
        if digest(STAGED/name) != pin:
            raise ValueError(f'Inherited ranking input changed: {name}')
    groups, source_pin = scope_groups(SCOPES/'cases.jsonl')
    cards = read(STAGED/'cards.json')
    added, counts = add_groups(groups,cards)
    out.mkdir(parents=True, exist_ok=False)
    write(out/'cards.json',cards)
    (out/'descriptions.json').write_bytes((STAGED/'descriptions.json').read_bytes())
    rows = {}
    for split, block in added.items():
        file = split+'.jsonl'
        old = (STAGED/file).read_bytes().splitlines(keepends=True)
        with (out/file).open('wb') as f:
            f.writelines(old)
            if old and not old[-1].endswith(b'\n'):
                f.write(b'\n')
            for row in block:
                f.write((json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n').encode('utf-8'))
        rows[split] = {'inherited':len(old),'added':len(block),'tasks':dict(counts[split])}
    receipt = {'rows':rows,'inherited_inputs':base['sha256'],'scope_source_sha256':source_pin,
               'heldout_scope_rows_in_training':0,
               'files':{name:digest(out/name) for name in base['sha256']}}
    write(out/'receipt.json',receipt)
    print(json.dumps(rows, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    build(parser.parse_args().out)
