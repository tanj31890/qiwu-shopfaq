"""Verify cross-order navigation, record reads and ownership in the packaged service."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
PIN = 'ef15eeeb5a0f6a9f61bf95f89fc1a5d74a22cebf1a0a01ceb7aa8143b6819a1b'
FRAGMENT_PIN = '108766e1b3ae7a55d537259f5f58f78ae12bedc3eb31acb686f8ac57e3f5d2f0'


def jobs(data):
    return [[row['order_id'], row['line_id'], row['intent']] for row in data.get('order_plan', ())]


def replay(root, cases, *, baseline=False):
    from verify_backend import BASE, Fixture

    path = os.environ.get('PYTHONPATH')
    os.environ['PYTHONPATH'] = os.pathsep.join(filter(None, (str(root/'work/v169-recovery'), path)))
    results = []
    try:
        with TemporaryDirectory() as scratch:
            fixture = Fixture(scratch)
            with fixture.running() as origin:
                prefix = BASE+'/after-sales/'
                guide = prefix+'service-guide'

                def call(url, buyer, payload=None, expected=200):
                    status, data = fixture.request(origin, url, payload, token=buyer)
                    assert status == expected, (payload, status, data)
                    return data

                tokens = {'a':fixture.a, 'b':fixture.b}
                starting = [call(prefix+'claims', token) for token in tokens.values()]
                for case in cases:
                    token = tokens[case['buyer']]
                    scope = dict(order_id=case['order'], line_id=case['line'])
                    request = dict(scope, question=case['q'], multiple=True, line_navigation=True, plan_queries=True)
                    if not baseline:
                        request.update(cross_orders=True)
                    answer = call(guide, token, request)
                    assert answer['scope'] == scope
                    if batch := answer.get('order_plan'):
                        assert answer['intent'] is None and not answer.get('intents') and not answer.get('service_plan')
                        assert all(set(item)=={'order_id','line_id','intent','item'} and
                                   set(item['item'])=={'name','product_id','unit'} for item in batch)
                    results.append(dict(case, response=answer))

                if not baseline:
                    request = dict(order_id='CO-1101', line_id='L2', question=cases[0]['q'], multiple=True,
                                   line_navigation=True, plan_queries=True, cross_orders=True)
                    call(guide, None, request, expected=401)
                    unauthorized = call(guide, fixture.b, request, expected=404)
                    assert unauthorized == call(guide, fixture.b, dict(request, order_id='CO-9999'), expected=404)
                    call(guide, fixture.a, dict(request, cross_orders=1), expected=400)
                    call(guide, fixture.a, dict(request, plan_queries=False), expected=400)
                    without_flag = {key: value for key,value in request.items() if key!='cross_orders'}
                    assert not jobs(call(guide, fixture.a, without_flag))
                    wrong = dict(request,question='查 CO-1102 L1 的运单号和 CO-1103 L2 的退款金额')
                    missing = dict(request,question='查 CO-9999 L1 的运单号和 CO-1103 L2 的退款金额')
                    foreign_reference = call(guide, fixture.a, wrong)
                    assert foreign_reference==call(guide, fixture.a, missing) and not jobs(foreign_reference)
                    pair = dict(request,order_id='CO-1002',line_id='L2',
                                question='查 CO-1002 L1 和 CO-1010 L1 的原发运单号')
                    related = call(guide, fixture.b, pair)
                    assert jobs(related)==[['CO-1002','L1','parcel'],['CO-1010','L1','parcel']]
                    assert {item['item']['product_id'] for item in related['order_plan']}=={'SKU003'}
                    for order, mode in (('CO-1002','order'),('CO-1010','parcels')):
                        result = call(prefix+f'line-service/{order}/L1/parcel',fixture.b)
                        assert result['scope']=={'order_id':order,'line_id':'L1'}
                        assert result['fulfillment']['mode']==mode
                        if mode=='parcels':
                            assert result['fulfillment']['records'][0]['tracking']=='DEMO-O1010A'
                        call(prefix+f'line-service/{order}/L1/parcel',fixture.a,expected=404)
                    amount_scope = dict(order_id='CO-1103',line_id='L2',kind='return',opened=False,quantity=1)
                    quote = call(prefix+'quote',fixture.a,amount_scope)['quote']
                    assert quote['order_id']=='CO-1103' and quote['line_id']=='L2' and quote['requested_refund_cents']==8490
                    call(prefix+'quote',fixture.b,amount_scope,expected=404)
                    temporary = fixture.access.issue('CUST001')['token']
                    assert jobs(call(guide,temporary,request))
                    fixture.access.revoke('Bearer '+temporary)
                    call(guide,temporary,request,expected=401)
                    call(prefix+'line-service/CO-1103/L2/parcel',temporary,expected=401)
                    call(prefix+'quote',temporary,amount_scope,expected=401)
                    assert [call(prefix+'claims', token) for token in tokens.values()] == starting
    finally:
        if path is None:
            os.environ.pop('PYTHONPATH', None)
        else:
            os.environ['PYTHONPATH'] = path
    return results


def grade(rows):
    correct = sum(bool(row['jobs']) and jobs(row['response']) == row['jobs'] for row in rows)
    errors = [row for row in rows if jobs(row['response']) and jobs(row['response']) != row['jobs']]
    return dict(cases=len(rows), positives=sum(bool(row['jobs']) for row in rows), complete=correct, wrong=errors)


def ablate(root, cases):
    from commerce_catalog import CommerceCatalog
    from engine import Shop
    from service_guide import recommend

    app = root/'work/v133-astra-compiled-source-runtime/shopfaq'
    catalog = CommerceCatalog(Shop(app/'data/facts.json'))
    variants = {}
    for arm in ('rules','parent','recalibrated_parent','same_threshold_parent','continued'):
        outcomes = []
        for row in cases:
            result = recommend(catalog, 'CUST001' if row['buyer']=='a' else 'CUST002',
                               dict(order_id=row['order'],line_id=row['line'],question=row['q'],
                                    multiple=True,line_navigation=True,plan_queries=True,cross_orders=True),
                               cross_arm=arm)
            outcomes.append(dict(row,response=result))
        variants[arm] = grade(outcomes)
    return variants


def assert_holdout(cases):
    from cross_order import PURE_TARGET, TEXT_ORDER, normalize_codes, purchase_query
    from service_plan import intent_text, plan_fragments
    from unicodedata import normalize

    raw = json.loads((HERE/'cross-order-training.json').read_bytes())
    annotated = {'查一下'+normalize('NFKC',text).strip() for group in raw.values()
                 for texts in group.values() for text in texts}
    for case in cases:
        question = purchase_query(normalize_codes(normalize('NFKC',case['q'])))
        fragments = plan_fragments(question,allow_single=True,shared_scope_only=PURE_TARGET.fullmatch)
        assert not any(intent_text(TEXT_ORDER.sub('',piece)) in annotated for piece in fragments), case['q']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    root = args.release.resolve()
    sys.path[:0] = [str(root/'work/v169-recovery'), str(root/'work/v133-astra-compiled-source-runtime/shopfaq')]
    raw = (HERE/'cross-order-holdout.jsonl').read_bytes()
    assert sha256(raw).hexdigest()==PIN
    cases = [json.loads(line) for line in raw.splitlines()]
    result = replay(root, cases, baseline=args.baseline)
    report = dict(panel_sha256=sha256(raw).hexdigest(), **grade(result), rows=result)
    if not args.baseline:
        blocked = [row for row in result if row.get('mode')=='blocked']
        assert all(not any(row['response'].get(key) for key in
                           ('intent','intents','suggested_line_id','service_plan','order_plan')) for row in blocked), blocked
        assert not report['wrong'] and report['complete']>=23
        variants = ablate(root,cases)
        assert variants['continued']['complete']==report['complete'] and not variants['continued']['wrong']
        assert result[-2]['response'].get('service_plan')==[{'line_id':'L1','intent':'parcel'},
                                                          {'line_id':'L2','intent':'settlement'}]
        fragment_data = (HERE/'cross-order-fragment-eval.jsonl').read_bytes()
        assert sha256(fragment_data).hexdigest()==FRAGMENT_PIN
        stress = [json.loads(line) for line in fragment_data.splitlines()]
        assert_holdout(cases+stress)
        stress_outcomes = replay(root,stress)
        stress_results = grade(stress_outcomes)
        stress_variants = ablate(root,stress)
        assert not stress_results['wrong'] and stress_results['complete']>=7
        assert stress_variants['continued']['complete']==stress_results['complete']
        assert stress_variants['continued']['complete']>=stress_variants['same_threshold_parent']['complete']
        report.update(ablation=variants, fragment_report=stress_results, fragment_ablation=stress_variants,
                      fragment_examples=stress_outcomes, same_sku_two_orders_verified=True, smallest_private_response=True,
                      revoked_plan_read_and_quote_denied=True, quote_is_scoped_and_nonmutating=True,
                      wrong_order_references_indistinguishable=True, legacy_protocol_verified=True)
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print({key:value for key,value in report.items() if key not in ('rows','fragment_examples')})


if __name__ == '__main__':
    main()
