"""Reproduce the previous exchange settlement and verify the replacement delivery record on SQLite."""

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
parser.add_argument('--source', type=Path, help='Directory containing the candidate implementation')
parser.add_argument('--baseline', action='store_true', help='Verify premature closure on the previous release')
args = parser.parse_args()
sys.path[:0] = [str(p.resolve()) for p in (args.source, args.runtime) if p]

from after_sales import AfterSales
from commerce_catalog import CommerceCatalog
from commerce_errors import CommerceError
from commerce_queries import order_service_summary
from engine import Shop


owner = 'CUST001'
order_id = 'CO-1007'
catalog = CommerceCatalog(Shop(args.runtime / 'data/facts.json'))
application = dict(order_id=order_id, line_id='L1', kind='exchange', opened=True, reason='质量换货')


def transition(store, claim, action, **fields):
    return store.transition(claim['id'], dict(action=action, expected_revision=claim['revision'],
                                              note='核对本次模拟履约凭据', request_id=action, **fields))


def receive(store, key, quantity, received=None, kind='exchange'):
    claim = store.create(owner, dict(application, quantity=quantity, request_id=key, kind=kind, opened=False))[0]
    approved = transition(store, claim, 'approve', **({'quality_verified': True} if kind == 'exchange' else {}))
    handoff = store.record_handoff(owner, claim['id'], dict(expected_revision=approved['revision'],
                                    request_id='handoff', mode='courier', carrier='顾客托运', tracking='INBOUND-7777'))
    count = quantity if received is None else received
    claim = transition(store, handoff, 'receive', quantity_received=count)
    if count < quantity:
        claim = transition(store, claim, 'finalize_receipt', remaining_not_returning=True)
    return claim


def snapshot(store):
    with closing(sqlite3.connect(store.path)) as db:
        return dict(claims=db.execute('SELECT status,quantity,received_quantity FROM as_claims ORDER BY rowid').fetchall(),
                    ledger=db.execute('SELECT kind,quantity,amount_cents FROM as_ledger ORDER BY rowid').fetchall(),
                    actions=[r[0] for r in db.execute('SELECT action FROM as_events ORDER BY rowid')])


def denied(code, call):
    try:
        call()
    except CommerceError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(f'expected {code}')


def dispatch(store, claim, tracking='DEMO-REPLACE-7'):
    return transition(store, claim, 'dispatch_replacement', carrier='模拟速运', tracking=tracking)


def confirm(store, claim):
    return transition(store, claim, 'confirm_replacement_delivery', delivery_confirmed=True)


def race(calls):
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        futures = [pool.submit(fn) for fn in calls]
        successes, conflicts = [], []
        for f in futures:
            try:
                successes.append(f.result())
            except CommerceError as exc:
                conflicts.append(exc.code)
    return successes, conflicts


def baseline(store):
    received = receive(store, 'baseline', 2)
    closed = transition(store, received, 'complete')
    result = snapshot(store)
    assert closed['status'] == 'completed' and result['ledger'] == [('exchange', 2, 0)]
    assert store.operator_detail(closed['id'])['allowed_actions'] == []
    return result


