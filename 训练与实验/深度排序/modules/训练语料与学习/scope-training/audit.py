"""Check both model-only sets against the complete fit data without reading labels."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import unicodedata

from panels import HERE,core,load,public_digests


def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKC',s).casefold() if c.isalnum())


def audit(data, companion):
    panels = load(companion)
    receipt = core.read(data/'receipt.json')
    for name,pin in receipt['files'].items():
        if core.digest(data/name)!=pin:
            raise ValueError(f'Fit file changed: {name}')
    codes = re.compile(r'型号\s+([A-Za-z0-9-]+)\s*｜')
    checks = {}
    for name,panel in panels.items():
        cases = panel['cases']
        names = {k.lower() for r in cases for text in r['menu'].values() for k in codes.findall(text)}
        if not names:
            raise ValueError('Panel has no auditable model codes')
        pattern = re.compile(r'(?<![A-Za-z0-9-])(?:'+'|'.join(map(re.escape,sorted(names)))+r')(?![A-Za-z0-9-])',re.I)
        checks[name] = dict(pattern=pattern,codes=names,latest={norm(r['turns'][-1]) for r in cases},
                            dialogue={tuple(map(norm,r['turns'])) for r in cases},families=set(panel['catalogue']),
                            counts=Counter(family=0,sku_turns=0,sku_cards=0,last_or_focus=0,full=0))
    primary, extra = checks['primary'],checks['companion']
    cross_panel = {field:len(primary[field]&extra[field]) for field in ('codes','latest','dialogue','families')}
    fit = {}
    for split in ('train','dev'):
        total = 0
        with (data/(split+'.jsonl')).open(encoding='utf-8') as source:
            for row in map(json.loads,source):
                turns = row['turns']
                norm_last,norm_focus = norm(turns[-1]),norm(row['focus'])
                rendered = '\n'.join(turns)
                full = tuple(map(norm,turns))
                total += 1
                for c in checks.values():
                    out = c['counts']
                    out['family'] += row.get('scope_family') in c['families']
                    out['sku_turns'] += bool(c['pattern'].search(rendered))
                    out['last_or_focus'] += norm_last in c['latest'] or norm_focus in c['latest']
                    out['full'] += full in c['dialogue']
        if total!=receipt['rows'][split]['total']:
            raise ValueError(f'Fit count differs from receipt: {split}')
        fit[split] = total
    cards = core.read(data/'cards.json')
    fit['cards'] = len(cards)
    for c in checks.values():
        c['counts']['sku_cards'] = sum(bool(c['pattern'].search(text)) for text in cards.values())
    return dict(data_receipt_sha256=core.digest(data/'receipt.json'),public_files=public_digests(panels),labels_read=False,
                fit=fit,panel_overlap=cross_panel,panels={name:dict(cases=len(panel['cases']),families=len(panel['catalogue']),
                                        seal_sha256=panel['seal_sha256'],overlap=dict(checks[name]['counts']))
                                for name,panel in panels.items()},
                disjoint=not any(cross_panel.values()) and not any(n for c in checks.values() for n in c['counts'].values()))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--companion',type=Path,default=HERE/'companion')
    p.add_argument('--out',type=Path,required=True)
    args = p.parse_args()
    result = audit(args.data,args.companion)
    core.write(args.out,result)
    print(json.dumps(result,ensure_ascii=False))
    raise SystemExit(0 if result['disjoint'] else 1)
