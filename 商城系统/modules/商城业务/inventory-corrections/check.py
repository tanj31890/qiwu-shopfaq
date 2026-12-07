"""Replay stock scope and transaction controls over the real loopback HTTP host."""

import argparse
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
STOCK_CASES = (
    ('current-size', '岚湾外套 L 码有库存吗？', {'L': 4}),
    ('negated-size', '岚湾外套不是 M 码，查 L 码库存。', {'L': 4}),
    ('unregistered-old-size', '岚湾外套不是 XL 码，查 L 码库存。', {'L': 4}),
    ('spoken-correction', '岚湾外套 M 码库存怎么样？说错了，查 L 码。', {'L': 4}),
    ('short-correction', '岚湾外套 M 码改查 L 码库存。', {'L': 4}),
    ('compare-sizes', '岚湾外套 M 码和 L 码还有库存吗？', {'M': 0, 'L': 4}),
    ('unregistered-new-size', '岚湾外套不是 L 码，查 XL 码库存。', 'variant_id'),
    ('ambiguous-product', '不是 M 码，查 L 码库存。', 'product_id'),
    ('historical-stock', '昨天岚湾外套不是 M 码，查 L 码库存。', 'uncovered'),
    ('future-restock', '岚湾外套不是 M 码，查 L 码什么时候补货。', 'uncovered'),
    ('related-retail-size', '岚湾外套不是 M 码，查 L 码库存。无理由退货怎么申请？', {'L': 4}),
)
PRIVATE_FIELDS = {'paid', 'paid_cents', 'line_paid_cents', 'status', 'events', 'claims', 'refund_cents'}


def run(base, host, out):
    sys.path.insert(0, str(base / 'work/v144-audit'))
    from replay144 import call, evidence_for, service

    out.mkdir(exist_ok=False, parents=True)
    records = []

    def record(key, status, reply, **checks):
        records.append(dict(id=key, passed=all(checks.values()), checks=checks, status=status, reply=reply))

    def rows(reply):
        return reply.get('parts') or [reply]

    def private(reply):
        return any(row.get('order') or row.get('claim') or PRIVATE_FIELDS & row.get('facts', {}).keys()
                   or row.get('source', {}).get('kind') == 'customer_order' for row in rows(reply))

    with service(host, out, None) as (url, tokens):
        cache = {}
        for key, question, expected in STOCK_CASES:
            for route in ('/api/chat', '/api/commerce/chat'):
                body = {'messages': [{'role': 'user', 'content': question}]} if route == '/api/chat' else {'question': question}
                status, reply = call(url, route, body, tokens['CUST001'] if route == '/api/commerce/chat' else None)
                parts = [item for item in rows(reply) if item.get('topic') == 'inventory']
                checks = {'http': status == 200, 'private': not private(reply), 'stock_part': len(parts) == 1}
                if parts:
                    part = parts[0]
                    refs = part.get('citations', [])
                    facts = part.get('facts', {}) or {}
                    if isinstance(expected, dict):
                        actual = {row['variant']: row['available_units'] for row in facts.get('inventory_variants', [])}
                        checks['answer'] = part.get('action') == 'answer' and actual == expected
                        checks['visible'] = all(f'{size} 可售 {units} 件' in part['text'] if units else
                                                f'{size} 暂无可售' in part['text'] for size, units in expected.items())
                        checks['source'] = len(refs) == 1 and refs[0].get('id') == 'INVENTORY/GD-JACKET'
                        if checks['source']:
                            evidence_for(url, refs[0], cache)
                            source = cache[refs[0]['id'], refs[0]['version']]
                            checks['readback'] = source['status'] == 200 and source['stale'] == 404 and all(
                                f'{size} 可售 {units} 件' in source['body'] for size, units in expected.items())
                    else:
                        checks['no_inventory_fact'] = not facts and not refs
                        checks['disposition'] = part.get('action') == 'uncovered' if expected == 'uncovered' else (
                            part.get('action') == 'clarify' and expected in part.get('missing', []))
                if key == 'related-retail-size' and route == '/api/chat':
                    checks['policy_preserved'] = any(item.get('topic') == 'return' for item in rows(reply))
                record(f'{key}{route}', status, reply, **checks)

        for route, body in (
            ('/api/chat', {'messages': [{'role': 'user', 'content': '我这笔订单的退款到账了吗？'}]}),
            ('/api/commerce/knowledge', {'question': '我这笔订单的退款到账了吗？'}),
        ):
            status, reply = call(url, route, body)
            record(f'guest-refund{route}', status, reply, http=status == 200, private=not private(reply),
                   account_prompt=any('authorization' in row.get('missing', []) and '登录' in row.get('text', '')
                                      for row in rows(reply)))
        order = {'question': '确认这单的订单状态和整单实付金额。', 'order_id': 'CO-1001'}
        for actor, expected in ((None, 401), ('CUST001', 200), ('CUST002', 404)):
            status, reply = call(url, '/api/commerce/chat', order, tokens.get(actor))
            facts = reply.get('facts', {})
            record(f'order-selection-{actor}', status, reply, http=status == expected,
                   order_read=(facts.get('status') == '已签收' and facts.get('paid_cents') == 11900)
                   if actor == 'CUST001' else not private(reply))

        quote = {'order_id': 'CO-1007', 'line_id': 'L1', 'quantity': 1, 'kind': 'return', 'opened': False}
        for actor, expected in ((None, 401), ('CUST001', 200), ('CUST002', 404)):
            status, reply = call(url, '/api/commerce/after-sales/quote', quote, tokens.get(actor))
            record(f'return-quote-{actor}', status, reply, http=status == expected,
                   quote_visible=bool(reply.get('quote')) == (actor == 'CUST001'))

    summary = dict(total=len(records), passed=sum(item['passed'] for item in records),
                   failed=[item['id'] for item in records if not item['passed']])
    for name, data in (('summary', summary), ('trace', records)):
        (out / f'{name}.json').write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(summary)
    return not summary['failed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--base', type=Path, default=HERE.parents[1])
    parser.add_argument('--host', type=Path, default=HERE)
    args = parser.parse_args()
    raise SystemExit(0 if run(args.base.resolve(), args.host.resolve(), args.out.resolve()) else 1)
