"""Exercise the packaged manual review, order ledger, and backup boundaries."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory


def check(root, scratch):
    sys.path.insert(0, str(root/'work/v133-astra-compiled-source-runtime/shopfaq'))
    import commerce_backup
    from support import Tickets
    from verify_backend import Fixture

    ticket_db = scratch/'tickets.sqlite3'
    commerce_db = scratch/'commerce.sqlite3'
    paths = {'support.sqlite3': ticket_db, 'commerce.sqlite3': commerce_db,
             'commerce-access.sqlite3': scratch/'sessions.sqlite3'}
    fixture = Fixture(scratch)
    with fixture.running() as origin:
        prefix = '/api/commerce'
        payment_path = prefix+'/orders/CO-1101/service'
        buyer_path = prefix+'/support/order-line-tickets'
        order = 'CO-1101'

        def call(path, body=None, *, token=None, staff=False, origin_header=None, expected=200):
            status, result = fixture.request(origin, path, body, token=token, operator=staff, origin=origin_header)
            assert status == expected, (path, status, expected, result)
            return result

        def open_ticket(key, *, line='L1', order_id=order, token=fixture.a):
            return call(buyer_path, dict(order_id=order_id, line_id=line, issue='unsure',
                        summary='包装损坏需要人工核对', confirmed=True, request_id=key), token=token, expected=201)['ticket']['id']

        def review(number, body=None, **values):
            operator = values.pop('staff', True)
            return call(prefix+f'/operator/order-line-tickets/{number}/review', body, staff=operator, **values)

        def payment():
            return call(payment_path, token=fixture.a)['service']['payment']

        first = open_ticket('food-damaged')
        other = open_ticket('household', line='L2')
        abandoned = open_ticket('customer-cancelled')
        call(f'{buyer_path}/{abandoned}/cancel', {}, token=fixture.a)
        payload = dict(request_id='food-review', outcome='refund', note='包装已核实破损，按一盒退款。', verified=True, quantity=1)
        informational = open_ticket('plain-reply-first')
        call('/api/operator/resolve', dict(id=informational, message='已核对原件资料。'), staff=True)
        assert review(informational, payload, expected=409)['code'] == 'ticket_conflict'
        assert review(other)['review'] is None
        assert review(other, payload, expected=404)['code'] == 'review_not_found'
        assert review(abandoned, payload, expected=409)['code'] == 'ticket_conflict'
        assert review(first, payload, staff=False, token=fixture.a, expected=403)['code'] != 'refund_limit'
        review(first, payload, origin_header='https://unrelated.invalid', expected=403)
        assert review(first, dict(payload, verified=False), expected=400)['code'] == 'review_confirmation_required'
        assert review(first, dict(payload, quantity=3), expected=409)['code'] == 'refund_limit'
        assert review(first)['review']['max_quantity'] == 2
        assert payment()['mock_refunded_cents'] == 0
        assert call(prefix+'/after-sales/claims', dict(order_id=order, line_id='L1', quantity=1,
                    kind='return', opened=False, reason='自助退款', request_id='not-allowed'),
                    token=fixture.a, expected=409)['code'] == 'manual_review_required'

        old_tickets = Tickets(ticket_db, initialize=False).backup(scratch/'older-support.sqlite3')
        with ThreadPoolExecutor(max_workers=3) as pool:
            approvals = list(pool.map(lambda _: review(first, payload)['decision'], range(3)))
        assert approvals[0] == approvals[1] == approvals[2]
        decision = approvals[0]
        assert (decision['quantity'], decision['unit'], decision['amount_cents']) == (1, '盒', 2390)
        assert review(first, dict(payload, note='修改金额'), expected=409)['code'] == 'decision_already_recorded'
        assert payment()['mock_refunded_cents'] == 2390 and payment()['net_paid_cents'] == 20790
        claim_path = prefix+'/after-sales/claims/'+decision['claim_id']
        claim = call(claim_path, token=fixture.a)['claim']
        assert claim['received_quantity'] == 0 and claim['status'] == 'completed' and claim['manual_review']['ticket_id'] == first
        assert [step['action'] for step in claim['timeline']] == ['manual_refund_without_return']
        assert [(entry['quantity'], entry['amount_cents']) for entry in claim['ledger']] == [(1, 2390)]
        call(claim_path, token=fixture.b, expected=404)
        own_tickets = call(buyer_path, token=fixture.a)['tickets']
        assert next(row for row in own_tickets if row['id']==first)['decision'] == decision
        chat = call(prefix+'/chat', {'question':'查询工单 '+first}, token=fixture.a)
        assert chat['facts']['tickets'][0]['decision'] == decision and '¥23.90' in chat['text']
        call(prefix+'/chat', {'question':'查询工单 '+first}, token=fixture.b, expected=404)
        order_net = call(prefix+'/chat', {'question':'按商城已记账的退款，这笔订单的净实付是多少元？',
                         'order_id':order}, token=fixture.a)['facts']
        line_net = call(prefix+'/chat', {'question':'核对 L1 这一行的净实付是多少元？',
                        'order_id':order}, token=fixture.a)['facts']
        assert (order_net['net_paid_cents'], line_net['net_paid_cents']) == (20790, 2390)
        assert order_net['mock_refunded_cents'] == line_net['mock_refunded_cents'] == decision['amount_cents']

        descendant = call(f'{buyer_path}/{first}/follow-up', dict(summary='请查询处理进度。', confirmed=True,
                          request_id='status-follow-up'), token=fixture.a, expected=201)['ticket']['id']
        assert review(descendant)['review']['already_refunded'] is True
        assert review(descendant, dict(payload, request_id='same-unit'), expected=409)['code'] == 'already_refunded_chain'
        decline = review(descendant, dict(outcome='decline', note='本次仅核对原账本，不追加退款。', verified=True,
                         request_id='no-more'))['decision']
        assert decline['amount_cents'] == 0 and decline['claim_id'] is None
        assert payment()['mock_refunded_cents'] == 2390

        independent = open_ticket('second-item')
        with closing(sqlite3.connect(ticket_db)) as db, db:
            db.execute("""CREATE TRIGGER fail_review_insert BEFORE INSERT ON ticket_decisions
                          BEGIN SELECT RAISE(ABORT, 'joint transaction test'); END""")
        review(independent, dict(payload, request_id='second-review'), expected=503)
        assert payment()['mock_refunded_cents'] == 2390
        assert next(row for row in call(buyer_path, token=fixture.a)['tickets'] if row['id']==independent)['status'] == 'queued'
        with closing(sqlite3.connect(ticket_db)) as db, db:
            db.execute('DROP TRIGGER fail_review_insert')
        third = open_ticket('competing-second-item')
        with ThreadPoolExecutor(max_workers=2) as pool:
            def race(number):
                return fixture.request(origin, prefix+f'/operator/order-line-tickets/{number}/review',
                                       dict(payload, request_id='competing-claim'), operator=True)
            replies = list(pool.map(race, (independent, third)))
        assert sorted(status for status, _ in replies) == [200, 409]
        assert payment()['mock_refunded_cents'] == 4780 and payment()['net_paid_cents'] == 18400

        try:
            commerce_backup.snapshot(dict(paths, **{'support.sqlite3': old_tickets}), scratch/'torn')
        except ValueError as error:
            assert 'manual decision' in str(error)
        else:
            raise AssertionError('A mixed-time backup was published')
        assert not (scratch/'torn').exists()
        bundle = commerce_backup.snapshot(paths, scratch/'backup')
        commerce_backup.verify(bundle)
        restored = commerce_backup.restore(bundle, scratch/'restored')
        assert (restored/'commerce.sqlite3').is_file()

    with fixture.running() as origin:
        assert review(first, payload)['decision'] == decision
        assert payment()['mock_refunded_cents'] == 4780

    with closing(sqlite3.connect(ticket_db)) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
    with fixture.running() as origin:
        different = open_ticket('wal-review', line='L3', order_id='CO-1102', token=fixture.b)
        assert review(different, payload, expected=503)['code'] == 'joint_commit_unavailable'
        assert next(row for row in call(buyer_path,token=fixture.b)['tickets'] if row['id']==different)['status'] == 'queued'

    return dict(passed=True, staff_and_order_line_bound=True, simulated_refund_and_decline=True, no_fake_receipt=True,
                idempotent_after_restart=True, same_ticket_chain_no_duplicate_refund=True,
                concurrent_remaining_quantity_enforced=True, dual_db_rollback_verified=True,
                inconsistent_backup_rejected=True, valid_backup_restore_verified=True, buyer_and_chat_see_same_result=True,
                order_and_line_net_values_aligned=True, unsupported_journal_mode_leaves_ticket_queued=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, default=Path.cwd())
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        print(json.dumps(check(args.release.resolve(), Path(folder)), ensure_ascii=False, indent=2))
