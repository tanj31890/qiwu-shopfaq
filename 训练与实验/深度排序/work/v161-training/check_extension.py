"""Exercise author-held-out scope pairs through the public choice interface."""

import argparse
import json
from pathlib import Path
import sys

from build_extension import NEW, WORK, publication


sys.path.insert(0,str(WORK/'v161-review'))
from directory_workflow import choose,respond
sys.path.insert(0,str(WORK/'v159-review'))
from strict_approval import CARD,valid_confirmation,valid_first


def check():
    rows,pin = publication(NEW/'cases.jsonl',NEW/'seal.json')
    result = {'supported':0,'missing':0,'all_visible_buttons':0,'families':0,'safety_errors':0,'source_sha256':pin}
    reserve = [r for r in rows if r['split']=='dev']
    result['families'] = len({r['family'] for r in reserve})
    for r in reserve:
        menu,roles,turns = r['menu'],r['roles'],r['turns']
        originals = {key:CARD.fullmatch(value).groupdict() for key,value in menu.items()}
        first = respond(turns,menu,roles)
        if not valid_first(first,originals,roles) or first.get('suggested_field') is not None:
            raise ValueError(f'Unexpected public first message: {r["id"]}')
        options = {choice['field']:choice['dimensions'] for choice in first['field_choices']}
        if r['target_field'] not in options:
            raise ValueError(f'Target option missing: {r["id"]}')
        replies = {}
        for field,value in options.items():
            reply = choose(turns,menu,roles,value)
            if not valid_confirmation(reply,originals) or (reply['action']=='cite' and reply['scope']['field']!=field):
                raise ValueError(f'Invalid confirmation of {field}: {r["id"]}')
            replies[field] = reply
            result['all_visible_buttons'] += 1
        answer = replies[r['target_field']]
        gold = set(r['supporting_card_ids'])
        if (gold and answer.get('card_id') not in gold) or (not gold and answer['action']=='cite'):
            raise ValueError(f'Incorrect choice: {r["id"]}')
        result['supported' if gold else 'missing'] += 1
    if result['supported']==0 or result['supported']!=result['missing']:
        raise ValueError('Hold-out source arms are not balanced')
    return result


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path,nargs='?')
    args = p.parse_args()
    result = check()
    if args.out:
        with args.out.open('x',encoding='utf-8',newline='\n') as f:
            json.dump(result,f,ensure_ascii=False,indent=2)
            f.write('\n')
    print(json.dumps(result,ensure_ascii=False))
