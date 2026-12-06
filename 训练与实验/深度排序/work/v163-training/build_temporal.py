"""Add paired stale-versus-current evidence examples from previously fitted families."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import unicodedata


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
V161 = WORK/'v161-training'
_saved_path = sys.path[:]
try:
    sys.path.insert(0,str(V161))
    from build_extension import CARD,menu_for_verifier,publication
    from build import SPLITS,digest,read,write
    from current_request import ACCOUNT,confirm
finally:
    sys.path[:] = _saved_path


def key(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())


def card(spec):
    return ('模拟资料｜{source}｜型号 {sku}｜修订 {revision}｜适用工况：{condition}。'
            '{field}：{value}。').format(**spec)


def synthetic(row, axis):
    original_id, = row['supporting_card_ids']
    old = CARD.fullmatch(row['menu'][original_id]).groupdict()
    neighbour = next(f for f in row['fields'] if f!=old['field'])
    nearby = next(p.groupdict() for text in row['menu'].values()
                  if (p:=CARD.fullmatch(text)) and p['field']==neighbour and
                  all(p[k]==old[k] for k in ('source','sku','revision','condition')))
    if axis=='source':
        new_value = f'{old["sku"]}勘误页'
        wrong_value = f'{old["sku"]}代理预览页'
        latest = f'原资料先放一边。现在改用《{new_value}》。{row["turns"][-1]}'
    else:
        number = int(re.fullmatch(r'R(\d+)',old['revision'],re.IGNORECASE)[1])+100
        new_value,wrong_value = f'R{number}',f'R{number+1}'
        latest = (f'型号更正为 {old["sku"]}，{new_value}，工况是{old["condition"]}，'
                  f'只看《{old["source"]}》。{row["turns"][-1]}')
    turns = [*row['turns'][:-1],latest]
    old_menu = card(old)
    selected = card(dict(old,**{axis:new_value}))
    negative = card(dict(old,**{axis:wrong_value}))
    rival = card(dict(nearby,**{axis:new_value}))
    rows = []
    for arm,target in (('positive',selected),('missing',negative)):
        base=f'v163-temporal/{axis}/{row["pair_id"]}'
        texts = {'previous':old_menu,'target-'+arm:target,'related':rival}
        ids = {key:f'{base}/{key}' for key in texts}
        menu = {ids[k]:v for k,v in texts.items()}
        expected = ids['target-positive'] if arm=='positive' else None
        reply = confirm(turns,menu_for_verifier(menu),old['field'])
        if (reply.get('card_id') if reply['action']=='cite' else None)!=expected:
            raise ValueError(f'Temporal model row does not match the independent resolver: {base}/{arm}: {reply}')
        group = {'turns':turns,'focus':f'顾客已选择规格字段“{old["field"]}”。查找当前适用原件。'+latest,
                 'ids':sorted(menu),'gold':[expected] if expected else [],'scenario':'v160_scope_proof',
                 'scope_family':row['family'],'scope_intent':base,'source_pair':row['pair_id'],
                 'temporal_axis':axis,'temporal_arm':arm}
        rows.append((group,menu))
    return rows


def generate(records):
    splits, cards, counters = defaultdict(list),{},defaultdict(Counter)
    for r in records:
        if r['split'] not in SPLITS or not r['supporting_card_ids']:
            continue
        split = SPLITS[r['split']]
        for axis in ('source','revision'):
            if axis=='revision' and ACCOUNT.search('\n'.join(r['turns'])):
                continue
            for group,menu in synthetic(r,axis):
                for name, body in menu.items():
                    if cards.setdefault(name,body)!=body:
                        raise ValueError(f'Generated evidence ID collision: {name}')
                splits[split].append(group)
                counters[split][axis+'_'+group['temporal_arm']] += 1
    return splits,cards,counters


def build(out):
    origin = WORK/'v161-data'
    source, source_pin = publication(origin/'cases.jsonl',origin/'seal.json')
    previous = V161/'dataset'
    prior = read(previous/'receipt.json')
    if prior['source_sha256']!=source_pin:
        raise ValueError('Seed publication differs from the previous release')
    for name,pin in prior['files'].items():
        if digest(previous/name)!=pin:
            raise ValueError(f'Prior v161 ranker input changed: {name}')
    rows,new_cards,counts = generate(source)
    cards = read(previous/'cards.json')
    if cards.keys()&new_cards.keys():
        raise ValueError('New evidence reuses an inherited ID')
    cards.update(new_cards)
    fitted = set()
    data = {}
    for split in ('train','dev'):
        raw = (previous/(split+'.jsonl')).read_bytes()
        old = raw.splitlines()
        inherited = prior['rows'][split]
        if len(old)!=inherited['from_v160']+inherited['added']:
            raise ValueError(f'Prior group count differs: {split}')
        if not raw.endswith(b'\n'):
            raw += b'\n'
        seeds = {g['scope_family'] for g in rows[split]}
        if fitted&seeds or any(r['split']=='dev' and r['family'] in seeds for r in source):
            raise ValueError('Temporal evidence crossed the fitted or evaluation family boundary')
        fitted.update(seeds)
        questions = {key(json.loads(line)['turns'][-1]) for line in old}
        if any(key(g['turns'][-1]) in questions for g in rows[split]):
            raise ValueError(f'Temporal group repeats inherited final dialogue: {split}')
        extra = ''.join(json.dumps(g,ensure_ascii=False,sort_keys=True)+'\n' for g in rows[split]).encode('utf-8')
        data[split] = (raw+extra,{'from_v161':len(old),'added':len(rows[split]),'families':len(seeds),'by_contrast':dict(counts[split])})
    if any(not tally['added'] for _,tally in data.values()):
        raise ValueError('No temporal examples for one of the splits')
    out.mkdir(parents=True,exist_ok=False)
    write(out/'cards.json',cards)
    (out/'descriptions.json').write_bytes((previous/'descriptions.json').read_bytes())
    for split,(blob,_) in data.items():
        (out/(split+'.jsonl')).write_bytes(blob)
    receipt = {'files':{name:digest(out/name) for name in prior['files']},
               'rows':{split:tally for split,(_,tally) in data.items()},'source_sha256':source_pin,
               'inherited_v161':prior['files'],'heldout_rows_in_training':0}
    write(out/'receipt.json',receipt)
    print(json.dumps(receipt['rows'],ensure_ascii=False))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    build(p.parse_args().out)
