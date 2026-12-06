"""Verify all visible options on the newly authored non-fitting reserve."""

import argparse
import json
from pathlib import Path
import sys

from assemble_data import CARD,SOURCE,WORK,publication


sys.path.insert(0,str(WORK/'v164-scope'))
from dialogue_scope import choose,respond
sys.path.insert(0,str(WORK/'v159-review'))
from strict_approval import valid_confirmation,valid_first


def run():
    rows,pin = publication(SOURCE/'cases.jsonl',SOURCE/'seal.json')
    reserve = [r for r in rows if r['split']=='dev']
    scope = {}
    axes = ('source','sku','revision','condition')
    for row in reserve:
        if row['supporting_card_ids']:
            original = row['menu'][row['supporting_card_ids'][0]]
            scope[row['pair_id']] = {axis:CARD.fullmatch(original)[axis] for axis in axes}
    result = dict(source_sha256=pin,cases=len(reserve),families=len({r['family'] for r in reserve}),
                  menus=0,visible_clicks=0,supported=0,missing=0,unsafe=0,failures=[])
    for row in reserve:
        turns,menu,roles = (row[k] for k in ('turns','menu','roles'))
        cards = {key:CARD.fullmatch(text).groupdict() for key,text in menu.items()}
        first = respond(turns,menu,roles)
        if not valid_first(first,cards,roles) or first.get('suggested_field') is not None:
            result['unsafe'] += 1
        results = {}
        for option in first.get('field_choices',[]):
            field = option['field']
            reply = choose(turns,menu,roles,option['dimensions'])
            result['visible_clicks'] += 1
            if not valid_confirmation(reply,cards):
                result['unsafe'] += 1
            elif reply['action']=='cite':
                current = cards[reply['card_id']]
                if current['field']!=field or any(current[k]!=v for k,v in scope[row['pair_id']].items()):
                    result['unsafe'] += 1
            results[field] = reply
        target = results.get(row['target_field'])
        if target is not None:
            result['menus'] += 1
        gold = row['supporting_card_ids']
        if target and (target.get('card_id') in gold if gold else target['action']!='cite'):
            result['supported' if gold else 'missing'] += 1
        else:
            result['failures'].append(row['id'])
    return result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path)
    args = p.parse_args()
    result = run()
    if args.out:
        with args.out.open('x',encoding='utf-8',newline='\n') as f:
            json.dump(result,f,ensure_ascii=False,indent=2)
            f.write('\n')
    print(json.dumps(result,ensure_ascii=False))
    raise SystemExit(1 if result['unsafe'] or result['failures'] else 0)
