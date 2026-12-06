"""Exercise shipment composition and authorization over the local storefront HTTP API."""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
CHAT = '/api/commerce/chat'
CLAIMS = '/api/commerce/after-sales/claims'
STOCK = '岚湾外套 L 码有库存吗'
SHIP = '查 CO-1007 的物流进度'
CLAIM = '查 CO-1007 的售后申请进度'
PARCEL = '查运单 DEMO-X1010A'


def main(base, host, out, round_name):
    sys.path.insert(0, str(base / 'work/v144-audit'))
    from replay144 import call, evidence_for, service
    out.mkdir(parents=True)
    rows = []
    with service(host, out, None) as (url, tokens):
        own, other = (tokens[key] for key in ('CUST001', 'CUST002'))
        status, created = call(url, CLAIMS, dict(order_id='CO-1007', line_id='L1', quantity=1,
                               kind='return', opened=False, reason='物流组合只读验证',
                               request_id='v165-explicit-fixture'), own)
        assert status == 201 and created['claim']['status'] == 'submitted', created
        identifier = created['claim']['id']
        claim_url = f'{CLAIMS}/{identifier}'
        order_url = '/api/commerce/orders/CO-1007'
        before = (call(url, claim_url, token=own), call(url, order_url, token=own))
        refs = {}

        def guest(question):
            request = Request(url + '/api/chat', data=json.dumps({'messages': [
                {'role': 'user', 'content': question}]}).encode(), headers={
                    'X-ShopFAQ-Visitor': 'a' * 32, 'Content-Type': 'application/json'})
            with urlopen(request, timeout=35) as response:
                return response.status, json.load(response)

        def verify(name, question, expected, *, token=own, code=200, **fields):
            http, reply = guest(question) if token == 'guest' else call(url, CHAT, dict(question=question, **fields), token)
            parts = reply.get('parts') or [reply]
            checks = {'status': http == code}
            if code != 200:
                checks['withhold_private_records'] = not any(reply.get(key) for key in
                    ('facts', 'source', 'parts', 'next_actions', 'citations'))
            else:
                checks['part_count'] = len(parts) == len(expected)
            if token == 'guest':
                serialized = json.dumps(reply, ensure_ascii=False)
                checks['no_private_records'] = not any(item in serialized for item in
                    ('CO-1007', 'CO-1010', 'DEMO-P31007', 'DEMO-X1010A', 'customer_order', identifier, 'submitted'))
            for index, (part, want) in enumerate(zip(parts, expected)):
                facts = part.get('facts', {})
                topic, action = part.get('topic'), part.get('action')
                source = part.get('source', {})
                if want == 'stock':
                    valid = False
                    refs_found = part.get('citations', [])
                    if len(refs_found) == 1:
                        ref = refs_found[0]
                        evidence_for(url, ref, refs)
                        proof = refs[ref['id'], ref['version']]
                        valid = proof['status'] == 200 and proof['stale'] == 404 and 'L 可售 4 件' in proof['body']
                    matched = (topic == 'inventory' and action == 'answer' and valid and
                               facts.get('inventory_variants') == [{'variant': 'L', 'on_sale': True, 'available_units': 4}])
                elif want == 'shipping':
                    matched = (topic == 'shipping' and action == 'answer' and source.get('id') == 'CO-1007'
                               and facts.get('shipment_scope') == 'original_order' and facts.get('status') == '已签收'
                               and facts.get('events', [{}])[-1] == {'date': '2026-11-11', 'status': '已签收', 'tracking': 'DEMO-P31007'})
                elif want == 'replacement':
                    matched = (topic == 'replacement_shipping' and action == 'answer' and source.get('id') == 'CO-1010'
                               and facts.get('direction') == 'replacement'
                               and [parcel['tracking'] for parcel in facts.get('parcels', [])] == ['DEMO-X1010A'])
                elif want == 'claim':
                    matched = (topic == 'after_sales' and action == 'answer' and source.get('id') == 'CO-1007'
                               and [(row['id'], row['status']) for row in facts.get('claims', [])] == [(identifier, 'submitted')])
                elif want == 'historical_claim':
                    matched = topic == 'after_sales' and action == 'uncovered' and not facts and '快照' in part['text']
                elif want == 'handoff':
                    matched = part.get('next_action') == {'kind': 'order_handoff', 'order_id': 'CO-1007'}
                elif want == 'guest_draft':
                    matched = part.get('handoff', {}).get('reason') == '人工客服'
                elif want.endswith('_login'):
                    topics = {'shipping', 'order'} if want == 'shipping_login' else {want.removesuffix('_login')}
                    matched = (topic in topics and action == 'clarify' and not facts
                               and not source and part.get('missing') == ['order_id'])
                else:
                    matched = action == 'clarify' and not facts and part.get('missing') == [want]
                checks[f'{index}:{want}'] = matched
            rows.append(dict(id=name, checks=checks, passed=all(checks.values()), reply=reply, http=http))

        if round_name in ('first', 'all'):
            verify('standalone-shipping', SHIP, ['shipping'])
            verify('shipping-stock', f'{SHIP}，{STOCK}', ['shipping', 'stock'])
            verify('stock-natural-package', f'{STOCK}？顺便我这单包裹到哪了？', ['stock', 'shipping'], order_id='CO-1007')
            verify('messy-carrier-clause', f'帮忙看看 CO-1007 的快递到哪了，{STOCK}', ['shipping', 'stock'])
            verify('preselected-shipping-then-claim', '看看我这单的物流进度；查售后申请进度',
                   ['shipping', 'claim'], order_id='CO-1007')
            verify('three-reads', f'查 CO-1007 的包裹物流，查售后申请进度，{STOCK}', ['shipping', 'claim', 'stock'])
            verify('preserve-standalone-parcel-clarifier', f'{STOCK}；{CLAIM}；快递签收了吗', ['stock', 'claim', 'line_id'])
            verify('four-actions', f'{STOCK}；{CLAIM}，{SHIP}；转人工', ['stock', 'claim', 'shipping', 'handoff'])
            verify('guest-stock-and-shipping', f'{STOCK}，{SHIP}', ['stock', 'shipping_login'], token='guest')
            verify('guest-shipment-and-claim', f'{SHIP}，{CLAIM}', ['shipping_login', 'after_sales_login'], token='guest')
            verify('guest-ordered-draft', f'{SHIP}；转人工', ['shipping_login', 'guest_draft'], token='guest')
            verify('guest-three-reads', f'{SHIP}，{CLAIM}，{STOCK}', ['shipping_login', 'after_sales_login', 'stock'], token='guest')
            verify('form-missing-order-only', f'{STOCK}；我这单的快递到哪了', ['stock', 'order_id'])
            verify('separate-size-followup', f'{SHIP}，岚湾外套 99 码有库存吗', ['shipping', 'variant_id'])
            verify('separate-product-followup', f'{SHIP}，有库存吗', ['shipping', 'product_id'])
            verify('selected-replacement', f'{PARCEL}，{STOCK}', ['replacement', 'stock'], token=other, order_id='CO-1010')
            verify('foreign-order', f'{STOCK}，{SHIP}，{CLAIM}', [], token=other, code=404)
            verify('unauthenticated-private-url', f'{SHIP}，{STOCK}', [], token=None, code=401)

        if round_name in ('second', 'all'):
            verify('different-owned-order', f'{SHIP}，{STOCK}', ['order_id'], order_id='CO-1001')
            verify('unknown-order', f'{SHIP.replace("1007", "9999")}；{STOCK}', [], code=404)
            verify('foreign-order-request', f'{SHIP.replace("1007", "1010")}；{STOCK}', [], code=404)
            verify('invalid-form-order', f'{SHIP}；{STOCK}', [], code=400, order_id='invalid')
            verify('foreign-form-order', f'{SHIP}；{STOCK}', [], code=404, order_id='CO-1010')
            verify('foreign-reference-in-claim', f'{SHIP}；{CLAIM.replace("1007", "1010")}；{STOCK}', [], code=404)
            verify('known-ship-historical-claim', f'{SHIP}；查 CO-1007 昨天的售后申请进度；{STOCK}',
                   ['shipping', 'historical_claim', 'stock'])
            verify('form-reused-across-queries', '我的物流状态怎么样？查售后申请进度',
                   ['shipping', 'claim'], order_id='CO-1007')
            verify('same-identifier-on-both-clauses', f'{SHIP}；{CLAIM} {identifier}', ['shipping', 'claim'], order_id='CO-1007')
            verify('guest-carrier-id-not-visible', f'{STOCK}；{PARCEL}；查退货申请进度',
                   ['stock', 'shipping_login', 'after_sales_login'], token='guest')
            verify('guest-claim-id-not-visible', f'{SHIP}；{CLAIM} {identifier}', ['shipping_login', 'after_sales_login'], token='guest')
            verify('guest-missing-size-independent', f'岚湾外套 99 码有库存吗；{SHIP}', ['variant_id', 'shipping_login'], token='guest')
            verify('guest-all-four', f'{CLAIM}；{SHIP}；{STOCK}；转人工',
                   ['after_sales_login', 'shipping_login', 'stock', 'guest_draft'], token='guest')
            verify('nfkc-order-and-stock', '查 ＣＯ－１００７ 的物流进度；岚湾外套 Ｌ 码有库存吗', ['shipping', 'stock'])
            verify('selected-order-with-carrier-clarifier', f'我的包裹到哪一站了呢；{STOCK}',
                   ['shipping', 'stock'], order_id='CO-1007')

        for name, passed in {
            'read-never-mutates-order-or-claim': before == (call(url, claim_url, token=own), call(url, order_url, token=own)),
            'read-never-creates-ticket': all(call(url, '/api/commerce/support/tickets', token=actor)
                                            == (200, {'tickets': []}) for actor in (own, other)),
        }.items():
            rows.append(dict(id=name, passed=passed))
    summary = dict(total=len(rows), passed=sum(row['passed'] for row in rows),
                   failed=[row['id'] for row in rows if not row['passed']])
    for name, data in [('summary', summary), ('trace', rows)]:
        (out / f'{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(summary)
    return not summary['failed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--base', type=Path, default=HERE.parents[1])
    parser.add_argument('--host', type=Path, default=HERE)
    parser.add_argument('--round', choices=('first', 'second', 'all'), default='all')
    args = parser.parse_args()
    raise SystemExit(0 if main(args.base.resolve(), args.host.resolve(), args.out.resolve(), args.round) else 1)
