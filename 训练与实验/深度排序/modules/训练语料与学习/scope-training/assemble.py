"""Build the expanded fit publication and hold back whole families for model testing."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
PREVIOUS = WORK/'v164-training/dataset'
SOURCE = WORK/'v165-data'
_path = sys.path[:]
try:
    sys.path.insert(0,str(WORK/'v164-training'))
    from assemble_data import (SPLITS,add_groups,digest,menu_for_verifier,normalized,old_scope_rows,
                               publication,read,validate,write)
finally:
    sys.path[:] = _path


def jsonl(path, rows):
    data = ''.join(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n' for row in rows).encode()
    path.write_bytes(data)


def panel_for(reserve,out):
    catalogue,cases,labels = {},[],[]
    for r in reserve:
        family = r['family']
        if catalogue.setdefault(family,r['roles'])!=r['roles']:
            raise ValueError(f'Companion family changed its directory: {family}')
        cards = {key:'虚构商品资料｜'+body.removeprefix('模拟资料｜') for key,body in r['menu'].items()}
        desc = {key:axes['reference'] for key,axes in r['roles'].items()}
        cases.append(dict(id=r['id'],family=family,category=r['category'],turns=r['turns'],menu=cards,fields=desc))
        labels.append({name:r[name] for name in ('id','pair_id','target_field','supporting_card_ids')})
    out.mkdir(parents=True,exist_ok=False)
    jsonl(out/'cases.jsonl',cases)
    jsonl(out/'labels.jsonl',labels)
    write(out/'catalogue.json',catalogue)
    write(out/'seal.json',{'files_sha256':{f:digest(out/f) for f in ('cases.jsonl','catalogue.json','labels.jsonl')}})


def build(out, companion):
    records,pin = publication(SOURCE/'cases.jsonl',SOURCE/'seal.json')
    v164_records,v164_pin = publication(WORK/'v164-data/cases.jsonl',WORK/'v164-data/seal.json')
    groups, terminals = validate(records,old_scope_rows()+v164_records)
    prev = read(PREVIOUS/'receipt.json')
    if prev['source_sha256']!=v164_pin:
        raise ValueError('The v164 author release does not match its fit receipt')
    for key,value in prev['files'].items():
        if digest(PREVIOUS/key)!=value:
            raise ValueError(f'Included predecessor publication changed: {key}')
    for prior in (PREVIOUS/'train.jsonl',PREVIOUS/'dev.jsonl',WORK/'v160-independent/cases.jsonl'):
        with prior.open(encoding='utf-8') as f:
            if any(normalized(r['turns'][-1]) in terminals or normalized(r.get('focus','')) in terminals for r in map(json.loads,f)):
                raise ValueError('Edited questions overlap an earlier publication')
    fitted, raw = {},{}
    for pair,items in groups.items():
        if items[0]['split'] not in SPLITS:
            continue
        transformed = []
        for row in items:
            ids = {key:'v165-'+sha256(body.encode()).hexdigest() for key,body in row['menu'].items()}
            menu = {ids[key]:body for key,body in row['menu'].items()}
            raw.update((f'v160-proof/{k}',v) for k,v in menu.items())
            transformed.append(dict(row,menu=menu_for_verifier(menu),
                                    supporting_card_ids=[ids[k] for k in row['supporting_card_ids']]))
        fitted[pair] = transformed
    new_cards = {}
    ranked,kinds = add_groups(fitted,new_cards)
    old_cards = read(PREVIOUS/'cards.json')
    if old_cards.keys()&new_cards.keys():
        raise ValueError('A new card reused an inherited ID')
    reserve = [r for r in records if r['split']=='dev']
    reserve_families = {r['family'] for r in reserve}
    if not reserve or any(r['scope_family'] in reserve_families for rows in ranked.values() for r in rows):
        raise ValueError('A model-only family entered fitting')
    out.mkdir(parents=True,exist_ok=False)
    write(out/'cards.json',old_cards|new_cards|raw)
    (out/'descriptions.json').write_bytes((PREVIOUS/'descriptions.json').read_bytes())
    totals = {}
    for split,rows in ranked.items():
        filename = split+'.jsonl'
        old = (PREVIOUS/filename).read_bytes()
        count = len(old.splitlines())
        if not old.endswith(b'\n'):
            old += b'\n'
        new = ''.join(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n' for row in rows).encode()
        (out/filename).write_bytes(old+new)
        totals[split] = dict(from_v164=count,added=len(rows),total=count+len(rows),tasks=dict(kinds[split]),
                             families=len({r['scope_family'] for r in rows}))
    panel_for(reserve,companion)
    final = dict(files={name:digest(out/name) for name in prev['files']},inherited_v164=prev['files'],
                 rows=totals,source_sha256=pin,companion_rows=len(reserve),companion_families=len(reserve_families),
                 companion_seal_sha256=digest(companion/'seal.json'),companion_rows_in_fitting=0)
    write(out/'receipt.json',final)
    print(json.dumps({k:final[k] for k in ('rows','companion_rows','companion_families')},ensure_ascii=False))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('companion',type=Path)
    a = p.parse_args()
    build(a.out,a.companion)
