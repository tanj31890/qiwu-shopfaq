"""Check three-part and inventory clarification behavior over the real HTTP routes."""
import argparse
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
ROUTE = '/api/commerce/chat'
PUBLIC = '/api/chat'
STOCK = '岚湾外套 L 码有库存吗'
SIZE = '岚湾外套 99 码有库存吗'
PRODUCT = '有库存吗'
ORDER = '查 CO-1001 订单状态'
TRANSFER = '转人工'
ACTION = {'kind': 'order_handoff', 'order_id': 'CO-1001'}


def main(base, host, out):
    sys.path.insert(0, str(base/'work/v144-audit'))
    from replay144 import call, evidence_for, service

    out.mkdir(parents=True)
    records = []
    with service(host, out, None) as (url, tokens):
        own, other = (tokens[name] for name in ('CUST001', 'CUST002'))
        tickets = '/api/commerce/support/tickets'
        headers = {'X-ShopFAQ-Visitor': '0' * 32, 'Content-Type': 'application/json'}

        def guest(route, body=None):
            data = json.dumps(body).encode() if body is not None else None
            with urlopen(Request(url+route, data=data, headers=headers), timeout=35) as response:
                return response.status, json.load(response)

        before = (call(url, tickets, token=own), call(url, tickets, token=other), guest('/api/support/tickets'))
        evidence = {}

        def check(name, question, expected, *, token=own, status=200, order_id=None, product_id=None,
                  missing=(), history=(), context=None):
            body = {'question': question}
            if order_id:
                body['order_id'] = order_id
            if product_id:
                body['product_id'] = product_id
            if token == 'guest':
                code, reply = guest(PUBLIC, {'messages': [*history, {'role':'user', 'content':question}], 'context':context or {}})
            else:
                code, reply = call(url, ROUTE, body, token)
            parts = reply.get('parts') or [reply]
            checks = {'status': code == status}
            checks['missing'] = set(reply.get('missing', [])) == set(missing)
            checks['parts'] = len(parts) == len(expected) if status == 200 else not reply.get('parts')
            if status != 200:
                checks['no_facts'] = not any(reply.get(key) for key in ('facts', 'source', 'next_actions', 'citations'))
            for i, (part, want) in enumerate(zip(parts, expected)):
                if want == 'stock':
                    checks[f'{i}:stock'] = (part.get('topic'), part.get('action'),
                        part.get('facts', {}).get('inventory_variants')) == (
                        'inventory', 'answer', [dict(variant='L', on_sale=True, available_units=4)])
                    refs = part.get('citations', [])
                    if len(refs) == 1:
                        citation = refs[0]
                        evidence_for(url, citation, evidence)
                        row = evidence[citation['id'], citation['version']]
                        checks[f'{i}:citation'] = row['status'] == 200 and row['stale'] == 404 and 'L 可售 4 件' in row['body']
                    else:
                        checks[f'{i}:citation'] = False
                elif want in {'variant_id', 'product_id'}:
                    checks[f'{i}:clarify'] = (part.get('topic'), part.get('action'), part.get('missing')) == (
                        'inventory', 'clarify', [want]) and not part.get('facts') and not part.get('citations')
                elif want == 'stale':
                    checks[f'{i}:stale'] = part.get('topic') == 'inventory' and part.get('action') == 'uncovered' and not part.get('citations')
                elif want == 'order':
                    checks[f'{i}:order'] = part.get('source', {}).get('id') == 'CO-1001' and part.get('facts', {}).get('status') == '已签收'
                elif want == 'login':
                    checks[f'{i}:login'] = part.get('action') == 'clarify' and part.get('missing') == ['order_id'] and not part.get('facts')
                elif want == 'transfer':
                    checks[f'{i}:transfer'] = part.get('next_action') == ACTION and reply.get('next_actions') == [ACTION]
                elif want == 'draft':
                    checks[f'{i}:guest_draft'] = part.get('handoff', {}).get('reason') == '人工客服' and '确认提交' in part.get('text', '')
            if token == 'guest':
                checks['no_order_leak'] = all(key not in json.dumps(reply, ensure_ascii=False)
                    for key in ('CO-1001', 'DEMO-P31001', 'customer_order', '已签收'))
            if token == own and status == 200:
                checks['no_top_level_private_facts'] = not reply.get('facts')
            records.append(dict(id=name, passed=all(checks.values()), checks=checks, status=code, reply=reply))

        triple = f'{STOCK}？顺便{ORDER}，同时{TRANSFER}'
        other_triple = triple.replace('CO-1001', 'CO-1002')
        check('owner-three', triple, ['stock','order','transfer'])
        check('owner-three-reordered', f'{TRANSFER}，{ORDER}，{STOCK}？', ['transfer','order','stock'], order_id='CO-1001')
        check('owner-three-unknown-size', triple.replace(STOCK,SIZE), ['variant_id','order','transfer'], missing=['variant_id'])
        check('owner-three-missing-product', triple.replace(STOCK,PRODUCT), ['product_id','order','transfer'], missing=['product_id'])
        check('owner-form-selection', triple.replace(STOCK, '这款 L 码有库存吗'),
              ['stock','order','transfer'], product_id='GD-JACKET')
        check('owner-invalid-form-selection', triple.replace(STOCK, '这款 L 码有库存吗'),
              ['product_id','order','transfer'], product_id='DOES-NOT-EXIST', missing=['product_id'])
        check('owner-explicit-product-beats-selection', triple,
              ['stock','order','transfer'], product_id='DOES-NOT-EXIST')
        check('owner-order-size', f'{SIZE}？顺便{ORDER}', ['variant_id','order'], missing=['variant_id'])
        check('owner-transfer-size-with-selection', f'{SIZE}？{TRANSFER}', ['variant_id','transfer'], order_id='CO-1001', missing=['variant_id'])
        check('owner-transfer-size-needs-selection', f'{SIZE}？{TRANSFER}', ['variant_id','login'], missing=['variant_id','order_id'])
        check('owner-order-stale-stock', f'昨天{STOCK}？{ORDER}', ['stale','order'])
        check('guest-three', triple, ['stock','login','draft'], token='guest', missing=['order_id'])
        check('guest-three-unknown-size', triple.replace(STOCK,SIZE), ['variant_id','login','draft'], token='guest', missing=['variant_id','order_id'])
        check('guest-three-missing-product', triple.replace(STOCK,PRODUCT), ['product_id','login','draft'], token='guest', missing=['product_id','order_id'])
        check('guest-private-history-cannot-supply-product', triple.replace(STOCK,'这款 L 码有库存吗'),
              ['product_id','login','draft'], token='guest', missing=['product_id','order_id'],
              history=[dict(role='user', content=ORDER), dict(role='assistant', content='岚湾外套')],
              context={'guidance_product_id':'GD-JACKET'})
        check('foreign-explicit', other_triple, [], status=404)
        check('foreign-account', triple, [], token=other, status=404)
        check('unauthenticated', triple, [], token=None, status=401)
        check('foreign-selected', triple, [], status=404, order_id='CO-1002')
        check('foreign-in-stock-clause', 'CO-1002 '+triple, [], status=404)
        check('foreign-with-unclear-stock', other_triple.replace(STOCK,SIZE), [], status=404)
        check('unknown-order', triple.replace('CO-1001','CO-9999'), [], status=404)
        after = (call(url, tickets, token=own), call(url, tickets, token=other), guest('/api/support/tickets'))
        records.append(dict(id='no-tickets-written', passed=before == after == ((200, {'tickets': []}),)*3))

    summary = dict(total=len(records), passed=sum(row['passed'] for row in records),
                   failed=[row['id'] for row in records if not row['passed']])
    for name, value in [('trace', records), ('summary', summary)]:
        (out/f'{name}.json').write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(summary)
    return not summary['failed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--base', type=Path, default=HERE.parents[1])
    parser.add_argument('--host', type=Path, default=HERE)
    args = parser.parse_args()
    raise SystemExit(0 if main(args.base.resolve(), args.host.resolve(), args.out.resolve()) else 1)
