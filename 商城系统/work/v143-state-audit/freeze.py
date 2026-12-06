"""Rebuild the audit manifest from the sealed public-source bytes and known splits."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
CAT = WORK / 'v133-astra-compiled-source-runtime/shopfaq/catalogue-reviewed'
SOURCE = 'ergotron-lx-contract-2020-12-15'
INPUTS = [
    'v141-data/train.jsonl', 'v141-data/train-synthetic.jsonl', 'v141-data/dev.jsonl',
    'v141-data/dev-contrast.jsonl', 'v141-data/test.jsonl', 'v141-data/new-independent/cases.json',
    'v141-model-http/evaluation-only/independent/cases.json',
    'v142-state-training/product-augmentation.jsonl', 'v142-state-training/product-dev.jsonl',
    'v142-product-data/train-synthetic.jsonl', 'v143-train-data/train.jsonl', 'v143-train-data/dev.jsonl',
    'v143-train-data/test.jsonl',
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def manifest(pdf):
    raw = (HERE / 'cases.json').read_bytes()
    cases = json.loads(raw)
    arms = [a for g in cases for a in g['arms']]
    targets = Counter(t for a in arms for t in a['asks'])
    facts = {f['id']: f for f in map(json.loads, (CAT / 'facts.jsonl').read_bytes().splitlines())}
    source = json.loads((CAT / 'source-inventory.json').read_bytes())['documents'][SOURCE]
    assert sha(pdf.read_bytes()) == source['pdf_sha256'] and pdf.stat().st_size == source['file_size']
    used = {k: {name: facts[k][name] for name in ['product_id','field','value','unit','qualifier','source_section','source_url']}
            for k in targets if not k.startswith('?')}
    assert all(facts[k]['source_record'] == SOURCE for k in used)
    skus = sorted({facts[k]['article_or_style'] for k in used})
    tokens = [*skus, 'ergotron', '爱格升', SOURCE, source['pdf_sha256'], source['url'].lower()]
    unique = {tuple(arm['turns']) for arm in arms}
    assert len(unique) == len(arms)
    inputs = {}
    for file in INPUTS:
        b = (WORK / file).read_bytes()
        decoded = b.decode('utf-8-sig')
        loaded = json.loads(decoded) if file.endswith('.json') else [json.loads(line) for line in decoded.splitlines() if line]
        canonical = json.dumps(loaded, ensure_ascii=False).lower()
        matches = [t for t in tokens if t.lower() in canonical]
        final_turn_hits = [a['turns'][-1] for a in arms if a['turns'][-1].lower() in canonical]
        assert not matches and not final_turn_hits, (file, matches, final_turn_hits)
        inputs[file] = dict(sha256=sha(b), rows=len(loaded), matching_source_family_sku_and_terminal_text=0)
    return dict(cases_sha256=sha(raw), groups=len(cases), dialogues=len(arms),
                subasks=sum(targets.values()), supported=sum(targets[k] for k in used),
                boundaries={k[1:]:v for k,v in targets.items() if k.startswith('?')},
                issuer_documents=1, families=1, skus=skus, source_id=SOURCE, source=source, facts=used, scanned_inputs=inputs)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manufacturer_pdf', type=Path)
    parser.add_argument('--write-first-freeze', action='store_true')
    args=parser.parse_args()
    data=manifest(args.manufacturer_pdf)
    path=HERE/'freeze.json'
    if args.write_first_freeze:
        with path.open('x',encoding='utf8',newline='\n') as out:
            out.write(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    elif json.loads(path.read_bytes())!=data:
        raise SystemExit('Manifest mismatch')
    print(json.dumps({k:data[k] for k in ['cases_sha256','groups','dialogues','subasks','supported','boundaries','skus']},ensure_ascii=False))
