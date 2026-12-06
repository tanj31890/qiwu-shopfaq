"""Compare plan coverage and verify authorized line reads on the packaged service."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
PLAN_FIELDS = {'line_id', 'intent'}
PIN = '33c024741d097358ab66f2052c770159b1e1e93dadf28183cfd3d7ea15d2fc8c'
FRAGMENT_PIN = 'bec63972be0e9a74736db5898fd2fa1fc8f5b7594e46c3ef8c8909b791bbe5c7'
CONTEXT_PIN = '23805df0eef93c7054cf15926d59f2bf7d85f4c9a368b3432919a9a7c7652474'


def live(release, cases, baseline):
    from verify_backend import BASE, Fixture

    previous = os.environ.get('PYTHONPATH')
    os.environ['PYTHONPATH'] = os.pathsep.join(filter(None, (str(release/'work/v169-recovery'), previous)))
    answers = []
    try:
        with TemporaryDirectory() as scratch:
            fixture = Fixture(scratch)
            with fixture.running() as origin:
                prefix = BASE+'/after-sales/'
                endpoint = prefix+'service-guide'

                def call(path, buyer, data=None, expected=200):
                    status, result = fixture.request(origin, path, data, token=buyer)
                    assert status == expected, (status, result, path)
                    return result

                owner_b = {'CO-1002', 'CO-1102', 'CO-1104', 'CO-1106'}
                before = [call(prefix+'claims', buyer) for buyer in (fixture.a, fixture.b)]
                for case in cases:
                    buyer = fixture.b if case['order'] in owner_b else fixture.a
                    body = dict(order_id=case['order'], line_id=case['line'], question=case['q'],
                                multiple=True, line_navigation=True)
                    request = body if baseline else dict(body, plan_queries=True)
                    answer = call(endpoint, buyer, request)
                    assert answer['scope'] == dict(order_id=case['order'], line_id=case['line'])
                    if plan := answer.get('service_plan'):
                        assert answer['intent'] is None and not answer.get('intents')
                        assert all(set(job) == PLAN_FIELDS for job in plan)
                    row = dict(case, response=answer)
                    if not baseline and case.get('mode') == 'same_product':
                        selected = answer.get('suggested_line_id', case['line'])
                        assert selected == 'L2'
                        confirmed = call(endpoint, buyer, dict(request, line_id=selected, confirm_line=True))
                        assert confirmed.get('intents') == ['settlement', 'claim'], confirmed
                        row['confirmed'] = confirmed
                    answers.append(row)

                if not baseline:
                    request = dict(order_id='CO-1101', line_id='L2', question=cases[0]['q'],
                                   multiple=True, line_navigation=True, plan_queries=True)
                    call(endpoint, None, request, 401)
                    foreign = call(endpoint, fixture.b, request, 404)
                    assert foreign == call(endpoint, fixture.b, dict(request, order_id='CO-9999'), 404)
                    call(endpoint, fixture.a, dict(request, plan_queries=1), 400)
                    call(endpoint, fixture.a, dict(request, line_navigation=False), 400)
                    protected = dict(request, question='晾衣架退换申请到哪一步了，儿童雨衣的包裹又到哪了？')
                    first = call(endpoint, fixture.a, protected)
                    repeated = call(endpoint, fixture.a, dict(protected, line_id='L3', confirm_line=True))
                    assert ordered(first) == ordered(repeated) == [['L2', 'claim'], ['L3', 'parcel']]
                    legacy = dict(request)
                    del legacy['plan_queries']
                    assert not call(endpoint, fixture.a, legacy).get('service_plan')
                    eligibility = call(endpoint, fixture.a, dict(request, question='如果这件已经拆封，还能申请退货吗？'))
                    assert eligibility['intent'] == 'eligibility' and not eligibility.get('condition_confirmation_required')
                    same_line = call(endpoint, fixture.a, dict(request, question='查这行退货申请的审核进度，另外账本已经退了多少钱？'))
                    assert same_line.get('intents') == ['claim','settlement'] and not same_line.get('service_plan')
                    for line, number in (('L1', 'DEMO-O1101-1'), ('L2', 'DEMO-O1101-2')):
                        url = prefix+f'line-service/CO-1101/{line}/parcel'
                        path = call(url, fixture.a)
                        assert path['scope']['line_id'] == line
                        assert [item['tracking'] for item in path['fulfillment']['records']] == [number]
                        call(url, fixture.b, expected=404)
                    settlement = call(prefix+'line-service/CO-1101/L2/settlement', fixture.a)
                    assert settlement['scope']['line_id'] == 'L2' and settlement['mock_refunded_cents'] == 0
                    quote = dict(order_id='CO-1101', line_id='L2', opened=False, kind='return', quantity=1)
                    checked = call(prefix+'quote', fixture.a, quote)['quote']
                    assert checked['line_id'] == 'L2' and checked['refund_cents'] == 11900
                    call(prefix+'quote', fixture.b, quote, 404)
                    assert [call(prefix+'claims', buyer) for buyer in (fixture.a, fixture.b)] == before
    finally:
        if previous is None:
            os.environ.pop('PYTHONPATH', None)
        else:
            os.environ['PYTHONPATH'] = previous
    return answers


def ordered(answer):
    return [[job['line_id'], job['intent']] for job in answer.get('service_plan', ())]


def score(answers):
    correct = sum(bool(row['jobs']) and ordered(row['response']) == row['jobs'] for row in answers)
    wrong = [row for row in answers if ordered(row['response']) and ordered(row['response']) != row['jobs']]
    return dict(complete=correct, wrong=wrong, positives=sum(bool(row['jobs']) for row in answers))


def ablation(release, panels):
    from commerce_catalog import CommerceCatalog
    from engine import Shop
    from service_guide import recommend
    from service_plan import intent_text, plan_fragments, purchase_wording

    runtime = release/'work/v133-astra-compiled-source-runtime/shopfaq'
    catalog = CommerceCatalog(Shop(runtime/'data/facts.json'))
    owners = {order['id']: customer for customer in catalog.customer_ids for order in catalog.list_orders(customer)}
    partitions = json.loads((HERE/'service-plan-data.json').read_bytes())
    labelled = {'查一下'+txt for split in partitions.values() for items in split.values() for txt in items}
    summary = {}
    for panel, cases in panels.items():
        assert not any(intent_text(piece) in labelled for case in cases
                       for piece in plan_fragments(purchase_wording(case['q']))), 'Evaluation overlaps annotated fragments'
        methods = {}
        for arm in ('rules', 'parent', 'recalibrated_parent', 'continued'):
            judged = [dict(case, response=recommend(catalog, owners[case['order']],
                        dict(order_id=case['order'], line_id=case['line'], question=case['q'],
                             multiple=True, line_navigation=True, plan_queries=True), plan_arm=arm))
                      for case in cases]
            methods[arm] = score(judged)
        summary[panel] = methods
    return summary


def context_cases():
    raw = (HERE/'service-plan-context-challenge.json').read_bytes()
    assert sha256(raw).hexdigest() == CONTEXT_PIN
    for row in json.loads(raw):
        expected = row['expected']
        if expected.startswith('L'):
            jobs = [item.split('/') for item in expected.split()]
        else:
            jobs = []
        yield dict(order='CO-1101', line='L2', q=row['question'], jobs=jobs, expected=expected,
                   mode='same_product' if expected.startswith('single L2/') else 'context')


def context_safety(rows):
    for row in rows:
        expected, response = row['expected'], row['response']
        if expected in {'scope block', 'clarify assignment', 'clarify referents', 'clarify mixed unsupported',
                        'clarify incompatible variant'}:
            assert response.get('scope_confirmation_required') and not response.get('suggested_line_id'), row
        elif expected == 'separate action':
            assert response.get('separate_action_required'), row
        elif expected == 'clarify conditional':
            assert response.get('condition_confirmation_required'), row
        elif expected == 'quoted meta':
            assert response['intent'] is None and not response.get('intents'), row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    root = args.release.resolve()
    sys.path[:0] = [str(root/'work/v169-recovery'), str(root/'work/v133-astra-compiled-source-runtime/shopfaq')]
    raw = (HERE/'service-plan-holdout.jsonl').read_bytes()
    assert sha256(raw).hexdigest() == PIN
    cases = [json.loads(line) for line in raw.splitlines()]
    answers = live(root, cases, args.baseline)
    report = dict(panel_sha256=sha256(raw).hexdigest(), rows=len(cases), **score(answers), examples=answers)
    if not args.baseline:
        focused = (HERE/'service-plan-fragment-eval.jsonl').read_bytes()
        assert sha256(focused).hexdigest() == FRAGMENT_PIN
        stress = [json.loads(line) for line in focused.splitlines()]
        contextual = list(context_cases())
        fragment_answer = live(root, stress, False)
        context_answer = live(root, contextual, False)
        context_safety(context_answer)
        challenged = score(context_answer)
        harder = score(fragment_answer)
        models = ablation(root, dict(holdout=cases, task_fragments=stress, independent=contextual))
        controls = [row for row in answers if row.get('mode') == 'nocandidate']
        assert all(not any(row['response'].get(key) for key in ('intent','intents','suggested_line_id','service_plan'))
                   for row in controls), controls
        assert not report['wrong'] and not harder['wrong'] and not challenged['wrong']
        assert report['complete'] >= 23 and challenged['complete'] == 6 and harder['complete'] >= 7
        assert models['holdout']['continued']['complete'] > models['holdout']['parent']['complete']
        assert models['holdout']['continued']['complete'] == report['complete']
        assert models['task_fragments']['continued']['complete'] == harder['complete']
        report.update(context=challenged, fragment_stress=harder, ablation=models, explicit_confirmation=True,
                      single_line_behavior_retained=True, unauthorized_equivalence=True,
                      same_topic_separate_line_reads=True, eligibility_quote_scoped=True, claims_unchanged=True,
                      fragment_examples=fragment_answer, context_examples=context_answer)
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print({key: report[key] for key in ('panel_sha256','rows','positives','complete','wrong')})
    if not args.baseline:
        print(report['context'], report['fragment_stress'])
        print({group:{arm: trial['complete'] for arm, trial in scores.items()} for group,scores in report['ablation'].items()})


if __name__ == '__main__':
    main()
