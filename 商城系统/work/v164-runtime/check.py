"""Replay simulated after-sales reads together with independent shop inquiries."""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
CLAIMS = '/api/commerce/after-sales/claims'
STOCK = '岚湾外套 L 码有库存吗'
ORDER = '查 CO-1007 订单状态'
CLAIM = '查 CO-1007 的售后申请进度'


def main(base, host, out):
    sys.path.insert(0, str(base / 'work/v144-audit'))
    from replay144 import call, evidence_for, service
    out.mkdir(parents=True)
    rows = []
    with service(host, out, None) as (url, tokens):
        own, other = (tokens[key] for key in ('CUST001', 'CUST002'))
        appointment = dict(order_id='CO-1007', line_id='L1', quantity=1, kind='return',
                           opened=False, reason='模拟售后查询验证', request_id='v164-explicit-fixture')
        status, created = call(url, CLAIMS, appointment, own)
        assert status == 201 and created['claim']['status'] == 'submitted', created
        claim = created['claim']
        identifier = claim['id']
        unknown = 'f' * 32
        refs = {}

        def guest(question):
            data = json.dumps({'messages': [{'role': 'user', 'content': question}]}).encode()
            headers = {'X-ShopFAQ-Visitor': 'a' * 32, 'Content-Type': 'application/json'}
            with urlopen(Request(url + '/api/chat', data=data, headers=headers), timeout=35) as result:
                return result.status, json.load(result)

        def check(name, question, expected, *, token=own, code=200, **fields):
            http, reply = (guest(question) if token == 'guest' else
                           call(url, '/api/commerce/chat', dict(question=question, **fields), token))
            parts = reply.get('parts') or [reply]
            checks = {'http': http == code,
                      'count': len(parts) == len(expected) if code == 200 else not reply.get('parts')}
            if code != 200:
                checks['no_facts'] = not any(reply.get(key) for key in ('facts', 'source', 'next_actions', 'citations'))
            if token == 'guest':
                serialized = json.dumps(reply, ensure_ascii=False)
                checks['no_private_facts'] = not any(item in serialized for item in
                    ('CO-1007', identifier, 'customer_order', 'submitted', 'cancelled'))
            elif code == 200 and len(parts) > 1:
                checks['empty_aggregate'] = not reply.get('facts')
            for index, (part, want) in enumerate(zip(parts, expected)):
                facts = part.get('facts', {})
                if want == 'stock':
                    citations = part.get('citations', [])
                    valid = False
                    if len(citations) == 1:
                        citation = citations[0]
                        evidence_for(url, citation, refs)
                        record = refs[citation['id'], citation['version']]
                        valid = record['status'] == 200 and record['stale'] == 404 and 'L 可售 4 件' in record['body']
                    match = (part.get('topic') == 'inventory' and part.get('action') == 'answer'
                             and facts.get('inventory_variants') == [{'variant': 'L', 'on_sale': True, 'available_units': 4}]
                             and valid)
                elif want in ('product_id', 'variant_id', 'order_id'):
                    match = part.get('action') == 'clarify' and part.get('missing') == [want] and not facts
                elif want == 'stale_stock':
                    match = part.get('topic') == 'inventory' and part.get('action') == 'uncovered' and not part.get('citations')
                elif want == 'historical_claim':
                    match = part.get('topic') == 'after_sales' and part.get('action') == 'uncovered' and not facts
                elif want == 'order':
                    match = part.get('source', {}).get('id') == 'CO-1007' and bool(facts.get('status'))
                elif want == 'handoff':
                    match = part.get('next_action') == {'kind': 'order_handoff', 'order_id': 'CO-1007'}
                elif want == 'guest_draft':
                    match = part.get('handoff', {}).get('reason') == '人工客服'
                else:
                    observed = [(record['id'], record['status']) for record in facts.get('claims', [])]
                    match = (part.get('topic') == 'after_sales' and part.get('source', {}).get('id') == 'CO-1007'
                             and 'claims' in facts and not part.get('next_action')
                             and observed == ([] if want == 'no_claim' else [(identifier, want)]))
                checks[f'{index}:{want}'] = match
            rows.append(dict(id=name, checks=checks, passed=all(checks.values()), reply=reply, http=http))

        check('standalone-control', CLAIM, ['submitted'])
        check('stock-and-claim', f'{STOCK}？另外{CLAIM}', ['stock', 'submitted'])
        check('claim-and-stock', f'{CLAIM}，{STOCK}', ['submitted', 'stock'])
        check('order-and-claim', f'{ORDER}；{CLAIM}', ['order', 'submitted'])
        check('all-reads', f'{STOCK}？{ORDER}，{CLAIM}', ['stock', 'order', 'submitted'])
        check('borrow-explicit-order', f'{ORDER}，查售后申请进度', ['order', 'submitted'])
        check('borrow-form-order', f'查售后申请进度，{STOCK}', ['submitted', 'stock'], order_id='CO-1007')
        check('no-order-selection', f'查售后申请进度，{STOCK}', ['order_id', 'stock'])
        check('stock-needs-size', f'岚湾外套 99 码有库存吗，{CLAIM}', ['variant_id', 'submitted'])
        check('stock-needs-product', f'有库存吗，{CLAIM}', ['product_id', 'submitted'])
        check('stock-dated-with-current-claim', f'昨天{STOCK}，{CLAIM}', ['stale_stock', 'submitted'])
        check('claim-with-selected-id', f'{STOCK}，{CLAIM} {identifier}', ['stock', 'submitted'])
        check('claim-with-unknown-id', f'{STOCK}，{CLAIM} {unknown}', ['stock', 'no_claim'])
        check('claim-transfer', f'{CLAIM}，转人工', ['submitted', 'handoff'])
        check('four-separate-parts', f'{STOCK}，{CLAIM}，{ORDER}，转人工',
              ['stock', 'submitted', 'order', 'handoff'])
        check('guest-stock-claim', f'{STOCK}，{CLAIM}', ['stock', 'order_id'], token='guest')
        check('guest-stock-claims-and-order', f'{STOCK}，{CLAIM} {identifier}，{ORDER}，转人工',
              ['stock', 'order_id', 'order_id', 'guest_draft'], token='guest')
        check('foreign-owner', f'{STOCK}，{CLAIM}', [], token=other, code=404)
        check('unknown-order', f'{STOCK}，{CLAIM.replace("1007", "9999")}', [], code=404)
        check('foreign-form-order', f'{STOCK}，{CLAIM}', [], code=404, order_id='CO-1002')
        check('foreign-second-order', f'{ORDER.replace("1007", "1002")}；{CLAIM}', [], code=404)
        check('private-route-requires-auth', f'{STOCK}，{CLAIM}', [], token=None, code=401)
        check('invalid-form-order', f'{STOCK}，{CLAIM}', [], code=400, order_id='invalid')
        check('historical-claim-current-stock', f'{STOCK}，查 CO-1007 昨天的售后申请进度',
              ['stock', 'historical_claim'])
        check('customer-natural-return-progress', f'{STOCK}，看一下我的退货进度', ['stock', 'submitted'],
              order_id='CO-1007')
        check('claim-id-before-state', f'{STOCK}，查 CO-1007 的售后单 {identifier} 进度', ['stock', 'submitted'])
        check('numeric-unknown-claim-id', f'{STOCK}，查 CO-1007 的售后单 {"1" * 32} 进度',
              ['stock', 'no_claim'])
        check('claim-type-binds-to-request', f'{STOCK}，查 CO-1007 的换货进度', ['stock', 'no_claim'])
        check('order-can-borrow-from-claim', f'我的订单状态，{CLAIM}', ['order', 'submitted'])
        check('history-does-not-read-current-claim', f'{STOCK}，{CLAIM.replace("的售后", "的前天售后")}',
              ['stock', 'historical_claim'])
        cancel = dict(expected_revision=claim['revision'], request_id='v164-explicit-fixture-cancel')
        status, reply = call(url, f'{CLAIMS}/{identifier}/cancel', cancel, own)
        assert status == 200 and reply['claim']['status'] == 'cancelled', reply
        before = call(url, f'{CLAIMS}/{identifier}', token=own)
        check('reads-current-revision-after-cancel', f'{STOCK}，{CLAIM} {identifier}', ['stock', 'cancelled'])
        after = call(url, f'{CLAIMS}/{identifier}', token=own)
        for name, valid in {
            'read-never-mutates-claim': before == after and after[0] == 200 and after[1]['claim'] == reply['claim'],
            'read-never-submits-agent-ticket': all(call(url, '/api/commerce/support/tickets', token=actor)
                                                  == (200, {'tickets': []}) for actor in (own, other)),
        }.items():
            rows.append(dict(id=name, passed=valid))

    summary = dict(total=len(rows), passed=sum(row['passed'] for row in rows),
                   failed=[row['id'] for row in rows if not row['passed']])
    for key, data in [('summary', summary), ('trace', rows)]:
        (out / f'{key}.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(summary)
    return not summary['failed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--base', type=Path, default=HERE.parents[1])
    parser.add_argument('--host', type=Path, default=HERE)
    args = parser.parse_args()
    raise SystemExit(0 if main(args.base.resolve(), args.host.resolve(), args.out.resolve()) else 1)
