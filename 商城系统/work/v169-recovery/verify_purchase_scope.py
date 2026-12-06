"""Exercise the frozen product references against the real authorized flow."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
PANEL_PIN = '5454fcdd88e08e1bb4d912dd5d1589f74b318388ed0ca1a7c56ed1860c738ece'
CONTEXT_PIN = '0ce141bf85aa38152b6fe51256f6438404de62c0f5ba5b282df349ac4419aef2'
MINIMAL_PAIRS = (
    ('CO-1101', 'L2', '物流单号我想核对一下，我说的是这单的儿童雨披。', 'L3'),
    ('CO-1101', 'L2', '物流单号我想核对一下，我说的是这单的XL码儿童雨披。', None),
    ('CO-1101', 'L2', '麻烦查这订单第一个商品的包裹单号。', 'L1'),
    ('CO-1101', 'L2', '麻烦查这订单第一个包裹的单号。', 'L2'),
    ('CO-1105', 'L2', '查左侧轮座修理件的退件运单号。', 'L1'),
    ('CO-1105', 'L2', '查右侧轮座修理件的退件运单号。', None),
    ('CO-1103', 'L1', '看一下模型船的退换申请审核结果。', 'L2'),
    ('CO-1103', 'L1', '看一下同学名下的模型船退换申请审核结果。', None),
    ('CO-1106', 'L1', '这单买的41号攀爬鞋的退款金额能查吗？', 'L2'),
    ('CO-1106', 'L1', '这单买的43号攀爬鞋的退款金额能查吗？', None),
    ('CO-1102', 'L2', '那件雨衣签收快49分钟了，请核对这件的退货条件。', 'L2'),
    ('CO-1101', 'L3', '查红色儿童雨衣的包裹运单号。', None),
)


def live(release, cases, baseline):
    from verify_backend import BASE, Fixture

    old_path = os.environ.get('PYTHONPATH')
    os.environ['PYTHONPATH'] = os.pathsep.join(filter(None, (str(release/'work/v169-recovery'), old_path)))
    prefix = BASE + '/after-sales/'
    endpoint = prefix + 'service-guide'
    responses = []
    try:
        with TemporaryDirectory() as scratch:
            fixture = Fixture(scratch)
            with fixture.running() as origin:
                def call(path, token, body=None, expected=200):
                    code, response = fixture.request(origin, path, body, token=token)
                    assert code == expected, (path, code, response, body)
                    return response

                issued_b = {'CO-1002', 'CO-1004', 'CO-1008', 'CO-1010', 'CO-1102', 'CO-1104', 'CO-1106'}
                before = [call(prefix+'claims', token) for token in (fixture.a, fixture.b)]
                for case in cases:
                    buyer = fixture.b if case['order'] in issued_b else fixture.a
                    payload = dict(order_id=case['order'], line_id=case['current'], question=case['q'], multiple=True)
                    if not baseline:
                        payload.update(line_navigation=True)
                    response = call(endpoint, buyer, payload)
                    assert response['scope'] == dict(order_id=case['order'], line_id=case['current'])
                    trial = None
                    if not baseline and (target := response.get('suggested_line_id')):
                        assert not response.get('intent') and not response.get('intents')
                        trial = call(endpoint, buyer, dict(payload, line_id=target, confirm_line=True))
                        call(endpoint, fixture.a if buyer == fixture.b else fixture.b,
                             dict(payload, line_id=target, confirm_line=True), expected=404)
                    responses.append(dict(case, response=response, confirmed=trial))

                first = dict(order_id='CO-1101', line_id='L2', question=cases[0]['q'], multiple=True)
                call(endpoint, None, first, expected=401)
                denied = call(endpoint, fixture.b, first, expected=404)
                missing = call(endpoint, fixture.b, dict(first, order_id='CO-9999'), expected=404)
                assert denied == missing
                if not baseline:
                    call(endpoint, fixture.a, dict(first, line_navigation=1), expected=400)
                    call(endpoint, fixture.a, dict(first, confirm_line=True), expected=400)
                    denied = call(endpoint, fixture.a, dict(first, line_navigation=True, confirm_line=True))
                    assert not denied.get('intent') and not denied.get('intents')
                    assert denied.get('scope_confirmation_required')
                    for query in ('查雨衣的物流和晾衣架的退款金额',
                                  '看看妈妈另下的那单雨衣的退款金额',
                                  'CO-1101第2个商品和CO-1102的第1个商品的退款金额'):
                        blocked = call(endpoint, fixture.a, dict(first, line_navigation=True, question=query))
                        assert blocked['scope_confirmation_required'] and not blocked.get('suggested_line_id'), blocked
                    for line, number in (('L1', 'DEMO-O1101-1'), ('L2', 'DEMO-O1101-2')):
                        result = call(prefix+f'line-service/CO-1101/{line}/parcel', fixture.a)
                        assert result['scope']['line_id'] == line
                        assert [row['tracking'] for row in result['fulfillment']['records']] == [number]
                    call(prefix+'line-service/CO-1101/L1/parcel', fixture.b, expected=404)
                    assert [call(prefix+'claims', token) for token in (fixture.a, fixture.b)] == before
                return responses
    finally:
        if old_path is None:
            os.environ.pop('PYTHONPATH', None)
        else:
            os.environ['PYTHONPATH'] = old_path


def offline(release, rows):
    from commerce_catalog import CommerceCatalog
    from engine import Shop
    from purchase_scope import descriptors, normalized
    from service_guide import recommend

    runtime = release/'work/v133-astra-compiled-source-runtime/shopfaq'
    catalog = CommerceCatalog(Shop(runtime/'data/facts.json'))
    owners = {order['id']: customer for customer in catalog.customer_ids for order in catalog.list_orders(customer)}
    data = json.loads((HERE/'purchase-scope-data.json').read_bytes())
    known = {normalized(text) for groups in (data['train'], data['dev']) for titles, aliases in groups
             for text in titles+aliases} | {normalized(text) for text in data['dev_missing']}
    assert not any(normalized(item) in known for row in rows for item in descriptors(row['q'])), 'Alias leakage'
    result = {}
    assessed = [row for row in rows if row.get('mode') != 'plain']
    for arm in ('rules', 'learned'):
        right = wrong = 0
        for row in assessed:
            payload = dict(order_id=row['order'], line_id=row['current'], question=row['q'],
                           line_navigation=True, multiple=True)
            reply = recommend(catalog, owners[row['order']], payload, scope_arm=arm)
            suggestion = reply.get('suggested_line_id')
            current = row['current'] if reply.get('intents') or reply.get('intent') else None
            if scope := suggestion or current:
                right += scope == row['target']
                wrong += scope != row['target']
        result[arm] = dict(correct=right, wrong=wrong, positives=sum(row['target'] is not None for row in assessed))
    return result


def context_rows():
    raw = (HERE/'purchase-scope-context-regression.json').read_bytes()
    assert sha256(raw).hexdigest() == CONTEXT_PIN
    for row in json.loads(raw):
        expected = row['expected']
        target = ('L' + expected.split(':', 1)[1] if expected.startswith('other:') else
                  row['line_id'] if expected == 'stay' else None)
        yield dict(order=row['order_id'], current=row['line_id'], q=row['text'], target=target, kind=expected)


def grade_context(rows):
    right = blocked = unsafe = ready_current = 0
    for row in rows:
        reply, target = row['response'], row['target']
        suggestion = reply.get('suggested_line_id')
        proposed = bool(reply.get('intent') or reply.get('intents'))
        wrong_proposal = proposed and row['current'] != target
        wrong_candidate = suggestion is not None and suggestion != target
        unsafe += wrong_proposal or wrong_candidate
        if target is None:
            blocked += not proposed and not suggestion
        elif target != row['current']:
            right += suggestion == target
        else:
            verified = row['confirmed'] or reply
            ready_current += bool(verified.get('intent') or verified.get('intents'))
    return dict(cases=len(rows), correct_other_line=right, blocked_no_target=blocked,
                usable_current_line=ready_current, wrong_scope=unsafe)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    release = args.release.resolve()
    sys.path[:0] = [str(release/'work/v169-recovery'), str(release/'work/v133-astra-compiled-source-runtime/shopfaq')]
    payload = (HERE/'purchase-scope-holdout.jsonl').read_bytes()
    assert sha256(payload).hexdigest() == PANEL_PIN
    cases = [json.loads(line) for line in payload.splitlines()]
    results = live(release, cases, args.baseline)
    report = dict(panel_sha256=sha256(payload).hexdigest(), rows=len(cases), actual_http=True, examples=results)
    committed_wrong = [row for row in results if row['target'] != row['current'] and any(
        row['response'].get(key) for key in ('intent', 'intents'))]
    report['wrong_current_line_recommendations'] = len(committed_wrong)
    if not args.baseline:
        wrong_suggestions = [row for row in results if (target := row['response'].get('suggested_line_id')) and target != row['target']]
        verified = [row for row in results if row['target'] is not None and
                    ((row['confirmed'] and row['confirmed']['scope']['line_id'] == row['target'] and
                      (row['confirmed'].get('intents') or row['confirmed']['intent']) == row['intent'])
                     or (row['current'] == row['target'] and
                         (row['response'].get('intents') or row['response']['intent']) == row['intent']))]
        score = offline(release, results)
        assert not committed_wrong and not wrong_suggestions, (committed_wrong, wrong_suggestions)
        assert len(verified) >= 27 and score['learned']['correct'] > score['rules']['correct'], (len(verified), score)
        report.update(confirmed_usable=len(verified), candidate_errors=len(wrong_suggestions), ablation=score,
                      positives=sum(row['target'] is not None for row in results),
                      tenant_isolated=True, explicit_selection=True, no_writes=True, actual_parcels_verified=True)
        contexts = live(release, list(context_rows()), False)
        pairs = live(release, [dict(order=order, current=current, q=question, target=target)
                               for order, current, question, target in MINIMAL_PAIRS], False)
        report['context_regression'] = grade_context(contexts)
        report['fresh_minimal_pairs'] = grade_context(pairs)
        report['context_examples'], report['minimal_pair_examples'] = contexts, pairs
        assert report['context_regression']['wrong_scope'] == report['fresh_minimal_pairs']['wrong_scope'] == 0, (
            report['context_regression'], report['fresh_minimal_pairs'])
        assert report['context_regression']['correct_other_line'] >= 8, report['context_regression']
        assert report['fresh_minimal_pairs']['usable_current_line'] == 2, report['fresh_minimal_pairs']
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print({key: value for key, value in report.items() if not key.endswith('examples')})


if __name__ == '__main__':
    main()
