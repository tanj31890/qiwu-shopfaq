"""Reconcile independent customer refund and eligibility reads over live HTTP."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def verify(release, scratch):
    sys.path.insert(0, str(release / 'work/v133-astra-compiled-source-runtime/shopfaq'))
    from verify_backend import Fixture

    fixture = Fixture(scratch)
    order_id = 'CO-1101'
    with fixture.running() as origin:
        def call(path, body=None, *, owner=fixture.a, staff=False, expected=200):
            code, result = fixture.request(origin, '/api/commerce/' + path, body, token=owner, operator=staff)
            assert code == expected, (path, code, expected, result)
            return result

        def chat(question, *, owner=fixture.a, expected=200):
            result = call('chat', dict(order_id=order_id, question=question), owner=owner, expected=expected)
            return result, result.get('parts', [result])

        ticket = call('support/order-line-tickets', dict(order_id=order_id, line_id='L1', issue='unsure',
                      summary='一盒外包装破损，申请人工核对', confirmed=True, request_id='box-check'), expected=201)['ticket']
        food = call(f"operator/order-line-tickets/{ticket['id']}/review", dict(outcome='refund',
                    quantity=1, verified=True, request_id='box-settlement', note='确认一盒无需退回。'), staff=True)['decision']
        assert food['amount_cents'] == 2390

        rack = call('after-sales/claims', dict(order_id=order_id, line_id='L2', kind='return', opened=False,
                    quantity=1, reason='这架实际使用空间不合适', request_id='rack-claim'), expected=201)['claim']
        for action, extra in (('approve', {}), ('receive', {'quantity_received': 1}), ('complete', {})):
            rack = call(f"operator/claims/{rack['id']}/transition", dict(action=action,
                        expected_revision=rack['revision'], note='已核对一架实收',
                        request_id=f'rack-{action}', **extra), staff=True)['claim']
        assert rack['ledger'][0]['amount_cents'] == 11900

        def amounts(parts):
            return [(part['facts'].get('claim_scope', {}).get('line_id'), part['facts']['mock_refunded_cents'])
                    for part in parts if 'mock_refunded_cents' in part.get('facts', {})]

        reply, parts = chat('L1 的退款多少钱，L2 的退款多少钱？')
        assert amounts(parts) == [('L1', 2390), ('L2', 11900)], reply
        assert 'mock_refunded_cents' not in reply['facts']
        assert all(terms[0] in part['text'] and terms[1] in part['text']
                   for terms, part in zip((('L1', '23.90'), ('L2', '119.00')), parts, strict=True)), reply
        reply, parts = chat('L2 退款多少钱，整单退款多少钱？')
        assert amounts(parts) == [('L2', 11900), (None, 14290)], reply
        reply, parts = chat('L3 的退款金额多少？')
        assert amounts(parts) == [('L3', 0)] and 'L3' in reply['text'], reply
        reply, parts = chat('L1 的退款多少钱，退款到账了吗？')
        assert amounts(parts)[0] == ('L1', 2390) and all(
            part.get('facts', {}).get('claim_scope', {}).get('line_id') == 'L1' for part in parts
        ), reply
        assert any(part.get('facts', {}).get('bank_receipt_status') == 'unverified'
                   or '实际到账' in part['text'] for part in parts), reply
        mixed, parts = chat('L1还能退吗，L2那个快递签收了没有？')
        by_topic = {part['topic']: part for part in parts}
        assert by_topic['shipping']['facts']['line_id'] == 'L2', mixed
        assert by_topic['after_sales']['missing'] == ['quantity', 'opened'], mixed
        assert by_topic['after_sales']['next_action']['kind'] == 'after_sales_quote', mixed
        quote, _ = chat('L2退货未拆封一架是否可以申请？')
        assert quote['facts']['eligibility']['line_id'] == 'L2' and not quote['facts']['eligibility']['eligible'], quote
        quote, _ = chat('L1 退货 1盒，未拆封，能退吗？')
        assert quote['facts']['eligibility']['reason_codes'] == ['manual_review_required'], quote
        _, parts = chat('L1 退货 6袋，未拆封，能退吗？')
        assert any('quantity' in part.get('missing', []) and '售卖单位' in part['text'] for part in parts), parts
        reply, parts = chat('L1和L2的退款分别是多少钱？')
        assert amounts(parts) == [('L1', 2390), ('L2', 11900)], reply
        reply, parts = chat('L1和L2的退款金额是多少？')
        assert any('line_id' in part.get('missing', []) for part in parts) and not amounts(parts), reply
        denied, _ = chat('L1和L2的退款分别是多少钱？', owner=fixture.b, expected=404)
        assert denied['code'] == 'order_not_found'

        held = call('after-sales/claims', dict(order_id='CO-1007', line_id='L1', kind='return', opened=False,
                    quantity=2, reason='质量核对演练', request_id='custody-claim'), expected=201)['claim']
        for action, extra in (('approve', {}), ('receive', {'quantity_received': 2}), ('flag_dispute', {}), ('reject', {})):
            held = call(f"operator/claims/{held['id']}/transition", dict(action=action,
                        expected_revision=held['revision'], note='仓库核对演练', request_id=f'held-{action}',
                        **extra), staff=True)['claim']
        progress = call('chat', dict(order_id='CO-1007', question='L1 的退货申请目前处理到哪了？'))
        assert '原商品去向待核对' in progress['text'] and progress['facts']['claims'][0]['held_quantity'] == 2, progress
        assert not progress['facts']['claims'][0]['ledger'], progress
        question = 'L1 退货已经签收，商家啥时候验货？'
        progress = call('chat', dict(order_id='CO-1007', question=question))
        assert progress['topic'] == 'after_sales' and progress['facts']['claim_scope'] == {'line_id': 'L1'}, progress
        assert progress['facts']['claims'][0]['id'] == held['id'] and '没有可核对的预计验货时间' in progress['text'], progress
        no_record = call('chat', dict(order_id='CO-1103', question=question))
        assert no_record['facts']['claims'] == [] and not no_record.get('next_action'), no_record
    return dict(passed=True, line_amounts_cents={'L1': 2390, 'L2': 11900, 'L3': 0}, order_total_refund_cents=14290,
                isolated_multi_line_queries=True, shared_ask_with_explicit_individual_totals=True,
                explicit_order_scope_resets_line=True, scoped_follow_up=True,
                mixed_shipping_and_eligibility=True, short_eligibility_reaches_quote=True,
                sold_unit_preserved=True, conflicting_lines_clarify=True, cross_customer_denied=True,
                rejected_claim_retains_custody_in_chat=True, inspection_uses_claim_state_and_no_invented_eta=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, default=Path.cwd())
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        print(json.dumps(verify(args.release.resolve(), Path(folder)), ensure_ascii=False, indent=2))