def verify(store):
    first = receive(store, 'first', 2, 1)
    denied('replacement_delivery_required', lambda: transition(store, first, 'complete'))
    denied('invalid_transition', lambda: confirm(store, first))
    denied('tracking_in_use', lambda: dispatch(store, first, 'inbound-7777'))
    original = catalog.get_order(owner, order_id)['tracking']
    if original:
        denied('tracking_in_use', lambda: dispatch(store, first, original))
    denied('invalid_request', lambda: dispatch(store, first, 'x'))
    denied('invalid_request', lambda: transition(store, first, 'dispatch_replacement', carrier='模拟',
                                                tracking='SIM-1010', quantity_received=2))
    assert 'dispatch_replacement' in store.operator_detail(first['id'])['allowed_actions']
    assert 'complete' not in store.operator_detail(first['id'])['allowed_actions']
    rows, conflicts = race([lambda: dispatch(store, first), lambda: dispatch(store, first)])
    assert rows[0] == rows[1] and not conflicts
    shipped = rows[0]
    assert (shipped['status'], shipped['ledger']) == ('replacement_shipped', [])
    parcel = shipped['replacement_shipment']
    assert (parcel['tracking'], parcel['carrier'], parcel['quantity'], parcel['delivered_at']) == (
        'DEMO-REPLACE-7', '模拟速运', 1, None)
    assert 'delivered_at' in parcel and parcel['dispatched_at']
    assert store.list(owner)[0]['replacement_shipment'] == parcel
    assert store.operator_list('replacement_shipped')[0]['id'] == first['id'] and not store.operator_list('received')
    assert set(store.operator_detail(first['id'])['allowed_actions']) == {
        'confirm_replacement_delivery', 'correct_replacement_tracking', 'void_unshipped_replacement'}
    assert order_service_summary(catalog, store, owner, order_id)['after_sales']['active_count'] == 1
    denied('invalid_request', lambda: transition(store, shipped, 'confirm_replacement_delivery', delivery_confirmed=False))
    denied('invalid_request', lambda: transition(store, shipped, 'confirm_replacement_delivery', delivery_confirmed=1))
    denied('invalid_transition', lambda: transition(store, shipped, 'complete'))
    denied('invalid_transition', lambda: transition(store, shipped, 'reject'))
    denied('not_found', lambda: store.detail('CUST002', shipped['id']))
    assert store.quote(owner, dict(application, quantity=1))['available_quantity'] == 0
    assert (shipped['quantity'], shipped['received_quantity']) == (2, 1)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute("""CREATE TRIGGER refuse_ledger BEFORE INSERT ON as_ledger
                      BEGIN SELECT RAISE(ABORT,'injected ledger failure'); END""")
    try:
        confirm(store, shipped)
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError('ledger failure did not propagate')
    assert store.detail(owner, shipped['id']) == shipped
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute('DROP TRIGGER refuse_ledger')
    store = AfterSales(store.path, catalog)
    assert dispatch(store, first) == shipped
    rows, conflicts = race([lambda: confirm(store, shipped), lambda: confirm(store, shipped)])
    assert rows[0] == rows[1] and not conflicts
    done = rows[0]
    assert done['status'] == 'completed' and done['replacement_shipment']['delivered_at']
    assert store.operator_list('replacement_shipped') == [] and not store.operator_detail(done['id'])['allowed_actions']
    assert snapshot(store)['ledger'] == [('exchange', 1, 0)]
    assert (order_service_summary(catalog, store, owner, order_id)['payment']['net_paid_cents'],
            store.quote(owner, dict(application, quantity=1))['available_quantity']) == (9300, 1)
    second = receive(store, 'second', 1)
    denied('tracking_in_use', lambda: dispatch(store, second, 'demo-replace-7'))
    assert store.detail(owner, second['id']) == second
    return dict(shipped=shipped['status'], partial_shipment=parcel, settled=snapshot(store))


def verify_concurrent_parcels(store):
    a, b = [receive(store, key, 1) for key in ('claim-a', 'claim-b')]
    successes, errors = race([lambda: dispatch(store, a, 'SIM-WAYBILL-1'), lambda: dispatch(store, b, 'sim-waybill-1')])
    assert len(successes) == 1 and errors == ['tracking_in_use']
    assert len(store.operator_list('replacement_shipped')) == len(store.operator_list('received')) == 1
    assert not snapshot(store)['ledger']
    return dict(shipped=1, remaining_at_warehouse=1, conflict=errors[0])


