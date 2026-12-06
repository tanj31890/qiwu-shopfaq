"""Exercise replacement waybill recovery through an extracted release and its SQLite database."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from copy import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


BASE = '/api/commerce'
CLAIMS = BASE + '/after-sales/claims'
OPS = BASE + '/operator/claims'
CORRECT = 'correct_replacement_tracking'
VOID = 'void_unshipped_replacement'
RECEIPT = 'confirm_replacement_delivery'


@contextmanager
def running(release, fixture):
    work = release / 'work'
    site = work / 'v133-astra-compiled-source-runtime/shopfaq'
    root = fixture.root
    command = [sys.executable, '-B', '-X', 'utf8', str(work / 'v169-runtime/host.py'),
               str(root / 'events.jsonl'), '--port', '0', '--commerce-api', '--catalogue-profile',
               'native-catalogue-profile.json', '--public-scope-certificates', '--state-mode', 'verified',
               '--results', str(root / 'results'), '--support-db', str(root / 'tickets.sqlite3'),
               '--commerce-db', str(root / 'commerce.sqlite3'), '--commerce-access-db', str(root / 'sessions.sqlite3'),
               '--operator-ui']
    with (root / 'server.log').open('w+', encoding='utf8') as log:
        proc = subprocess.Popen(command, cwd=site, env=dict(os.environ, SHOPFAQ_OPERATOR_KEY=fixture.operator_key,
                                HF_HUB_OFFLINE='1'), stdout=subprocess.PIPE, stderr=log, encoding='utf8')
        try:
            for line in proc.stdout:
                if line.startswith('Local portal http://127.0.0.1:'):
                    yield line.split()[-1]
                    return
            log.seek(0)
            raise RuntimeError(log.read()[-3000:])
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=15)
            proc.stdout.close()


class Client:
    def __init__(self, url, fixture):
        self.url = url
        self.fixture = fixture

    def request(self, path, payload=None, token=None, operator=False, status=200):
        actual, result = self.fixture.request(self.url, path, payload, token=token, operator=operator)
        assert actual == status, (actual, status, path, result)
        return result.get('claim', result)

    def step(self, row, action, *, status=200, key=None, **fields):
        return self.request(f"{OPS}/{row['id']}/transition", dict(action=action, expected_revision=row['revision'],
                            request_id=key or f"{action}-{row['revision']}", note='模拟仓库与承运交接记录已核对',
                            **fields), operator=True, status=status)

    def start(self, key, owner='a', order='CO-1007', quantity=1):
        claim = self.request(CLAIMS, dict(order_id=order, line_id='L1', kind='exchange', opened=True,
                             quantity=quantity, reason='模拟质量换货', request_id=key),
                             token=getattr(self.fixture, owner), status=201)
        return self.step(claim, 'approve', quality_verified=True)

    def dispatch(self, row, tracking, **opts):
        return self.step(row, 'dispatch_replacement', carrier='模拟快递', tracking=tracking, **opts)

    def detail(self, row):
        return self.request(f"{OPS}/{row['id']}", operator=True)

    def assert_buyer_detail(self, operator_claim, token):
        buyer_claim = self.request(f"{CLAIMS}/{operator_claim['id']}", token=token)
        assert 'product_detail' not in buyer_claim
        shared = dict(operator_claim)
        product = shared.pop('product_detail', None)
        if product is not None:
            assert (product['order_id'], product['line_id']) == (shared['order_id'], shared['line_id'])
        assert buyer_claim == shared

    def correct(self, row, tracking, **changes):
        fields = dict(carrier='模拟速运', tracking=tracking, previous_tracking=row['replacement_shipment']['tracking'],
                      same_parcel_verified=True)
        return self.step(row, CORRECT, **(fields | changes))

    def void(self, row, **changes):
        fields = dict(previous_tracking=row['replacement_shipment']['tracking'], not_dispatched_verified=True)
        return self.step(row, VOID, **(fields | changes))


def query(fixture, sql, *params):
    with closing(sqlite3.connect(fixture.root / 'commerce.sqlite3')) as db, db:
        return db.execute(sql, params).fetchall()


def baseline(client):
    approved = client.start('baseline', quantity=2)
    shipped = client.dispatch(client.step(approved, 'receive', quantity_received=2), 'SIM-VOID-OLD')
    allowed = client.detail(shipped)['allowed_actions']
    assert allowed == [RECEIPT]
    corrected = client.correct(shipped, 'SIM-REAL-1', status=400)
    voided = client.void(shipped, status=400)
    resend = client.dispatch(shipped, 'SIM-REAL-1', status=409)
    assert client.detail(shipped)['revision'] == shipped['revision']
    rows = query(client.fixture, 'SELECT tracking,quantity,delivered_at FROM as_replacement_shipments')
    ledger = query(client.fixture, 'SELECT kind,quantity,amount_cents FROM as_ledger')
    assert rows == [('SIM-VOID-OLD', 2, None)] and not ledger
    return dict(order='CO-1007/L1', allowed_actions=allowed, correction_http=[400, corrected],
                void_http=[400, voided], second_dispatch_http=[409, resend], status=shipped['status'],
                sqlite_shipments=rows, sqlite_ledger=ledger)


def verify(client, seeded, release):
    from commerce_access import CustomerAccess
    from commerce_backup import restore, snapshot

    fixture = client.fixture
    first = seeded or client.dispatch(client.step(client.start('current'), 'receive'), 'SIM-ORIGINAL-1')
    assert client.detail(first)['replacement_shipment'] == first['replacement_shipment']
    assert set(client.detail(first)['allowed_actions']) == {RECEIPT, CORRECT, VOID}
    second = client.start('cross-order', owner='b', order='CO-1002')
    inbound = dict(mode='courier', carrier='模拟退件', tracking='SIM-RETURN-2',
                   expected_revision=second['revision'], request_id='handoff')
    second = client.request(f"{CLAIMS}/{second['id']}/handoff", inbound, fixture.b)
    second = client.step(second, 'receive')
    second = client.dispatch(second, 'SIM-OTHER-ORDER')
    for unavailable in ('sim-other-order', 'sim-return-2', 'demo-p31002'):
        assert client.correct(first, unavailable, status=409)['code'] == 'tracking_in_use'
    for proof in (False, 1, None):
        assert client.correct(first, 'SIM-CORRECTED', same_parcel_verified=proof, status=400)['code'] == 'invalid_request'
        assert client.void(first, not_dispatched_verified=proof, status=400)['code'] == 'invalid_request'
    assert client.correct(first, 'SIM-CORRECTED', previous_tracking='SIM-WRONG', status=409)['code'] == 'tracking_mismatch'
    assert client.correct(first, first['replacement_shipment']['tracking'], carrier='模拟快递', status=409)['code'] == 'shipment_unchanged'
    assert client.request(f"{OPS}/{first['id']}/transition", dict(action=VOID), token=fixture.a, status=403)['code'] == 'forbidden'
    assert client.request(f"{CLAIMS}/{first['id']}", token=fixture.b, status=404)['code'] == 'not_found'
    query(fixture, """CREATE TRIGGER fail_waybill BEFORE INSERT ON as_events
                      WHEN NEW.action IN ('correct_replacement_tracking','void_unshipped_replacement')
                      BEGIN SELECT RAISE(ABORT, 'injected history failure'); END""")
    assert client.correct(first, 'SIM-CORRECTED', status=503)['code'] == 'storage_error'
    assert client.void(first, status=503)['code'] == 'storage_error'
    assert not query(fixture, 'SELECT * FROM as_replacement_history')
    client.assert_buyer_detail(first, fixture.a)
    query(fixture, 'DROP TRIGGER fail_waybill')

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.correct(first, 'SIM-CORRECTED'), range(2)))
    assert results[0] == results[1]
    corrected = results[0]
    assert corrected['status'] == 'replacement_shipped' and not corrected['ledger']
    original_parcel = first['replacement_shipment']
    assert corrected['replacement_shipment'] == dict(original_parcel, carrier='模拟速运', tracking='SIM-CORRECTED')
    event = corrected['timeline'][-1]
    assert (event['previous_tracking'], event['previous_carrier'], event['tracking'], event['carrier']) == (
        original_parcel['tracking'], original_parcel['carrier'], 'SIM-CORRECTED', '模拟速运')
    assert client.step(first, RECEIPT, delivery_confirmed=True, status=409)['code'] == 'revision_conflict'
    assert client.correct(first, 'SIM-DIFFERENT', status=409)['code'] == 'idempotency_conflict'
    assert client.correct(second, 'sim-original-1', status=409)['code'] == 'tracking_in_use'
    assert client.correct(second, 'sim-corrected', status=409)['code'] == 'tracking_in_use'
    carrier = client.correct(corrected, 'SIM-CORRECTED', carrier='模拟二号速运')
    assert carrier['replacement_shipment'] == dict(corrected['replacement_shipment'], carrier='模拟二号速运')
    client.assert_buyer_detail(carrier, fixture.a)

    with ThreadPoolExecutor(max_workers=2) as pool:
        replays = list(pool.map(lambda _: client.void(carrier), range(2)))
    assert replays[0] == replays[1]
    voided = replays[0]
    assert voided['status'] == 'received' and 'replacement_shipment' not in voided and not voided['ledger']
    assert voided['timeline'][-1]['previous_tracking'] == 'SIM-CORRECTED'
    assert client.step(voided, RECEIPT, delivery_confirmed=True, status=409)['code'] == 'invalid_transition'
    assert client.dispatch(voided, 'SIM-CORRECTED', status=409)['code'] == 'tracking_in_use'
    assert len(query(fixture, 'SELECT 1 FROM as_replacement_shipments WHERE claim_id=?', first['id'])) == 0
    assert query(fixture, 'SELECT COUNT(*) FROM as_ledger') == [(0,)]
    assert client.request(BASE + '/after-sales/quote', dict(order_id='CO-1007', line_id='L1', opened=True,
                          kind='exchange', quantity=1), token=fixture.a)['quote']['available_quantity'] == 1

    # Own historically used numbers are denied at intake. Other buyers learn nothing about their ownership.
    third = client.start('handoff-check')
    handoff = dict(inbound, expected_revision=third['revision'], tracking='sim-original-1')
    assert client.request(f"{CLAIMS}/{third['id']}/handoff", handoff, fixture.a, status=409)['code'] == 'tracking_in_use'
    third = client.request(f"{CLAIMS}/{third['id']}/handoff", dict(handoff, tracking='sim-other-order'), fixture.a)
    assert client.step(third, 'receive', status=409)['code'] == 'tracking_in_use'

    paths = {'commerce.sqlite3': fixture.root / 'commerce.sqlite3', 'support.sqlite3': fixture.root / 'tickets.sqlite3',
             'commerce-access.sqlite3': fixture.root / 'sessions.sqlite3'}
    bundle = snapshot(paths, fixture.root / 'backup')
    restored = restore(bundle, fixture.root / 'restored') / 'commerce.sqlite3'
    with closing(sqlite3.connect(restored)) as db:
        assert db.execute('SELECT carrier,tracking,quantity FROM as_replacement_history ORDER BY revision').fetchall() == [
            ('模拟快递', 'SIM-ORIGINAL-1', 1), ('模拟速运', 'SIM-CORRECTED', 1), ('模拟二号速运', 'SIM-CORRECTED', 1)]
        assert not db.execute('SELECT 1 FROM as_replacement_shipments WHERE claim_id=?', (first['id'],)).fetchall()
        assert not db.execute('SELECT 1 FROM as_ledger').fetchone()
    restored_fixture = copy(fixture)
    restored_fixture.root = restored.parent
    (restored.parent / 'support.sqlite3').rename(restored.parent / 'tickets.sqlite3')
    (restored.parent / 'commerce-access.sqlite3').rename(restored.parent / 'sessions.sqlite3')
    restored_fixture.a = CustomerAccess(restored.parent / 'sessions.sqlite3', {'CUST001', 'CUST002'}).issue('CUST001')['token']
    with running(release, restored_fixture) as restored_url:
        restored_client = Client(restored_url, restored_fixture)
        assert restored_client.request(f"{CLAIMS}/{first['id']}", token=fixture.a, status=401)['code'] == 'unauthorized'
        restored_client.assert_buyer_detail(voided, restored_fixture.a)
        assert restored_client.void(carrier) == voided
        assert restored_client.dispatch(voided, 'sim-original-1', status=409)['code'] == 'tracking_in_use'
        restored_sent = restored_client.dispatch(voided, 'SIM-RESTORED-1')
        # A receipt and a withdrawal from separate operator sessions must serialize.
        def finish(action, **fields):
            return restored_fixture.request(restored_url, f"{OPS}/{first['id']}/transition",
                                            dict(expected_revision=restored_sent['revision'], action=action,
                                                 request_id=action, note='模拟交接记录复核', **fields), operator=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            signed = pool.submit(finish, RECEIPT, delivery_confirmed=True)
            withdrawn = pool.submit(finish, VOID, previous_tracking='SIM-RESTORED-1', not_dispatched_verified=True)
            replies = [signed.result(), withdrawn.result()]
        assert sorted(code for code, _ in replies) == [200, 409]
        assert next(body['code'] for code, body in replies if code == 409) == 'revision_conflict'
        recovered = restored_client.detail(first)
        if recovered['status'] == 'received':
            assert not recovered['ledger'] and 'replacement_shipment' not in recovered
            recovered = restored_client.dispatch(recovered, 'SIM-RESTORED-2')
            recovered = restored_client.step(recovered, RECEIPT, delivery_confirmed=True)
        assert recovered['status'] == 'completed'
        assert query(restored_fixture, 'SELECT kind,quantity,amount_cents FROM as_ledger') == [('exchange', 1, 0)]
    assert query(fixture, 'SELECT COUNT(*) FROM as_ledger') == [(0,)]
    # Capture the HTTP status directly so either writer can win the global tracking race.
    shared = 'SIM-SHARED-1'
    def compete(row, action, fields):
        return fixture.request(client.url, f"{OPS}/{row['id']}/transition", dict(expected_revision=row['revision'],
                               request_id='cross-claim-race', action=action, note='模拟仓单核对', carrier='模拟',
                               tracking=shared, **fields), operator=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(compete, voided, 'dispatch_replacement', {})
        b = pool.submit(compete, second, CORRECT, dict(previous_tracking='SIM-OTHER-ORDER', same_parcel_verified=True))
        race = [a.result(), b.result()]
    assert sorted(code for code, _ in race) == [200, 409]
    assert next(reply['code'] for code, reply in race if code == 409) == 'tracking_in_use'
    sent = race[0][1]['claim'] if race[0][0] == 200 else client.dispatch(voided, 'SIM-REDISPATCHED')
    done = client.step(sent, RECEIPT, delivery_confirmed=True)
    assert client.step(sent, RECEIPT, delivery_confirmed=True) == done
    assert client.void(done, status=409)['code'] == 'invalid_transition'
    assert client.correct(done, 'SIM-AFTER-SIGNED', status=409)['code'] == 'invalid_transition'
    assert query(fixture, 'SELECT kind,quantity,amount_cents FROM as_ledger') == [('exchange', 1, 0)]
    return dict(legacy_shipped_database_upgraded=bool(seeded), blocked_wrong_order_and_direction=True,
                denied_buyer_writes=True, buyer_omitted_operator_product=True, rejected_unconfirmed_evidence=True,
                rollback_tested_for=[CORRECT, VOID],
                replayed_correction_and_void=True, historical_waybills_reserved=True, carrier_only_corrected=True,
                old_dispatch_time_preserved=True, void_restored_status=voided['status'], backup_history_rows=3,
                resumed_after_restore=True, concurrent_receipt_and_void_http=[200, 409],
                cross_order_race_http=sorted(code for code, _ in race), settled_sqlite=[['exchange', 1, 0]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--archive', type=Path)
    source.add_argument('--release', type=Path)
    parser.add_argument('--overlay', type=Path, help='Candidate after_sales.py to install only in the extracted copy')
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if args.overlay and not args.archive:
        parser.error('--overlay requires --archive for an isolated working copy')
    with TemporaryDirectory(prefix='wb-') as temp:
        folder = Path(temp)
        if args.archive:
            release = folder / 'pkg'
            with ZipFile(args.archive) as bundle:
                bundle.extractall(release)
        else:
            release = args.release.resolve()
        site = release / 'work/v133-astra-compiled-source-runtime/shopfaq'
        sys.path.insert(0, str(site))
        from verify_backend import Fixture
        state = folder / 'state'
        state.mkdir()
        fixture = Fixture(state)
        seeded = None
        if args.overlay:
            with running(release, fixture) as url:
                client = Client(url, fixture)
                seeded = client.dispatch(client.step(client.start('pre-upgrade'), 'receive'), 'SIM-ORIGINAL-1')
            shutil.copyfile(args.overlay, site / 'after_sales.py')
        with running(release, fixture) as url:
            client = Client(url, fixture)
            result = baseline(client) if args.baseline else verify(client, seeded, release)
        result['backend_sha256'] = hashlib.sha256((site / 'after_sales.py').read_bytes()).hexdigest()
        if args.archive:
            with args.archive.open('rb') as file:
                result['archive_sha256'] = hashlib.file_digest(file, 'sha256').hexdigest()
        report = json.dumps(result, ensure_ascii=False, indent=2)
        if args.report:
            args.report.write_text(report + '\n', encoding='utf8')
        print(report)


if __name__ == '__main__':
    main()
