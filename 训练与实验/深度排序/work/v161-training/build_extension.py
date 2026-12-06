"""Extend the pinned v160 ranker data with untouched practical scope examples."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys
import unicodedata


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
OLD = WORK/'v160-training/dataset'
NEW = WORK/'v161-data'
sys.path.insert(0,str(WORK/'v160-training'))
from build import SCOPES,SPLITS,add_groups,digest,read,write
from catalog import CARD


QUANTITY = re.compile(r'([−+-]?\d+(?:\.\d+)?)[ \u00a0\u202f]?([\u4e00-\u9fff]+|[A-Za-zμµ%°/]+)')


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())


def menu_for_verifier(menu):
    out = {}
    for key,body in menu.items():
        card = CARD.fullmatch(body)
        value = QUANTITY.fullmatch(card['value']) if card else None
        if not value:
            raise ValueError(f'Unexpected quantity in new evidence: {key}')
        start,end = card.span('value')
        out[key] = body[:start]+''.join(value.groups()).replace('−','-')+body[end:]
    return out


def publication(source, seal):
    pins = read(seal)
    expected = next((bucket['cases.jsonl'] for bucket in (pins.get('files_sha256',{}),pins.get('sha256',{}),pins.get('files',{})) if 'cases.jsonl' in bucket),None)
    source_hash = digest(source)
    if expected!=source_hash:
        raise ValueError('New scope release differs from the author seal')
    return [json.loads(line) for line in source.read_bytes().splitlines()],source_hash


def check_splits(new, old):
    if {r['split'] for r in new}!={'train','calibration','dev'}:
        raise ValueError('New publication needs train, calibration and dev')
    for key in ('category','family','pair_id','id'):
        if {r[key] for r in new}&{r[key] for r in old}:
            raise ValueError(f'New scope release overlaps earlier {key}')
        split = {}
        for r in new:
            if split.setdefault(r[key],r['split'])!=r['split']:
                raise ValueError(f'{key} crosses new splits')
    if {key for r in new for key in r['menu']} & {key for r in old for key in r['menu']}:
        raise ValueError('New evidence identifiers overlap earlier cases')
    inherited = {normalized(r['turns'][-1]) for r in old}
    questions = {}
    for r in new:
        question = normalized(r['turns'][-1])
        if not question or question in inherited or questions.setdefault(question,r['pair_id'])!=r['pair_id']:
            raise ValueError('Repeated terminal utterance outside a single evidence pair')


def build(source, seal, out):
    new, source_pin = publication(source,seal)
    original = [json.loads(line) for line in (SCOPES/'cases.jsonl').read_bytes().splitlines()]
    check_splits(new,original)
    old = read(OLD/'receipt.json')
    for file,pin in old['files'].items():
        if digest(OLD/file)!=pin:
            raise ValueError(f'Inherited v160 dataset changed: {file}')
    recent_questions = {normalized(r['turns'][-1]) for r in new}
    for prior in (OLD/'train.jsonl',OLD/'dev.jsonl',WORK/'v160-independent/cases.jsonl'):
        with prior.open(encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                if normalized(row['turns'][-1]) in recent_questions:
                    raise ValueError(f'New product question overlaps {prior}')
    groups = defaultdict(list)
    raw_cards = {}
    for r in new:
        if r['split'] not in SPLITS:
            continue
        groups[r['pair_id']].append(dict(r,menu=menu_for_verifier(r['menu'])))
        for key,body in r['menu'].items():
            name = f'v160-proof/{key}'
            if raw_cards.setdefault(name,body)!=body:
                raise ValueError(f'New authority ID changed text: {name}')
    new_cards = {}
    added,counts = add_groups(groups,new_cards)
    cards = read(OLD/'cards.json')
    if cards.keys()&new_cards.keys():
        raise ValueError('New cards reuse an inherited engine ID')
    cards.update(new_cards)
    cards.update(raw_cards)
    out.mkdir(parents=True,exist_ok=False)
    write(out/'cards.json',cards)
    (out/'descriptions.json').write_bytes((OLD/'descriptions.json').read_bytes())
    manifest = {}
    for split,rows in added.items():
        file = split+'.jsonl'
        data = (OLD/file).read_bytes()
        payload = ''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n' for r in rows).encode('utf-8')
        (out/file).write_bytes(data+payload)
        manifest[split] = {'from_v160':len(data.splitlines()),'added':len(rows),'tasks':dict(counts[split])}
    receipt = {'files':{name:digest(out/name) for name in old['files']},'rows':manifest,'source_sha256':source_pin,
               'inherited_v160':old['files'],'new_rows_by_source_split':dict(Counter(r['split'] for r in new)),
               'heldout_scope_rows_in_training':0}
    write(out/'receipt.json',receipt)
    print(json.dumps(receipt['rows'],ensure_ascii=False))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--source',type=Path,default=NEW/'cases.jsonl')
    p.add_argument('--seal',type=Path,default=NEW/'seal.json')
    args = p.parse_args()
    build(args.source,args.seal,args.out)
