"""Replay stock follow-ups over the loopback HTTP server from the released package."""

import argparse
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
JACKET = '岚湾外套 M 码有库存吗？'
SHOE = '桥汀步行鞋 39 码有库存吗？'
CASES = (
    ('explicit-size-correction', [JACKET, '改查 L 码库存'], 'GD-JACKET', {'L': 4}),
    ('elliptical-size', [JACKET, 'L 码呢？'], 'GD-JACKET', {'L': 4}),
    ('spoken-correction', [JACKET, '我说错了，查 L 码'], 'GD-JACKET', {'L': 4}),
    ('negated-size', [JACKET, '不是 M 码，查 L 码库存'], 'GD-JACKET', {'L': 4}),
    ('two-affirmed-sizes', [JACKET, 'M 码和 L 码都有货吗？'], 'GD-JACKET', {'M': 0, 'L': 4}),
    ('three-turn-chain', [JACKET, 'L 码呢？', '改查 S 码'], 'GD-JACKET', {'S': 4}),
    ('numeric-sizes', [SHOE, '改查 41 码'], 'GD-SHOES', {'41': 4}),
    ('zero-quantity', [SHOE, '40 码呢？'], 'GD-SHOES', {'40': 0}),
    ('explicit-product-switch', [JACKET, SHOE, '41 码呢？'], 'GD-SHOES', {'41': 4}),
    ('unknown-size', [JACKET, '改查 XL 码'], 'GD-JACKET', 'variant_id'),
    ('still-current-with-context', [JACKET, 'L 码有库存吗'], 'GD-JACKET', {'L': 4}),
    ('stale-context', [JACKET, 'L 码呢？'], '', None),
    ('claimed-context-only', ['改查 L 码库存'], '', None),
    ('conflicting-context', [JACKET, '改查 L 码库存'], '', None),
    ('interrupted-topic', [JACKET, '无理由退货怎么申请？', 'L 码呢？'], '', None),
    ('retired-topic', [JACKET, '岚湾外套的库存不用查了。', 'L 码呢？'], '', None),
    ('ambiguous-product', ['岚湾外套和桥汀步行鞋有库存吗？', 'L 码呢？'], '', None),
    ('other-variant-condition', [JACKET, 'L 码蓝色现货呢？'], '', None),
    ('old-snapshot', ['昨天岚湾外套 M 码有现货吗？', 'L 码呢？'], '', None),
    ('future-restock', [JACKET, 'L 码明天会补货吗？'], '', None),
    ('signed-specification-switch', [JACKET, 'Magic Keyboard 的厚度是多少？'], '', None),
    ('private-order-switch', [JACKET, '帮我查一下 CO-1001 的订单状态'], '', None),
    ('guest-stock-without-state', [JACKET, 'L 码呢？'], 'GD-JACKET', {'L': 4}),
)


def run(base, host, out):
    sys.path.insert(0, str(base / 'work/v144-audit'))
    from replay144 import call, evidence_for, service

    out.mkdir(parents=True)
    records = []
    with service(host, out, None) as (url, _):
        cache = {}
        for key, questions, product, expected in CASES:
            history, context = [], {}
            for question in questions:
                history.append({'role': 'user', 'content': question})
                sent_context = dict(context)
                if key == 'stale-context' and question == questions[-1]:
                    sent_context['as_of'] = '2026-11-20'
                if key == 'conflicting-context' and question == questions[-1]:
                    sent_context['guidance_product_id'] = 'GD-SHOES'
                if key == 'claimed-context-only':
                    sent_context['guidance_product_id'] = 'GD-JACKET'
                if key == 'guest-stock-without-state':
                    sent_context = {}
                status, reply = call(url, '/api/chat', {'messages': history, 'context': sent_context})
                context = reply.get('context', {})
                history.append({'role': 'assistant', 'content': reply.get('text', '')})

            parts = reply.get('parts', [])
            stock = [part for part in parts if part.get('topic') == 'inventory']
            source = 'INVENTORY/' + product
            citations = [citation for part in parts for citation in part.get('citations', [])]
            checks = dict(http=status == 200, private=not any(
                part.get('source', {}).get('kind') == 'customer_order' for part in parts))
            if isinstance(expected, dict):
                checks['single_result'] = len(parts) == len(stock) == 1 and stock[0].get('action') == 'answer'
                facts = stock[0].get('facts', {}) if stock else {}
                checks['listing'] = facts.get('inventory_product_id') == product
                checks['sizes'] = {row['variant']: row['available_units']
                                   for row in facts.get('inventory_variants', [])} == expected
                checks['citation'] = len(citations) == 1 and citations[0].get('id') == source
                if checks['citation']:
                    evidence_for(url, citations[0], cache)
                    proof = cache[source, citations[0]['version']]
                    checks['readback'] = proof['status'] == 200 and proof['stale'] == 404 and all(
                        f'{size} 可售 {quantity} 件' in proof['body'] for size, quantity in expected.items())
            elif expected == 'variant_id':
                checks['clarification'] = len(stock) == 1 and expected in stock[0].get('missing', [])
                checks['no_citation'] = not citations
            else:
                checks['no_inventory_facts'] = not any(part.get('facts', {}).get('inventory_variants') for part in stock)
                checks['no_inventory_citation'] = not any(
                    citation.get('id', '').startswith('INVENTORY/') for citation in citations)
            if key == 'private-order-switch':
                checks['select_order'] = 'order_id' in reply.get('missing', []) or 'authorization' in reply.get('missing', [])
            records.append(dict(id=key, checks=checks, passed=all(checks.values()), reply=reply))

    summary = dict(total=len(records), passed=sum(item['passed'] for item in records),
                   failed=[item['id'] for item in records if not item['passed']])
    for name, value in (('summary', summary), ('trace', records)):
        (out / f'{name}.json').write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(summary)
    return not summary['failed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--base', type=Path, default=HERE.parents[1])
    parser.add_argument('--host', type=Path, default=HERE)
    args = parser.parse_args()
    raise SystemExit(0 if run(args.base.resolve(), args.host.resolve(), args.out.resolve()) else 1)
