"""Replay the independently sourced compound reads and confirmation drafts."""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
STOCK = '岚湾外套 L 码有库存吗？'
ORDER = '查 CO-1001 订单状态'
TRANSFER = '转人工'
ROUTE = '/api/commerce/chat'


def run(base, host, out):
    sys.path.insert(0, str(base/'work/v144-audit'))
    from replay144 import call, evidence_for, service

    out.mkdir(parents=True)
    records = []
    with service(host, out, None) as (url, tokens):
        own, other = (tokens[name] for name in ('CUST001', 'CUST002'))
        tickets = '/api/commerce/support/tickets'
        before = call(url, tickets, token=own)
        guest_headers = {'X-ShopFAQ-Visitor': '0' * 32}
        guest_tickets = url + '/api/support/tickets'

        def guest_read():
            with urlopen(Request(guest_tickets, headers=guest_headers)) as response:
                return response.status, json.load(response)

        original_guest_tickets = guest_read()
        cache = {}

        def check(name, actor, route, question, expected_status, mode, history=(), context=None, **fields):
            if route == ROUTE:
                body = dict(fields, question=question)
                code, reply = call(url, route, body, actor)
            else:
                body = dict(messages=[*history, {'role':'user', 'content':question}], context=context or {})
                request = Request(url + route, json.dumps(body).encode('utf8'),
                                  {**guest_headers, 'Content-Type': 'application/json'})
                with urlopen(request) as response:
                    code, reply = response.status, json.load(response)
            parts = reply.get('parts') or [reply]
            inventory = [part for part in parts if part.get('topic') == 'inventory']
            order_parts = [part for part in parts if part.get('source', {}).get('kind') == 'customer_order']
            checks = {'status':code == expected_status}
            if mode != 'denied':
                checks['stock'] = len(inventory) == 1 and inventory[0]['facts'].get('inventory_variants') == [
                    dict(variant='L', on_sale=True, available_units=4)]
                if checks['stock']:
                    citation, = inventory[0]['citations']
                    evidence_for(url, citation, cache)
                    row = cache[citation['id'], citation['version']]
                    checks['readback'] = row['status'] == 200 and row['stale'] == 404 and 'L 可售 4 件' in row['body']
            else:
                checks['no_inventory_or_order_facts'] = not inventory and not order_parts and not reply.get('facts')
            if mode in {'order', 'owned-transfer'}:
                checks['ownership'] = len(order_parts) == 1 and order_parts[0]['source'].get('id') == 'CO-1001'
                checks['separate_facts'] = reply.get('facts') == {} and len(parts) == 2
            else:
                checks['no_private_order'] = not order_parts
            if mode == 'order':
                checks['order_status'] = checks['ownership'] and order_parts[0]['facts'].get('status') == '已签收'
                checks['requested_part_order'] = parts[0].get('topic') == ('inventory' if question.startswith(STOCK) else 'shipping')
            if mode == 'guest-order' or mode == 'customer-transfer':
                checks['selection_needed'] = 'order_id' in reply.get('missing', [])
            if mode == 'owned-transfer':
                checks['confirmation_only'] = reply.get('next_actions') == [{'kind':'order_handoff','order_id':'CO-1001'}]
            if mode == 'guest-transfer':
                checks['draft_only'] = reply.get('handoff', {}).get('reason') == '人工客服' and '确认提交' in reply.get('text', '')
            records.append(dict(id=name, passed=all(checks.values()), checks=checks, status=code, reply=reply))

        check('owner-order-and-stock', own, ROUTE, STOCK+'顺便'+ORDER, 200, 'order')
        check('owner-order-before-stock', own, ROUTE, ORDER+'。另外'+STOCK, 200, 'order')
        check('other-order', other, ROUTE, STOCK+'顺便'+ORDER, 404, 'denied')
        check('no-auth', None, ROUTE, STOCK+'顺便'+ORDER, 401, 'denied')
        check('unknown-order', own, ROUTE, STOCK+'顺便查 CO-9999 订单状态', 404, 'denied')
        check('extra-selected-foreign-order', own, ROUTE, STOCK+'顺便'+ORDER, 404, 'denied', order_id='CO-1002')
        check('foreign-order-in-stock-clause', own, ROUTE,
              'CO-1002 岚湾外套 L 码有库存吗？顺便'+ORDER, 404, 'denied')
        check('guest-order-and-stock', None, '/api/chat', STOCK+'顺便'+ORDER, 200, 'guest-order')
        check('customer-transfer-and-stock', own, ROUTE, STOCK+TRANSFER, 200, 'customer-transfer')
        check('owned-transfer-and-stock', own, ROUTE, STOCK+TRANSFER, 200, 'owned-transfer', order_id='CO-1001')
        check('guest-transfer-and-stock', None, '/api/chat', STOCK+TRANSFER, 200, 'guest-transfer')

        first = {'role':'user', 'content':'岚湾外套 M 码有库存吗？'}
        _, seed = call(url, '/api/chat', {'messages': [first]})
        check('guest-transfer-and-referential-stock', None, '/api/chat', '查一下这款 L 码库存，同时帮我转人工', 200,
              'guest-transfer', [first, {'role':'assistant','content':seed['text']}], seed['context'])
        after = call(url, tickets, token=own)
        records.append({'id':'no-ticket-written', 'passed':before == after ==
                        original_guest_tickets == guest_read() == (200, {'tickets': []})})

    summary = dict(total=len(records), passed=sum(item['passed'] for item in records),
                   failed=[item['id'] for item in records if not item['passed']])
    for name, value in (('summary', summary), ('trace', records)):
        (out/f'{name}.json').write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(summary)
    return not summary['failed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--base', type=Path, default=HERE.parents[1])
    parser.add_argument('--host', type=Path, default=HERE)
    args = parser.parse_args()
    raise SystemExit(0 if run(args.base.resolve(), args.host.resolve(), args.out.resolve()) else 1)
