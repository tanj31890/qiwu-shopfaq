"""Append newly authored product families and preserve the existing fit publication."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
OLD = WORK/'v163-training/dataset'
SOURCE = WORK/'v164-data'
_path = sys.path[:]
try:
    sys.path.insert(0,str(WORK/'v161-training'))
    from build_extension import CARD,SPLITS,add_groups,digest,menu_for_verifier,normalized,publication,read,write
finally:
    sys.path[:] = _path


def old_scope_rows():
    files = (WORK/'v159-model/combined/cases.jsonl',WORK/'v161-data/cases.jsonl')
    return [json.loads(line) for file in files for line in file.read_bytes().splitlines()]


def validate(new, previous):
    if {r['split'] for r in new}!={'train','calibration','dev'}:
        raise ValueError('Expected train, calibration and development reserve')
    for key in ('family','id','pair_id','category'):
        if key!='category' and {r[key] for r in new}&{r[key] for r in previous}:
            raise ValueError(f'An authored identity overlaps earlier cases: {key}')
        partitions = {}
        for r in new:
            if partitions.setdefault(r[key],r['split'])!=r['split']:
                raise ValueError(f'An authored {key} crosses splits')
    if len({r['id'] for r in new})!=len(new):
        raise ValueError('Repeated authored case ID')
    groups = defaultdict(list)
    outer_questions = {normalized(r['turns'][-1]) for r in previous}
    questions = {}
    ids = {key for r in previous for key in r['menu']}
    for r in new:
        terminal = normalized(r['turns'][-1])
        if (not terminal or terminal in outer_questions or questions.setdefault(terminal,r['pair_id'])!=r['pair_id']
                or ids&r['menu'].keys()):
            raise ValueError(f'Overlapping authored question or evidence: {r["id"]}')
        groups[r['pair_id']].append(r)
    for key,arms in groups.items():
        if len(arms)!=2 or sum(bool(r['supporting_card_ids']) for r in arms)!=1:
            raise ValueError(f'Invalid evidence pair: {key}')
        a,b = sorted(arms,key=lambda item:not item['supporting_card_ids'])
        stable = ('turns','roles','fields','target_field','family','category','split')
        if any(a[name]!=b[name] for name in stable) or len(a['supporting_card_ids'])!=1:
            raise ValueError(f'Counterfactual changed intent: {key}')
        before,after = set(a['menu'].values()),set(b['menu'].values())
        removed, added = before-after,after-before
        if len(removed)!=1 or len(added)!=1 or next(iter(removed))!=a['menu'][a['supporting_card_ids'][0]]:
            raise ValueError(f'Counterfactual did not change one target card: {key}')
        axes = ('source','sku','revision','condition')
        old_card, new_card = (CARD.fullmatch(next(iter(subset))).groupdict() for subset in (removed,added))
        changed = {axis for axis in old_card if old_card[axis]!=new_card[axis]}
        if len(changed)!=1 or not changed<=set(axes):
            raise ValueError(f'Counterfactual changed more than authority: {key}')
    return groups,questions.keys()


def build(out):
    data, source_pin = publication(SOURCE/'cases.jsonl',SOURCE/'seal.json')
    groups, questions = validate(data,old_scope_rows())
    before = read(OLD/'receipt.json')
    for path,pin in before['files'].items():
        if digest(OLD/path)!=pin:
            raise ValueError(f'Prior fit file changed: {path}')
    for path in (OLD/'train.jsonl',OLD/'dev.jsonl',WORK/'v160-independent/cases.jsonl'):
        with path.open(encoding='utf-8') as f:
            if any(normalized(row['turns'][-1]) in questions or normalized(row.get('focus','')) in questions
                   for row in map(json.loads,f)):
                raise ValueError(f'New question already appears in {path}')
    fitted,provenance = {},{}
    raw_cards = {}
    for pair,items in groups.items():
        if items[0]['split'] not in SPLITS:
            continue
        fitted[pair] = []
        for row in items:
            stable_ids = {k:'v164-'+digest_text(v) for k,v in row['menu'].items()}
            new_menu = {stable_ids[k]:v for k,v in row['menu'].items()}
            fitted[pair].append(dict(row, menu=menu_for_verifier(new_menu),
                                     supporting_card_ids=[stable_ids[k] for k in row['supporting_card_ids']]))
            raw_cards.update((f'v160-proof/{k}',v) for k,v in new_menu.items())
        provenance[pair] = items[0]['family']
    new_cards = {}
    ranks, kinds = add_groups(fitted,new_cards)
    cards = read(OLD/'cards.json')
    if cards.keys()&new_cards.keys():
        raise ValueError('Expected independent evidence IDs')
    cards.update(new_cards)
    cards.update(raw_cards)
    out.mkdir(parents=True,exist_ok=False)
    write(out/'cards.json',cards)
    (out/'descriptions.json').write_bytes((OLD/'descriptions.json').read_bytes())
    by_split = {}
    for split,added in ranks.items():
        filename = split+'.jsonl'
        inherited = (OLD/filename).read_bytes()
        size = len(inherited.splitlines())
        if not inherited.endswith(b'\n'):
            inherited += b'\n'
        appended = ''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n' for r in added).encode('utf-8')
        (out/filename).write_bytes(inherited+appended)
        by_split[split] = {'from_v163':size,'added':len(added),'total':size+len(added),'tasks':dict(kinds[split]),
                           'families':len({provenance[r['scope_intent']] for r in added})}
    reserve = [r for r in data if r['split']=='dev']
    if {r['family'] for r in reserve}&set(provenance.values()):
        raise ValueError('Reserve family entered fitting')
    receipt = {'files':{name:digest(out/name) for name in before['files']},'rows':by_split,
               'source_sha256':source_pin,'inherited_v163':before['files'],'reserve_rows':len(reserve),
               'reserve_families':len({r['family'] for r in reserve}),'reserve_rows_in_training':0}
    write(out/'receipt.json',receipt)
    print(json.dumps(receipt['rows'],ensure_ascii=False))


def digest_text(text):
    from hashlib import sha256
    return sha256(text.encode('utf-8')).hexdigest()


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    build(p.parse_args().out)
