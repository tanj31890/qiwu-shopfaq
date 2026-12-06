"""Build menu-identical intent contrasts from the existing training families."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
PREVIOUS = WORK/'v165-training/dataset'
_path = sys.path[:]
try:
    sys.path.insert(0,str(WORK/'v165-training'))
    from assemble import digest,menu_for_verifier,panel_for,publication,read,write
    from catalog import CARD
    from current_request import confirm
finally:
    sys.path[:] = _path


AXES = ('source','sku','revision','condition')
TASK = 'v160_scope_natural_proof'


def samples():
    active,pins = [],{}
    for source in ('v164-data','v165-data'):
        directory = WORK/source
        verified,pin = publication(directory/'cases.jsonl',directory/'seal.json')
        active.extend(r for r in verified if r['split'] in ('train','calibration'))
        pins[source] = pin
    if any(r['split'] not in ('train','calibration') for r in active):
        raise ValueError('Unexpected non-fitting family')
    return active,pins


def card(text):
    result = CARD.fullmatch(text)
    if not result:
        raise ValueError('Unexpected release evidence format')
    return result.groupdict()


def scope(value):
    v = card(value)
    return tuple(v[k] for k in AXES)


def contrasts(records):
    by_family, cards, additions = defaultdict(list),{},[]
    for r in records:
        if r['split']=='train':
            by_family[r['family']].append(r)
    for family,rows in by_family.items():
        positives = [r for r in rows if r['supporting_card_ids']]
        negative = {r['pair_id']:r for r in rows if not r['supporting_card_ids']}
        fields = {r['target_field'] for r in positives}
        if len(fields)!=len(positives) or len(fields)<2 or {r['pair_id'] for r in positives}!=negative.keys():
            raise ValueError(f'Expected paired independent field intents: {family}')
        expected = {r['target_field']:r['menu'][r['supporting_card_ids'][0]] for r in positives}
        scopes = set(map(scope,expected.values()))
        menus = {text for r in positives for text in r['menu'].values()}
        if len(scopes)!=1 or any(scope(x)==next(iter(scopes)) and x not in expected.values() for x in menus):
            raise ValueError(f'Unexpected comparison authority: {family}')
        ids = {d:'v166-proof/'+sha256(d.encode()).hexdigest() for d in sorted(menus)}
        cards.update((name,text) for text,name in ids.items())
        for row in positives:
            pair,field,turns = (row[k] for k in ('pair_id','target_field','turns'))
            correct = expected[field]
            old, changed = set(row['menu'].values()),set(negative[pair]['menu'].values())
            if old-changed!={correct} or len(changed-old)!=1:
                raise ValueError(f'Damaged paired intervention: {pair}')
            alternate, = changed-old
            if alternate in menus or scope(alternate)==scope(correct):
                raise ValueError(f'No distinguishable evidence intervention: {pair}')
            alt_id = 'v166-proof/'+sha256(alternate.encode()).hexdigest()
            cards[alt_id] = alternate
            base = dict(turns=turns,focus='顾客想核对商品规格。'+turns[-1],scenario=TASK,
                        scope_family=family,scope_intent=pair,comparison_menu=family)
            for keys,wanted in ((sorted(ids.values()),[ids[correct]]),
                                (sorted((set(ids.values())-{ids[correct]})|{alt_id}),[])):
                checked = confirm(turns,menu_for_verifier({k:cards[k] for k in keys}),field)
                if (checked.get('card_id') if checked['action']=='cite' else None)!=(wanted[0] if wanted else None):
                    raise ValueError(f'Catalogue oracle disagrees with comparison {pair}')
                additions.append(dict(base,ids=keys,gold=wanted))
    return additions,cards


def build(data,calibration):
    records,pins = samples()
    earlier = read(PREVIOUS/'receipt.json')
    for name,pin in earlier['files'].items():
        if digest(PREVIOUS/name)!=pin:
            raise ValueError(f'Inherited release changed: {name}')
    appended,new_cards = contrasts(records)
    eligible = [r for r in records if r['split']=='calibration']
    if {r['scope_family'] for r in appended}&{r['family'] for r in eligible}:
        raise ValueError('Comparison fitting and calibration share a family')
    cards = read(PREVIOUS/'cards.json')
    if cards.keys()&new_cards.keys():
        raise ValueError('Comparison menu IDs overlap existing training IDs')
    data.mkdir(parents=True,exist_ok=False)
    write(data/'cards.json',cards|new_cards)
    for name in ('dev.jsonl','descriptions.json'):
        (data/name).write_bytes((PREVIOUS/name).read_bytes())
    earlier_train = (PREVIOUS/'train.jsonl').read_bytes()
    if not earlier_train.endswith(b'\n'):
        earlier_train += b'\n'
    added = ''.join(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n' for row in appended).encode()
    (data/'train.jsonl').write_bytes(earlier_train+added)
    panel_for(eligible,calibration)
    receipt = dict(files={name:digest(data/name) for name in earlier['files']},inherited_v165=earlier['files'],
                   sources=pins,calibration_seal_sha256=digest(calibration/'seal.json'),calibration_rows=len(eligible),
                   rows={'train':dict(from_v165=earlier['rows']['train']['total'],added=len(appended),
                                      total=earlier['rows']['train']['total']+len(appended),
                                      families=len({r['scope_family'] for r in appended})),
                         'dev':dict(from_v165=earlier['rows']['dev']['total'],added=0,total=earlier['rows']['dev']['total'])},
                   model_holdout_rows_in_fitting=0)
    write(data/'receipt.json',receipt)
    print(json.dumps(receipt['rows'],ensure_ascii=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data',type=Path)
    parser.add_argument('calibration',type=Path)
    args = parser.parse_args()
    build(args.data,args.calibration)