def verify_directions(store):
    claim = receive(store, 'direction', 1)
    denied('tracking_in_use', lambda: dispatch(store, claim, 'demo-p31002'))
    sent = dispatch(store, claim, 'SIM-DIRECTION-1')
    for customer, order in ((owner, order_id), ('CUST002', 'CO-1002')):
        new = store.create(customer, dict(application, order_id=order, quantity=1, request_id='overlap'))[0]
        approved = transition(store, new, 'approve', quality_verified=True)
        handoff = dict(mode='courier', carrier='模拟快递', tracking='sim-direction-1',
                       expected_revision=approved['revision'], request_id='cross-direction')
        if customer == owner:
            denied('tracking_in_use', lambda: store.record_handoff(customer, new['id'], handoff))
        else:
            # The buyer's unverified declaration must not reveal whether another customer owns a tracking number.
            registered = store.record_handoff(customer, new['id'], handoff)
            denied('tracking_in_use', lambda: transition(store, registered, 'receive'))
            corrected = store.record_handoff(customer, new['id'], dict(handoff, expected_revision=registered['revision'],
                                              request_id='corrected', tracking='SIM-INBOUND-2'))
            assert transition(store, corrected, 'receive')['status'] == 'received'
    assert store.detail(owner, claim['id']) == sent
    return dict(imported_cross_order_blocked=True, owner_mixup_blocked=True, foreign_return_validated_by_operator=True)


def verify_restore(store):
    from commerce_access import CustomerAccess
    from commerce_backup import restore, snapshot as backup
    from support import Tickets

    folder = store.path.parent
    paths = {'commerce.sqlite3': store.path, 'support.sqlite3': folder / 'support.sqlite3',
             'commerce-access.sqlite3': folder / 'commerce-access.sqlite3'}
    Tickets(paths['support.sqlite3'])
    CustomerAccess(paths['commerce-access.sqlite3'], catalog.customer_ids)
    received = receive(store, 'backup-exchange', 1)
    sent = dispatch(store, received)
    bundle = backup(paths, folder / 'bundle')
    restored = AfterSales(restore(bundle, folder / 'restored') / 'commerce.sqlite3', catalog)
    assert restored.detail(owner, received['id']) == sent
    assert dispatch(restored, received) == sent and not snapshot(restored)['ledger']
    confirmed = confirm(restored, sent)
    assert confirmed['replacement_shipment']['delivered_at'] and snapshot(restored)['ledger'] == [('exchange', 1, 0)]
    assert not snapshot(store)['ledger']
    return dict(restored_in_transit=True, settled_once_after_restore=True)


def verify_legacy(store):
    received = receive(store, 'old-exchange', 1)
    # Simulate the previous release at its final (settled) revision. No shipment record existed then.
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute('DROP TABLE as_replacement_shipments')
        db.execute("""UPDATE as_claims SET status='completed',revision=revision+1 WHERE id=?""", (received['id'],))
        db.execute("""INSERT INTO as_events(claim_id,revision,actor,action,from_status,to_status,note,at)
                      VALUES (?,?,'operator','complete','received','completed',?,?)""",
                   (received['id'], received['revision']+1, '旧版模拟结算', received['updated_at']))
        db.execute("""INSERT INTO as_ledger VALUES (?,'exchange',1,0,?)""", (received['id'], received['updated_at']))
    old = snapshot(store)
    upgraded = AfterSales(store.path, catalog)
    detail = upgraded.detail(owner, received['id'])
    assert detail['legacy_exchange_unverified'] and 'replacement_shipment' not in detail
    assert snapshot(upgraded) == old and detail['status'] == 'completed'
    assert not upgraded.operator_detail(received['id'])['allowed_actions']
    denied('invalid_transition', lambda: confirm(upgraded, detail))
    assert upgraded.quote(owner, dict(application, quantity=1))['available_quantity'] == 1
    regular = receive(upgraded, 'regular', 1, kind='return')
    denied('not_an_exchange', lambda: dispatch(upgraded, regular))
    assert transition(upgraded, regular, 'complete')['ledger'][0]['amount_cents'] == 4650
    return dict(legacy_exchange_unverified=True, legacy_ledger=old['ledger'], regular_refund_cents=4650)


with TemporaryDirectory(prefix='shopfaq-exchange-') as temp:
    def fresh(key):
        return AfterSales(Path(temp) / (key + '.sqlite3'), catalog)
    result = ({'baseline': baseline(fresh('baseline'))} if args.baseline else
              {'delivery': verify(fresh('delivery')), 'concurrency': verify_concurrent_parcels(fresh('tracking')),
               'directions': verify_directions(fresh('directions')), 'upgrade': verify_legacy(fresh('legacy')),
               'backup': verify_restore(fresh('resume'))})
    print(json.dumps(result, indent=2, ensure_ascii=False))
