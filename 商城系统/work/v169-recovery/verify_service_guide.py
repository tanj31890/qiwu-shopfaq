"""Evaluate frozen intents and exercise the authenticated read-only service guide."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from unicodedata import normalize


CONFIRMATION_SHA256 = '43409604e43de510d1256598a839c555885edda29b934bcd6fe18906b6aab1c5'
HISTORICAL_SHA256 = 'ad99545d051e9d2b8a18abdb1e9f1363389a54fcd2095706073f80de4071d0de'
RELEASE_PANEL_SHA256 = '88fb96e539e302a56fd01e60a992a8f278d0cd3d4e66df5a7290c2b830e30b39'
COMPOSITION_SHA256 = 'b49ffd6e83158e0dd095d6b53f4f8436b440b1cd97191daebe6a9e10c3659dd2'
LANES = ('eligibility', 'claim', 'settlement', 'parcel')


def classify_panel(path, signature, minimum, per_lane=0):
    from service_intent import classify_service_intent

    payload = path.read_bytes()
    assert sha256(payload).hexdigest() == signature, path
    rows = [json.loads(line) for line in payload.splitlines() if line.strip()]
    totals = Counter(row['label'] for row in rows)

    def grade(use_model):
        right, wrong, missed = Counter(), [], []
        for row in rows:
            expected = None if row['label'] == 'other' else row['label']
            prediction = classify_service_intent(row['text'], use_model=use_model)
            if prediction is not None and prediction == expected:
                right[expected] += 1
            elif prediction is not None:
                wrong.append(dict(row, prediction=prediction))
            elif expected is not None:
                missed.append(row)
        return dict(correct=sum(right.values()), false_routes=len(wrong), per_lane={lane:right[lane] for lane in LANES},
                    wrong=wrong, missed=missed)

    live = grade(True)
    rules_only = grade(False)
    failures = {row['text'] for row in live['missed'] + live['wrong']}
    learned = [row for row in rules_only['missed'] if row['text'] not in failures]
    return dict(sha256=signature, rows=len(rows), expected_counts=totals, confirmed=live, without_model=rules_only,
                learned_examples=learned,
                passes=live['correct'] >= minimum and not live['false_routes'] and min(live['per_lane'].values()) >= per_lane,
                bar=dict(min_correct=minimum, max_false_routes=0, min_correct_per_lane=per_lane))


def verify_partitions(paths):
    from fit_service_intent_model import dataset
    from service_intent_model import load_model

    training, development, provenance = dataset()
    assert load_model()['provenance'] == provenance
    used = {normalize('NFKC', text).strip() for text, _ in training + development}
    for path in paths:
        rows = [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]
        questions = {normalize('NFKC', row['text']).strip() for row in rows}
        assert len(questions) == len(rows) and not questions.intersection(used), path
        used.update(questions)
    return provenance


def http_check(release, scratch, learned_examples=()):
    from service_intent import classify_service_intent
    from verify_backend import Fixture

    recovery = str(release/'work/v169-recovery')
    prior = os.environ.get('PYTHONPATH')
    os.environ['PYTHONPATH'] = os.pathsep.join([recovery, *([prior] if prior else [])])
    fixture = Fixture(scratch)
    auth = 'CO-1101'
    guide = 'after-sales/service-guide'
    lookup = 'after-sales/line-service/'
    try:
        with fixture.running() as origin:
            def call(path, body=None, *, token=fixture.a, staff=False, expected=200):
                status, data = fixture.request(origin, '/api/commerce/'+path, body, token=token, operator=staff)
                assert status == expected, (path, status, expected, data)
                return data

            payload = dict(order_id=auth,line_id='L1',question='这件商品已经退回的款在账本里是多少？')
            call(guide, payload, token=None, expected=401)
            assert call(guide,payload,token=fixture.b,expected=404) == call(
                guide,dict(payload,order_id='CO-9999'),token=fixture.b,expected=404)
            call(guide, dict(payload,line_id='L99'), expected=404)
            call(guide, dict(payload,question=' '), expected=400)
            call(guide, dict(payload,question='查'*361), expected=400)
            call(guide, dict(payload,kind='return'), expected=400)
            for raw in ('查 CO-1102 的退款金额', '查 cＯ-９９９９ 的退款金额', '查 L2 商品行的退款到账没',
                        '查 SKU203 退款到账了吗', '帮我看闻滩晾衣翼架的退款金额',
                        '先查另一笔订单退款的实退金额', '查 O20260001 的退款金额',
                        '我女朋友那单的退款金额是多少？', '能查我舍友那一笔单子退了多少吗？',
                        '看看申请 0123456789ab0123456789ab01234567 处理到哪步了'):
                denied = call(guide, dict(payload, question=raw))
                assert denied['intent'] is None and denied['scope_confirmation_required'], (raw, denied)

            ticket = call('support/order-line-tickets', dict(order_id=auth,line_id='L1',issue='damage',
                          summary='外盒损坏，核实实际影响',confirmed=True,request_id='guide-ticket'),expected=201)['ticket']
            manual = call(f"operator/order-line-tickets/{ticket['id']}/review",dict(outcome='refund',quantity=1,
                          verified=True,request_id='guide-refund',note='确认一盒无需退回。'),staff=True)['decision']
            rack = call('after-sales/claims',dict(order_id=auth,line_id='L2',kind='return',opened=False,
                        quantity=1,reason='放不下这架',request_id='guide-rack'),expected=201)['claim']

            def state():
                with closing(sqlite3.connect((scratch/'commerce.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
                    return [db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                            for table in ('as_claims','as_events','as_ledger')]

            before = state()
            assert before == [2,2,1], before
            asks = {
                '处在申请窗口里，能退货吗？': 'eligibility',
                '我的退货申请现在审核到哪一步了？': 'claim',
                payload['question']: 'settlement',
                '这个包裹的快递运单显示到哪了？': 'parcel',
                '单位的报销申请可以什么时候审核？': None,
                '看看退款到账了吗，另外核对这件商品的物流到哪了。': None,
                '这件退货，仓库记了多少件？': None,
                '我想看刚才那条记了多少。': None,
                '朋友说我这单退款到账了，帮我核对明细。': 'settlement',
            }
            for text, wanted in asks.items():
                response = call(guide,dict(payload,question=text))
                assert response == dict(intent=wanted,scope={'order_id':auth,'line_id':'L1'}), (text,response)

            for text in ('这单有一笔退回来的款，想看最后在单子上记了多少。',
                         '那笔退回来的货款，我想对一下后台登记了多少。'):
                assert classify_service_intent(text, use_model=False) is None
                response = call(guide, dict(payload, question=text, explain=True))
                assert response == dict(scope={'order_id':auth,'line_id':'L1'}, intent='settlement',
                                        interpretation='learned'), (text, response)
            for text in ('如果申请通过，退回的款最后会记多少？',
                         '假如这单取消后，退回来的钱后台会登记多少？',
                         '退款还没有批，之后系统会记多少钱？'):
                assert classify_service_intent(text) is None
                response = call(guide, dict(payload, question=text))
                assert response == dict(scope={'order_id':auth,'line_id':'L1'}, intent=None,
                                        refund_estimate_requested=True), (text, response)

            learned = None
            for row in learned_examples:
                response = call(guide,dict(payload,question=row['text']))
                if response['intent'] == row['label']:
                    learned = row
                    break
                assert response.get('scope_confirmation_required'), response
            assert learned or not learned_examples

            assert call(lookup+auth+'/L1/claim')['claims'][0]['id'] == manual['claim_id']
            assert call(lookup+auth+'/L2/claim')['claims'][0]['id'] == rack['id']
            assert not call(lookup+auth+'/L3/claim')['claims']
            money = [call(lookup+auth+f'/L{num}/settlement') for num in (1,2,3)]
            assert [m['mock_refunded_cents'] for m in money] == [2390,0,0]
            assert all(m['bank_receipt_status'] == 'unverified' for m in money)
            call(lookup+auth+'/L1/claim',token=fixture.b,expected=404)
            call(lookup+auth+'/L1/settlement',token=None,expected=401)
            call(lookup+auth+'/L1/complete',expected=404)
            assert before == state()
        return dict(passed=True,private_scope_enforced=True,explicit_foreign_references_clarify=True,
                    four_live_intents=True,mixed_and_out_of_scope_offer_no_intent=True,
                    line_specific_claims=True,exact_refund_cents=[2390,0,0],bank_receipt_unverified=True,
                    guidance_and_reads_are_nonmutating=True, learned_route_live=learned)
    finally:
        if prior is None:
            os.environ.pop('PYTHONPATH', None)
        else:
            os.environ['PYTHONPATH'] = prior


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--panels-only',action='store_true')
    args = parser.parse_args()
    if not args.panels_only and not args.release:
        parser.error('--release is required for the HTTP check')
    here = Path(__file__).resolve().parent
    if args.release:
        release = args.release.resolve()
        here = release/'work/v169-recovery'
        sys.path[:0] = [str(here),str(release/'work/v133-astra-compiled-source-runtime/shopfaq')]
    specs = dict(historical=('after-scope-blind.jsonl',HISTORICAL_SHA256,52,0),
                 confirmation=('service-guide-confirmation.jsonl',CONFIRMATION_SHA256,36,7),
                 release_confirmation=('service-guide-release-panel.jsonl',RELEASE_PANEL_SHA256,36,7),
                 composition=('service-guide-composition.jsonl',COMPOSITION_SHA256,21,5))
    provenance = verify_partitions([here/spec[0] for spec in specs.values()])
    report = {panel: classify_panel(here/file, digest, minimum, per_lane)
              for panel,(file,digest,minimum,per_lane) in specs.items()}
    panels = tuple(specs)
    report['model_gain'] = {name: panel['confirmed']['correct'] - panel['without_model']['correct']
                            for name, panel in report.items()}
    report['passes'] = (all(report[name]['passes'] for name in panels)
                        and sum(report['model_gain'].values()) > 0)
    report['training'] = provenance
    if report['passes'] and not args.panels_only:
        with TemporaryDirectory() as folder:
            learned = [row for name in reversed(panels) for row in report[name]['learned_examples']]
            report['http'] = http_check(release,Path(folder),learned)
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    for name in panels:
        result = report[name]
        print(name,{key:result['confirmed'][key] for key in ('correct','false_routes','per_lane')},result['passes'])
    if report.get('http'):
        print(report['http'])
    raise SystemExit(0 if report['passes'] else 1)
