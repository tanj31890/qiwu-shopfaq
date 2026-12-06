"""Verify model-only test isolation using public input files and no labels."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import unicodedata

from postflight import PANEL,checked_panel,previous


SKU = re.compile(r'(?<![A-Za-z0-9-])型号\s+([A-Za-z0-9-]+)\s*｜')


def norm(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())


def check(dataset, panel):
    pin = checked_panel(panel)
    cases,_,files = previous.load_panel(panel)
    families = {r['family'] for r in cases}
    categories = {r['category'] for r in cases}
    sku = {s.casefold() for r in cases for card in r['menu'].values() for s in SKU.findall(card)}
    latest = {norm(r['turns'][-1]) for r in cases}
    conversations = {tuple(map(norm,r['turns'])) for r in cases}
    if not sku or not latest or '' in latest:
        raise ValueError('Missing public product codes or questions')
    if len(families)<24:
        raise ValueError('Model-only panel needs at least 24 independent product families')
    sku_pattern = re.compile(r'(?<![A-Za-z0-9-])(?:'+'|'.join(map(re.escape,sorted(sku)))+r')(?![A-Za-z0-9-])',re.IGNORECASE)
    manifest = previous.read(dataset/'receipt.json')
    stats = Counter()
    for filename, stamp in manifest['files'].items():
        if previous.digest(dataset/filename)!=stamp:
            raise ValueError(f'Training publication differs from its receipt: {filename}')
    for split in ('train','dev'):
        with (dataset/(split+'.jsonl')).open(encoding='utf-8') as f:
            for line in f:
                sample = json.loads(line)
                turns = sample['turns']
                stats[split+'_checked'] += 1
                stats['family_overlap'] += sample.get('scope_family') in families
                stats['terminal_overlap'] += norm(turns[-1]) in latest or norm(sample['focus']) in latest
                stats['dialogue_overlap'] += tuple(map(norm,turns)) in conversations
                stats['named_product_overlap_in_turns'] += bool(sku_pattern.search('\n'.join(turns)))
    cards = previous.read(dataset/'cards.json')
    stats['named_product_overlap_in_evidence'] = sum(bool(sku_pattern.search(text)) for text in cards.values())
    stats['training_cards_checked'] = len(cards)
    overlap = any(value for key,value in stats.items() if 'overlap' in key)
    return {'panel_seal_sha256':pin,'data_receipt_sha256':previous.digest(dataset/'receipt.json'),
            'case_count':len(cases),'families':len(families),'categories':len(categories),
            'public_pins':files,'model_panel_labels_read':False,
            'fit_and_model_panel_disjoint':not overlap,'counts':dict(sorted(stats.items()))}


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--panel',type=Path,default=PANEL)
    p.add_argument('--out',type=Path,required=True)
    args = p.parse_args()
    result = check(args.data,args.panel)
    previous.write(args.out,result)
    print(json.dumps(result,ensure_ascii=False))
    raise SystemExit(0 if result['fit_and_model_panel_disjoint'] else 1)
