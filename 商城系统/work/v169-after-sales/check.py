"""Exercise true SQLite create, quote, and cancellation across shop snapshots."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import argparse
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace


WORK=Path(__file__).resolve().parents[1]
SITE=WORK/'v133-astra-compiled-source-runtime/shopfaq'
PATCH=Path(__file__).with_name('after_sales.py')
if not SITE.is_dir():
    SITE=WORK/'v168-runtime/cold/work/v133-astra-compiled-source-runtime/shopfaq'
sys.path[:0] = [str(SITE), str(WORK/'v169-runtime')]
from commerce_errors import CommerceError
from commerce_catalog import CommerceCatalog
from commerce_queries import order_service_summary
from engine import Shop as RuntimeShop
from initial_store_orders import claim_record


def load(path):
    spec=importlib.util.spec_from_file_location(path.stem,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.AfterSales


class Shop:
    as_of='2026-11-10'

    def active_policies(self, day):
        return {'r':dict(topic='return',fields=dict(days=7,requires_unopened=False))}


class Catalogue:
    shop=Shop()

    def get_order(self, customer, order_id):
        if customer!='CUST001' or order_id!='CO-1001':
            raise CommerceError(404,'not_found','找不到对应记录。')
        latest=self.shop.as_of
        days=[('2026-11-08',1),('2026-11-18',1)]
        parcels=[dict(id=f'PK-{i}',direction='outbound',events=[dict(status='承运商记录妥投',date=day)],
                      items=[dict(line_id='L1',quantity=count)]) for i,(day,count) in enumerate(days) if day<=latest]
        return dict(id=order_id,paid=True,paid_cents=6000,status='已签收',signed_on='2026-11-18',
                    lines=[dict(line_id='L1',product_id='SKU1',quantity=2,paid_unit_cents=3000)],parcels=parcels)


PAYLOAD=dict(order_id='CO-1001',line_id='L1',opened=False,kind='return',quantity=1)


def create(store,n):
    return store.create('CUST001',dict(PAYLOAD,reason='模拟退货',request_id=f'return-{n}'))


def baseline(after_sales,root):
    catalog=Catalogue()
    catalog.shop.as_of='2026-11-10'
    store=after_sales(root/'old.sqlite',catalog)
    claim,_=create(store,1)
    catalog.shop.as_of='2026-11-20'
    quote=store.quote('CUST001',PAYLOAD)
    assert claim['as_of']=='2026-11-10' and quote['eligible'] is False
    assert quote['available_quantity']==0 and 'quantity_exceeded' in quote['reason_codes']
    return quote['reason_codes']


def candidate(after_sales,root,legacy=None):
    for migrated in (False,True):
        catalog=Catalogue()
        catalog.shop.as_of='2026-11-10'
        filename=root/f'fixture-{migrated}.sqlite'
        store=(legacy if migrated and legacy else after_sales)(filename,catalog)
        first,reserved=create(store,1)
        assert reserved
        if migrated:
            # Exercise old stored records even when running the new ZIP alone.
            with closing(sqlite3.connect(filename)) as db, db:
                row=db.execute('SELECT snapshot FROM as_claims WHERE id=?',(first['id'],)).fetchone()
                snapshot=json.loads(row[0]);snapshot.pop('parcel_allocations',None)
                db.execute('UPDATE as_claims SET snapshot=? WHERE id=?',(json.dumps(snapshot),first['id']))
        else:
            assert first['parcel_allocations']==[dict(signed_on='2026-11-08',quantity=1)]
        catalog.shop.as_of='2026-11-20'
        store=after_sales(filename,catalog)
        quote=store.quote('CUST001',PAYLOAD)
        assert quote['eligible'] and quote['available_quantity']==1 and quote['refund_cents']==3000
        assert quote['parcel_allocations']==[dict(signed_on='2026-11-18',quantity=1)] and quote['deadline']=='2026-11-25'
        if migrated:
            assert store.detail('CUST001',first['id'])['as_of']=='2026-11-10'

        def apply(n):
            try:
                return create(store,n)
            except CommerceError as error:
                assert error.status==409
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(apply,(2,3)))
        assert sum(row is not None for row in results)==1
        second,_=next(row for row in results if row is not None)
        assert second['parcel_allocations']==quote['parcel_allocations']
        assert store.quote('CUST001',PAYLOAD)['available_quantity']==0
        store.cancel('CUST001',first['id'],{'expected_revision':1,'request_id':'cancel-1'})
        assert store.quote('CUST001',PAYLOAD)['available_quantity']==0  # expired later independently of cancellation
        store.cancel('CUST001',second['id'],{'expected_revision':1,'request_id':'cancel-2'})
        assert store.quote('CUST001',PAYLOAD)['available_quantity']==1
        catalog.shop.as_of='2026-11-25'
        assert store.quote('CUST001',PAYLOAD)['eligible']
        catalog.shop.as_of='2026-11-26'
        expired=store.quote('CUST001',PAYLOAD)
        assert not expired['eligible'] and 'outside_window' in expired['reason_codes']
        try:
            store.quote('CUST002',PAYLOAD)
        except CommerceError as error:
            assert error.status==404
        else:
            raise AssertionError('Cross-owner data was exposed')


def withdrawal_and_staff_review(after_sales, root):
    def approve(store, claim):
        return store.transition(claim['id'], dict(action='approve', expected_revision=1,
                                request_id='approval', note='批准后待交接'))

    def reject(action, code):
        try:
            action()
        except CommerceError as error:
            assert error.code == code, (error.code, code)
        else:
            raise AssertionError(f'Expected {code}')

    catalog = Catalogue()
    catalog.shop.as_of = '2026-11-20'
    owner = 'CUST001'
    db_path = root/'withdrawal.sqlite'
    store = after_sales(db_path, catalog)
    claim = approve(store, create(store, 1)[0])
    claim_id = claim['id']
    request = dict(expected_revision=claim['revision'], request_id='approved-withdrawal')
    assert claim['customer_can_cancel'] and store.quote(owner, PAYLOAD)['available_quantity'] == 0
    reject(lambda: store.cancel('CUST002', claim_id, request), 'not_found')
    assert store.cancel(owner, claim_id, request)['status'] == 'cancelled'
    store = after_sales(db_path, catalog)
    replay = store.cancel(owner, claim_id, request)
    assert [step['action'] for step in replay['timeline']] == ['create', 'approve', 'cancel']
    assert not replay['ledger'] and not replay['customer_can_cancel']
    buyer_view = claim_record(store.for_order(owner, PAYLOAD['order_id'], include_requests=True)[0])
    assert buyer_view['status'] == 'withdrawn' and buyer_view['reserved_quantity'] == 0
    reject(lambda: store.cancel(owner, claim_id, dict(request, note='另一撤销原因')), 'idempotency_conflict')
    quote = store.quote(owner, PAYLOAD)
    assert quote['eligible'] and quote['available_quantity'] == 1 and quote['refund_cents'] == 3000

    for operation in ('handoff', 'receive'):
        store = after_sales(root/f'race-{operation}.sqlite', catalog)
        other = after_sales(store.path, catalog)
        claim = approve(store, create(store, 1)[0])
        claim_id = claim['id']
        revision = claim['revision']
        request = dict(expected_revision=revision, request_id='race-withdrawal')

        def move():
            if operation == 'handoff':
                return other.record_handoff(owner, claim_id, dict(mode='dropoff', expected_revision=revision,
                                                                  request_id='race-handoff'))
            return other.transition(claim_id, dict(action='receive', expected_revision=revision,
                                                    request_id='race-receipt', note='仓库确认收到'))

        outcomes = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            withdrawal = pool.submit(store.cancel, owner, claim_id, request)
            movement = pool.submit(move)
            for task in (withdrawal, movement):
                try:
                    outcomes.append(task.result())
                except CommerceError as error:
                    assert error.code == 'revision_conflict'
        assert len(outcomes) == 1
        record = store.detail(owner, claim_id)
        assert record['revision'] == revision + 1 and not record['ledger']
        assert len(record['timeline']) == 3 and not record['customer_can_cancel']
        if record['status'] != 'cancelled':
            reject(lambda: store.cancel(owner, claim_id, dict(expected_revision=record['revision'], request_id='late')),
                   'return_already_handed_off' if operation == 'handoff' else 'invalid_transition')
        assert store.quote(owner, PAYLOAD)['available_quantity'] == (1 if record['status'] == 'cancelled' else 0)

    store = after_sales(root/'handoff-review.sqlite', catalog)
    claim = approve(store, create(store, 1)[0])
    claim_id = claim['id']
    resolution = dict(action='close_unshipped', note='经核对确认未交寄或交回，仓库无收货记录。',
                      expected_revision=claim['revision'], request_id='staff-review', return_not_handed_off=True)
    assert 'close_unshipped' not in store.operator_detail(claim_id)['allowed_actions']
    reject(lambda: store.transition(claim_id, resolution), 'no_handoff_to_review')
    handoff = dict(mode='dropoff', expected_revision=claim['revision'], request_id='mistaken-handoff')
    claim = store.record_handoff(owner, claim_id, handoff)
    resolution['expected_revision'] = claim['revision']
    assert 'close_unshipped' in store.operator_detail(claim_id)['allowed_actions']
    reject(lambda: store.transition(claim_id, dict(resolution, return_not_handed_off=False)),
           'handoff_verification_required')
    reject(lambda: store.transition(claim_id, dict(resolution, return_not_handed_off=1)),
           'handoff_verification_required')
    closed = store.transition(claim_id, resolution)
    assert closed['status'] == 'cancelled' and closed['ledger'] == []
    assert closed['return_handoff'] == claim['return_handoff']
    assert closed['timeline'][-1]['action'] == 'close_unshipped' and closed['timeline'][-1]['actor'] == 'operator'
    assert store.quote(owner, PAYLOAD)['available_quantity'] == 1
    store = after_sales(store.path, catalog)
    assert store.transition(claim_id, resolution) == closed
    assert store.record_handoff(owner, claim_id, handoff) == closed
    reject(lambda: store.transition(claim_id, dict(resolution, note='更改已确认的处理说明')), 'idempotency_conflict')
    assert store.detail(owner, claim_id) == closed
    buyer_view = claim_record(store.for_order(owner, PAYLOAD['order_id'], include_requests=True)[0])
    assert buyer_view['status'] == 'cancelled' and buyer_view['reserved_quantity'] == 0
    assert buyer_view['return_handoff']['mode'] == 'counter'
    assert buyer_view['timeline'][-1]['note'] == resolution['note']

    second = approve(store, create(store, 2)[0])
    second_id = second['id']
    second = store.record_handoff(owner, second_id, dict(handoff, request_id='real-handoff'))
    received = store.transition(second_id, dict(action='receive', expected_revision=second['revision'],
                                request_id='real-receipt', note='仓库核实已收货。'))
    reject(lambda: store.transition(second_id, dict(resolution, expected_revision=second['revision'])), 'revision_conflict')
    reject(lambda: store.transition(second_id, dict(resolution, expected_revision=received['revision'])), 'invalid_transition')
    assert store.quote(owner, PAYLOAD)['available_quantity'] == 0 and not store.detail(owner, second_id)['ledger']


def partial_receipts(after_sales, root):
    owner = 'CUST001'
    catalogue = CommerceCatalog(RuntimeShop(SITE/'data'/'facts.json'))
    application = dict(PAYLOAD, order_id='CO-1007', quantity=2)

    def step(store, claim, action, **values):
        return store.transition(claim['id'], dict(action=action, expected_revision=claim['revision'],
                                request_id=f'{action}-{claim["revision"]}', note='实收件数核对', **values))

    def reject(action, code):
        try:
            action()
        except CommerceError as error:
            assert error.code == code, (error.code, code)
        else:
            raise AssertionError(f'Expected {code}')

    def start(store, payload):
        claim, created = store.create(owner, dict(payload, reason='申请两件退货', request_id='two-unit-claim'))
        assert created
        return step(store, claim, 'approve')

    db_path = root/'partial-receipt.sqlite3'
    store = after_sales(db_path, catalogue)
    approved = start(store, application)
    reject(lambda: step(store, approved, 'receive'), 'receipt_quantity_required')
    reject(lambda: step(store, approved, 'receive', quantity_received=3), 'receipt_quantity_exceeded')
    reject(lambda: step(store, approved, 'receive', quantity_received=True), 'invalid_request')
    first = step(store, approved, 'receive', quantity_received=1)
    assert first['status'] == 'approved' and first['received_quantity'] == 1 and not first['ledger']
    assert first['timeline'][-1]['quantity_received'] == 1 and not first['customer_can_cancel']
    reject(lambda: step(store, first, 'complete'), 'invalid_transition')
    reject(lambda: store.cancel(owner, first['id'], {'expected_revision': first['revision']}), 'return_already_received')
    reject(lambda: step(store, first, 'finalize_receipt'), 'remaining_verification_required')
    assert not store.quote(owner, dict(application, quantity=1))['eligible']
    store = after_sales(db_path, catalogue)
    assert step(store, approved, 'receive', quantity_received=1) == first
    closed = step(store, first, 'finalize_receipt', remaining_not_returning=True)
    assert closed['status'] == 'received' and not closed['ledger']
    settled = step(store, closed, 'complete')
    entry = settled['ledger'][0]
    assert (entry['quantity'], entry['amount_cents'], settled['quantity']) == (1, 4650, 2)
    assert step(store, closed, 'complete') == settled
    summary = order_service_summary(catalogue, store, owner, application['order_id'])
    assert (summary['payment']['mock_refunded_cents'], summary['payment']['net_paid_cents']) == (4650, 4650)
    available = store.quote(owner, dict(application, quantity=1))
    assert available['eligible'] and (available['available_quantity'], available['available_refund_cents']) == (1, 4650)

    store = after_sales(root/'two-receipts.sqlite3', catalogue)
    approved = start(store, application)
    first = step(store, approved, 'receive', quantity_received=1)
    fully_received = step(store, first, 'receive', quantity_received=1)
    reject(lambda: step(store, first, 'finalize_receipt', remaining_not_returning=True), 'revision_conflict')
    assert fully_received['status'] == 'received' and fully_received['received_quantity'] == 2
    settled = step(store, fully_received, 'complete')
    assert (settled['ledger'][0]['quantity'], settled['ledger'][0]['amount_cents']) == (2, 9300)

    class TwoParcels(Catalogue):
        def get_order(self, customer, order_id):
            order = super().get_order(customer, order_id)
            order['parcels'][0]['events'][0]['date'] = '2026-11-17'
            return order

    parcels = TwoParcels()
    parcels.shop.as_of = '2026-11-20'
    store = after_sales(root/'split-receipts.sqlite3', parcels)
    approved = start(store, dict(PAYLOAD, quantity=2))
    first = step(store, approved, 'receive', quantity_received=1)
    closed = step(store, first, 'finalize_receipt', remaining_not_returning=True)
    step(store, closed, 'complete')
    assert store.quote(owner, PAYLOAD)['parcel_allocations'] == [{'signed_on': '2026-11-17', 'quantity': 1}]

    db_path = root/'legacy-received.sqlite3'
    store = after_sales(db_path, catalogue)
    approved = start(store, dict(application, quantity=1))
    received = step(store, approved, 'receive')
    with closing(sqlite3.connect(db_path)) as db, db:
        if 'held_quantity' in {row[1] for row in db.execute('PRAGMA table_info(as_claims)')}:
            db.execute('ALTER TABLE as_claims DROP COLUMN held_quantity')
        db.execute('ALTER TABLE as_claims DROP COLUMN received_quantity')
    migrated = after_sales(db_path, catalogue)
    assert migrated.detail(owner, received['id']) == received
    assert step(migrated, received, 'complete')['ledger'][0]['amount_cents'] == 4650


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path)
    p.add_argument('--candidate',type=Path,default=PATCH if PATCH.is_file() else SITE/'after_sales.py')
    args=p.parse_args()
    old=load(args.baseline) if args.baseline else None
    with TemporaryDirectory() as t:
        report=dict(baseline_reason=baseline(old,Path(t)) if old else None)
        candidate(load(args.candidate),Path(t),old)
        withdrawal_and_staff_review(load(args.candidate),Path(t))
        partial_receipts(load(args.candidate),Path(t))
        report.update(persisted_and_legacy=True,concurrent_one_unit=True,cancel_cohort=True,cutoff_inclusive=True,
                      cross_owner_blocked=True,approved_withdrawal_releases_reservation=True,
                      withdrawal_replay_after_restart=True,withdrawal_handoff_and_receipt_races=True,
                      operator_handoff_review_is_status_scoped=True,review_closure_keeps_history_and_frees_units=True,
                      storefront_distinguishes_merchant_closure=True,
                      closed_handoff_replay_after_restart=True,review_closure_blocked_after_warehouse_receipt=True,
                      partial_receipt_cannot_settle_early=True,partial_refund_releases_exact_units_and_amount=True,
                      consecutive_receipts_are_bounded=True,partial_refund_preserves_split_allocation=True,
                      legacy_received_quantity_migrated=True)
    print(json.dumps(report,ensure_ascii=False))
