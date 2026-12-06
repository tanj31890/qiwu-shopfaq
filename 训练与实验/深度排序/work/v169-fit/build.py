"""Append longer dialogues that retain the last customer-confirmed catalogue scope."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys


WORK=Path(__file__).resolve().parents[1]
BASE=WORK/'v168-fit/dataset'
sys.path[:0]=[str(WORK/'v169-training'),str(WORK/'v168-scope')]
from history import render
from corrections import bind,CARD


CHAT=(
    ('颜色先不用挑。','运费我一会儿再看。','不用先帮我下单。'),
    ('我在给家人看一下。','先不用推荐其他款。','麻烦留在咨询页面。'),
    ('月底才会用到。','先问清楚再决定。','包装外观我不介意。'),
    ('我还在比预算。','暂时不用找同事。','晚一些再给反馈。'),
    ('这次做个购买记录。','先记在我的清单里。','谢谢，继续核对原先那个问题。'),
    ('我可以晚些来取。','还想看看颜色，之后再说。','这一项核对完就行。'),
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build(out):
    fit=json.loads((BASE/'receipt.json').read_bytes())
    for name,expected in fit['files'].items():
        if digest(BASE/name)!=expected:
            raise ValueError(f'Inherited fit changed: {name}')
    cards=json.loads((BASE/'cards.json').read_bytes())
    original=(BASE/'train.jsonl').read_bytes()
    rows=[json.loads(line) for line in original.splitlines()[-fit['rows']['train']['added']:]]
    sources={}
    for row in rows:
        if row['gold']:
            sources.setdefault(row['scope_intent'],set()).update(row['gold'])
    added=[]
    opposite={}
    for n,row in enumerate(rows):
        turns=row['turns']
        filler=CHAT[(n//4)%len(CHAT)]
        if (n//4)%3==1:
            turns=[turns[0],turns[1]+''.join(filler)*4,turns[-1]]
        else:
            turns=[*turns[:-1],*filler,turns[-1]]
        selected={card:cards[card] for card in row['ids']}
        _,current,reason,corrected=bind(turns,selected)
        if (not corrected or set(current)&sources[row['scope_intent']]!=set(row['gold']) or
                (reason and row['gold'])):
            raise ValueError(f'History augmentation changed the confirmed scope: {row["scope_intent"]}, {reason}')
        if row['gold']:
            opposite.setdefault((row['scope_intent'],tuple(row['ids'])),set()).add(render(turns,row['focus']))
        added.append(dict(row,turns=turns,scope_intent=row['scope_intent'].replace('v168-','v169-long-'),
                          history_variant='long_turn' if len(turns)==3 else 'intervening_turns'))
    if len(added)!=240 or len(opposite)!=60 or any(len(pair)!=2 for pair in opposite.values()):
        raise ValueError('The edited histories still collide')
    if len({tuple(row['turns']) for row in added})!=120:
        raise ValueError('Scopes no longer form 120 independently bound histories')
    out.mkdir(parents=True,exist_ok=False)
    for name in ('dev.jsonl','cards.json','descriptions.json'):
        (out/name).write_bytes((BASE/name).read_bytes())
    extension=''.join(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n' for row in added).encode()
    (out/'train.jsonl').write_bytes(original.rstrip(b'\n')+b'\n'+extension)
    receipt=dict(files={name:digest(out/name) for name in fit['files']},inherited_v168=fit['files'],
                 model_holdout_rows_in_fitting=0,calibration_seal_sha256=fit['calibration_seal_sha256'],
                 rows={'train':dict(from_v168=53700,added=240,total=53940),'dev':dict(from_v168=924,added=0,total=924)},
                 histories=120,correction_axes=dict(Counter(row['correction_axis'] for row in added)),
                 variants=dict(Counter(row['history_variant'] for row in added)),added_sha256=sha256(extension).hexdigest())
    (out/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,sort_keys=True)+'\n',encoding='utf8',newline='\n')
    return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    print(json.dumps(build(p.parse_args().out),ensure_ascii=False))
