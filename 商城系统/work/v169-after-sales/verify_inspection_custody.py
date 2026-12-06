"""Verify warehouse custody after rejection against a real catalogue and temporary SQLite store."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--runtime', type=Path, default=Path(__file__).resolve().parents[1] /
                    'v133-astra-compiled-source-runtime/shopfaq')
parser.add_argument('--source', type=Path, help='Directory containing the candidate after_sales.py')
parser.add_argument('--baseline', action='store_true', help='Reproduce on the previous released runtime')
args = parser.parse_args()
sys.path[:0] = [str(path.resolve()) for path in (args.source, args.runtime) if path]

from after_sales import AfterSales
from commerce_catalog import CommerceCatalog
from commerce_errors import CommerceError
from commerce_queries import order_service_summary
from engine import Shop


owner = 'CUST001'
catalog = CommerceCatalog(Shop(args.runtime / 'data' / 'facts.json'))
payload = dict(order_id='CO-1007', line_id='L1', quantity=2, kind='return', opened=False)


def quote(store):
    return store.quote(owner, dict(payload, quantity=1))


def create(store, key, quantity=2):
    return store.create(owner, dict(payload, reason='仓库核对原商品', request_id=key, quantity=quantity))[0]


def step(store, claim, action, **extra):
    return store.transition(claim['id'], dict(action=action, expected_revision=claim['revision'],
                                              note='值班员已核对记录', request_id=action, **extra))


def reject_received(store, count=2):
    claim = create(store, 'first-return')
    claim = step(store, claim, 'approve')
    claim = step(store, claim, 'receive', quantity_received=count)
    if count == 1:
        claim = step(store, claim, 'finalize_receipt', remaining_not_returning=True)
    claim = step(store, claim, 'flag_dispute')
    return step(store, claim, 'reject')


def denied(code, call):
    try:
        call()
    except CommerceError as error:
        assert error.code == code, (error.code, code)
    else:
        raise AssertionError(code)


def release(count, key, rev, outcome='returned_to_customer'):
    return dict(action='reconcile_custody', quantity_reconciled=count, custody_outcome=outcome,
                request_id=key, expected_revision=rev, note='值班员已逐件核对')


def verify(store):
    rejected = reject_received(store)
    number = rejected['id']
    assert (rejected['status'], rejected['received_quantity'], rejected['held_quantity'], rejected['ledger']) == (
        'rejected', 2, 2, [])
    assert store.operator_list('custody_pending')[0]['id'] == number
    assert store.operator_detail(number)['allowed_actions'] == ['reconcile_custody']
    assert quote(store)['available_quantity'] == quote(store)['available_refund_cents'] == 0
    denied('quantity_exceeded', lambda: create(store, 'duplicate-return'))
    denied('not_found', lambda: store.detail('CUST002', number))
    first = release(1, 'return-one', rejected['revision'])
    second = release(1, 'wrong-one', rejected['revision'], 'not_ordered_item')
    denied('custody_limit', lambda: store.transition(number, dict(first, quantity_reconciled=3)))
    denied('invalid_request', lambda: store.transition(number, dict(first, quantity_reconciled=True)))
    denied('invalid_request', lambda: store.transition(number, dict(first, custody_outcome='in_transit')))
    denied('invalid_request', lambda: store.cancel(owner, number, first))
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [(body, pool.submit(store.transition, number, body)) for body in (first, second)]
        for body, task in attempts:
            try:
                partial = task.result()
                winner = body
            except CommerceError as error:
                assert error.code == 'revision_conflict'
    assert partial['held_quantity'] == 1 and len(partial['timeline']) == rejected['revision'] + 1
    assert quote(store)['available_quantity'] == 1 and quote(store)['available_refund_cents'] == 4650
    store = AfterSales(store.path, catalog)
    assert store.transition(number, winner) == partial
    denied('idempotency_conflict', lambda: store.transition(number, dict(winner, quantity_reconciled=2)))
    next_claim = create(store, 'new-claim', 1)
    assert quote(store)['available_quantity'] == 0
    last = dict(second if winner == first else first, expected_revision=partial['revision'])
    final = store.transition(number, last)
    assert (final['held_quantity'], final['ledger'], store.operator_list('custody_pending')) == (0, [], [])
    assert store.operator_detail(number)['allowed_actions'] == []
    assert [event['quantity_reconciled'] for event in final['timeline'][-2:]] == [1, 1]
    assert {event['custody_outcome'] for event in final['timeline'][-2:]} == {'returned_to_customer', 'not_ordered_item'}
    assert quote(store)['available_quantity'] == 1
    denied('custody_limit', lambda: store.transition(number, release(1, 'over', final['revision'])))
    early = step(store, next_claim, 'reject')
    assert early['held_quantity'] == 0 and quote(store)['available_quantity'] == 2
    pay = order_service_summary(catalog, store, owner, 'CO-1007')['payment']
    assert pay['mock_refunded_cents'] == 0 and pay['net_paid_cents'] == 9300


def verify_legacy(store):
    case = reject_received(store, count=1)
    assert case['held_quantity'] == quote(store)['available_quantity'] == 1
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute('ALTER TABLE as_claims DROP COLUMN held_quantity')
    migrated = AfterSales(store.path, catalog)
    assert migrated.detail(owner, case['id']) == case
    assert quote(migrated)['available_quantity'] == 1
    release_one = release(1, 'legacy-wrong-item', case['revision'], 'not_ordered_item')
    assert migrated.transition(case['id'], release_one)['held_quantity'] == 0
    assert quote(migrated)['available_quantity'] == 2
    assert AfterSales(store.path, catalog).operator_list('custody_pending') == []


def verify_legacy_overlap(store):
    rejected = reject_received(store)
    # The old release immediately freed both units, even without a disposition record.
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute('UPDATE as_claims SET held_quantity=0 WHERE id=?', (rejected['id'],))
    already_settled = create(store, 'old-second-return')
    already_settled = step(store, already_settled, 'approve')
    already_settled = step(store, already_settled, 'receive', quantity_received=2)
    already_settled = step(store, already_settled, 'complete')
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute('ALTER TABLE as_claims DROP COLUMN held_quantity')
    before_reconciliation = AfterSales(store.path, catalog)
    assert before_reconciliation.detail(owner, already_settled['id']) == already_settled
    assert before_reconciliation.operator_list('custody_pending')[0]['held_quantity'] == 2
    assert quote(before_reconciliation)['available_quantity'] == quote(before_reconciliation)['available_refund_cents'] == 0
    body = release(2, 'historical-return-confirmed', rejected['revision'])
    before_reconciliation.transition(rejected['id'], body)
    reopened = AfterSales(store.path, catalog)
    assert reopened.detail(owner, already_settled['id']) == already_settled
    assert reopened.operator_list('custody_pending') == []
    assert quote(reopened)['available_quantity'] == quote(reopened)['available_refund_cents'] == 0
    assert order_service_summary(catalog, reopened, owner, 'CO-1007')['payment']['mock_refunded_cents'] == 9300


with TemporaryDirectory() as temporary:
    directory = Path(temporary)
    store = AfterSales(directory / 'returns.sqlite', catalog)
    if args.baseline:
        rejected = reject_received(store)
        before = store.quote(owner, payload)
        again = create(store, 'duplicate-return')
        assert rejected['received_quantity'] == 2 and rejected['ledger'] == []
        assert before['refund_cents'] == 9300 and again['quantity'] == 2
        print(json.dumps(dict(order='CO-1007', received=2, held_return_refundable_cents=9300,
                              overlapping_claim_created=again['status'])))
    else:
        verify(store)
        verify_legacy(AfterSales(directory / 'legacy.sqlite', catalog))
        verify_legacy_overlap(AfterSales(directory / 'legacy-overlap.sqlite', catalog))
        print(json.dumps(dict(order='CO-1007', reapplication_blocked=True, released_one_at_a_time=True,
                              exactly_once_after_retry=True, concurrent_single_winner=True, migrated_partial=True,
                              legacy_preexisting_refund_preserved=True, pre_receipt_rejection_releases=True,
                              refunded_cents=0, net_paid_cents=9300)))
