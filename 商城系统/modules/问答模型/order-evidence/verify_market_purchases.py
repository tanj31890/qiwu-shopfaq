"""Replay cross-category checkout, parcel and support records over the packaged HTTP service."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode


def check(root, state):
    sys.path[:0] = [str(root / name) for name in ('work/v144-audit', 'work/v169-recovery')]
    import replay144
    from product_console import extra_documents

    with replay144.service(root/'work/v169-runtime', state, None) as (origin, tokens):
        def call(path, body=None, customer='CUST001', expected=200):
            code, reply = replay144.call(origin, '/api/commerce/'+path, body, tokens.get(customer))
            assert code == expected, (path, code, expected, reply)
            return reply

        def chat(order, question, customer='CUST001'):
            return call('chat', dict(order_id=order, question=question), customer)

        a, b = 'CO-1101', 'CO-1102'
        first = call(f'orders/{a}')['order']
        assert first['paid_cents'] == 23180
        assert call(f'orders/{a}', customer='CUST002', expected=404)['code'] == 'order_not_found'
        assert call(f'orders/{a}', customer=None, expected=401)['code'] == 'unauthorized'
        assert call('catalog')['total'] == 14
        assert call('catalog?'+urlencode({'category': '常温烘焙'}))['total'] == 0
        documents = {doc['id']: doc for doc in extra_documents()}

        ordered_skus, categories, order_total = set(), set(), 0
        for owner in tokens:
            for order in call('orders', customer=owner)['orders']:
                variants = [line for line in order['lines'] if line.get('purchase')]
                if not variants:
                    continue
                order_total += 1
                for line in variants:
                    ordered_skus.add(line['product_id'])
                    purchase = line['purchase']
                    if reference := purchase.get('catalogue_reference'):
                        document = documents[reference['id']]
                        assert all(document[key] == value for key, value in reference.items()), reference
                        assert document['fields'] == purchase['fields'], reference
                        categories.add(document['category'])
        assert (order_total, len(ordered_skus), len(categories)) == (6, 14, 13)

        item = call(f'after-sales/order-context/{a}')['lines'][0]
        assert item['purchase']['unit'] == '盒' and item['quantity'] == 2
        assert item['purchase']['fields']['每盒独立袋数']['value'] == 6
        assert item['fulfillment']['records'][0]['quantity'] == 2
        manifest = chat(a, '查 L1 原购包裹的装箱清单登记几盒？')
        assert manifest['facts']['manifest_quantity'] == dict(basis='parcel_manifest', units=2, unit='盒'), manifest
        inner = chat(a, '查 L1 原购包裹的装箱清单登记几袋？')
        assert 'manifest_quantity' not in inner['facts'] and '按实际售卖单位' in inner['text'], inner
        casual_parcel = chat(a, 'L1 原购包裹登记了几袋？')
        assert casual_parcel['topic'] == 'shipping' and '2 盒' in casual_parcel['text'] and '每盒独立袋数' not in casual_parcel['text'], casual_parcel
        mixed = chat(a, 'L1 炉屿燕麦脆饼配料是什么，L3 雨衣的物流到哪了？')
        by_topic = {part['topic']: part for part in mixed['parts']}
        assert '燕麦粉和黄油' in by_topic['purchased_product']['text'], mixed
        assert '第2包' in by_topic['shipping']['text'], mixed

        original = chat(a, '查 L3 映枫儿童雨衣 M码 的成交版本及规格？')
        assert original['facts']['product_id'] == 'SKU204' and '62cm' in original['text'], original
        other = chat(b, '查 L2 映枫儿童雨衣 L码 的成交版本及规格？', 'CUST002')
        assert other['facts']['product_id'] == 'SKU205' and '暂缺' in other['text'] and '62cm' not in other['text'], other
        for wrong in ('L号', '大码'):
            mismatched = chat(a, f'查 L3 映枫儿童雨衣 {wrong}的规格？')
            assert mismatched['action'] == 'clarify' and '62cm' not in mismatched['text'], mismatched
        mismatched = chat(b, '查 L2 映枫儿童雨衣 M码 的规格？', 'CUST002')
        assert mismatched['action'] == 'clarify' and '62cm' not in mismatched['text'], mismatched
        correct_shoe = chat('CO-1106', '查 L2 41号岩序攀爬鞋的规格？', 'CUST002')
        assert correct_shoe['facts']['product_id'] == 'SKU214' and '253mm' in correct_shoe['text'], correct_shoe
        wrong_shoe = chat('CO-1106', '查 L2 42号岩序攀爬鞋的规格？', 'CUST002')
        assert wrong_shoe['action'] == 'clarify' and '253mm' not in wrong_shoe['text'], wrong_shoe

        quote = dict(order_id=a, line_id='L1', opened=False, kind='return', quantity=1)
        food = call('after-sales/quote', quote)['quote']
        assert not food['eligible'] and food['reason_codes'][0] == 'manual_review_required' and food['policy'] is None
        assert food['purchase']['unit'] == '盒' and food['requested_refund_cents'] == 2390
        bypass = call('after-sales/claims', dict(quote, reason='请直接处理食品', request_id='food-bypass'), expected=409)
        assert bypass['code'] == 'manual_review_required'
        choice = chat(a, 'L1 退货 1盒，未拆封，能退吗？')
        assert any(part.get('facts', {}).get('eligibility', {}).get('reason_codes', [None])[0] == 'manual_review_required'
                   for part in choice.get('parts', [choice])), choice
        wrong_unit = chat(a, 'L1 退货 6袋，未拆封，能退吗？')
        assert any('quantity' in part.get('missing', []) and '售卖单位' in part['text']
                   for part in wrong_unit.get('parts', [wrong_unit])), wrong_unit

        toy = call('after-sales/quote', dict(quote, order_id='CO-1103', quantity=2))['quote']
        assert toy['available_quantity'] == 1 and 'quantity_exceeded' in toy['reason_codes'], toy
        home = call('after-sales/quote', dict(quote, line_id='L2'))['quote']
        assert home['eligible'] and home['refund_cents'] == 11900 and home['purchase']['unit'] == '架', home

        ticket = call('support/order-line-tickets', dict(order_id=a, line_id='L1', issue='unsure',
                      summary='外盒进水，需要值班核对包装。', confirmed=True, request_id='market-review'), expected=201)['ticket']
        found = chat(a, '查询 L1 工单 '+ticket['id'])
        assert found['facts']['tickets'][0]['product_id'] == 'SKU201', found
        call('chat', {'question': '查询工单 '+ticket['id']}, customer='CUST002', expected=404)

    return dict(passed=True, added_orders=order_total, added_variants=len(ordered_skus), categories=len(categories),
                published_evidence_matches_checkout_snapshot=True, immutable_paid_price=True,
                packaging_is_not_a_sale_unit=True, food_routes_to_manual_review=True,
                only_delivered_toy_units_are_eligible=True, historical_variant_does_not_inherit_other_specs=True,
                colloquial_wrong_variant_and_numeric_sizes=True, mixed_specification_and_shipping=True,
                parcel_shorthand_does_not_inherit_product_packaging=True,
                order_and_ticket_ownership=True, transport='loopback_http')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, default=Path.cwd())
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        print(json.dumps(check(args.release.resolve(), Path(folder)), ensure_ascii=False, indent=2))
