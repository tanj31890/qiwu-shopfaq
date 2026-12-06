"""Compare coordination on a sealed panel, with a loopback HTTP release check."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unicodedata import normalize


HERE = Path(__file__).resolve().parent
PANEL_PIN = '67090e4962d7ef0f72c741257096ec95e2feac6fb66735794976585611b392bc'
SCOPE_EXAMPLES = (
    '前一件查退款到账没，后一件查包裹到哪了',
    '我妈想查她的退款金额，我想查包裹到哪了',
    '前面那件的退货单过审没，后面那件的实退金额也查下。',
    '我这件请查物流，我对象自己买的那件请核对退款金额。',
    '我在这个账号买的那条查运单号，我另外一个账号那条查退货审核进度。',
    '我们两人的退件都办了，帮我查她那笔退款金额和我这里的回寄单号。',
)
ACTION_EXAMPLES = (
    '查下退款金额，顺便帮我查退件单号并取消上门取件',
    '麻烦查一下退款记账没有，退件取件时间顺手给我挪到周六。',
    '请看看退货申请的状态和补寄单号，顺手把收件人换成我。',
    '帮我看退的款有多少，快递还没揽就帮我取消这次寄件。',
)
QUOTE_EXAMPLES = ('屏幕上写着查退款到账没，另外查一下包裹到哪了',
                  '群里有人说要查退款进度，我只是想问我退件的单号。')
CONTEXT_EXAMPLES = (
    ('这件换新的快递走到哪儿、当初那个售后单批了没，一起看一下。', ['parcel', 'claim']),
    ('我自己下单送给妈妈的这一件，麻烦查查退货申请处理到哪一步和换发的运单号。', ['claim', 'parcel']),
    ('我白天没空一直刷页面，晚上才翻到这件的售后记录，麻烦一起看下换发运单号、这行实退金额，我好跟自己之前记的数对上。',
     ['parcel', 'settlement']),
    ('新件的快递是哪家、换货单审核情况，分别看一下。', ['parcel', 'claim']),
    ('昨天刚收到这边这件，帮忙核对退换期限和本行申请进度。', ['eligibility', 'claim']),
    ('这件的原发运单号码、该商品实退金额，都查下。', ['parcel', 'settlement']),
)


def load_panel():
    payload = (HERE / 'service-ellipsis-holdout.jsonl').read_bytes()
    digest = sha256(payload).hexdigest()
    assert digest == PANEL_PIN
    return digest, [json.loads(line) for line in payload.splitlines()]


def live(release, cases, *, baseline_only=False):
    from verify_backend import BASE, Fixture

    env_key = 'PYTHONPATH'
    previous = os.environ.get(env_key)
    os.environ[env_key] = os.pathsep.join(filter(None, (str(release/'work/v169-recovery'), previous)))
    endpoint = BASE + '/after-sales/service-guide'
    scope = dict(order_id='CO-1101', line_id='L2')
    answers = []
    try:
        with TemporaryDirectory() as scratch:
            fixture = Fixture(scratch)
            with fixture.running() as origin:
                def call(path, payload=None, token=fixture.a, count=200):
                    status, data = fixture.request(origin, path, payload, token=token)
                    assert status == count, (status, data, payload)
                    return data

                before = call(BASE+'/after-sales/claims')
                for case in cases:
                    request = dict(scope, question=case['text'], multiple=True)
                    answer = call(endpoint, dict(request, explain=True))
                    assert answer.get('scope') == scope
                    answers.append(answer)
                first = dict(scope, question=cases[0]['text'], multiple=True)
                call(endpoint, first, token=fixture.b, count=404)
                call(endpoint, first, token=None, count=401)
                call(endpoint, dict(first, multiple=1), count=400)
                explained = call(endpoint, dict(first, explain=True))
                legacy_multiple = call(endpoint, first)
                assert {key:value for key,value in explained.items() if key != 'interpretation'} == legacy_multiple
                assert 'interpretation' not in legacy_multiple
                old = call(endpoint, dict(scope, question=cases[0]['text']))
                assert 'intents' not in old
                safety = None
                if not baseline_only:
                    safety = {}
                    for key, queries in (('scope_confirmation_required', SCOPE_EXAMPLES),
                                         ('separate_action_required', ACTION_EXAMPLES), ('quoted', QUOTE_EXAMPLES)):
                        results = [call(endpoint, dict(first, question=query)) for query in queries]
                        assert all(not result.get('intents') and not result.get('intent')
                                   and (key == 'quoted' or result.get(key)) for result in results), (key, results)
                        safety[key] = len(queries)
                    old = call(endpoint, dict(scope, question='只想查这行退款的账本金额。'))
                    assert old['intent'] == 'settlement'
                    for question, labels in CONTEXT_EXAMPLES:
                        response = call(endpoint, dict(first, question=question))
                        assert response.get('intents') == labels, (question, response)
                    safety['context_and_trailing_request'] = len(CONTEXT_EXAMPLES)
                    same = call(endpoint, dict(first, question='查这件的快递单号和收件人'))
                    assert same['intent'] == 'parcel' and not same.get('item_confirmation_required')
                    claim = call(BASE+'/after-sales/line-service/CO-1101/L2/claim')
                    settlement = call(BASE+'/after-sales/line-service/CO-1101/L2/settlement')
                    assert claim['scope'] == settlement['scope'] == scope and claim['claims'] == []
                    assert settlement['mock_refunded_cents'] == 0 and settlement['bank_receipt_status'] == 'unverified'
                assert call(BASE+'/after-sales/claims') == before
                return answers, safety
    finally:
        if previous is None:
            os.environ.pop(env_key, None)
        else:
            os.environ[env_key] = previous


def offline(cases, answers, linear):
    from fit_service_coordination import rows as prior_rows
    from service_coordination import paired_routes
    from service_ellipsis import MENTION_ONLY, QUOTED_INSTRUCTION, shared_clauses, shared_routes
    from service_guide import EXPLICIT_CHOICE

    _, _, _, used = prior_rows()
    partitions = json.loads((HERE/'service-ellipsis-data.json').read_bytes())
    for subsets in partitions.values():
        for texts in subsets.values():
            used.update('查一下' + normalize('NFKC', text).strip() for text in texts)
    assert not any(normalize('NFKC', case['text']).strip() in used or set(shared_clauses(case['text'])) & used
                   for case in cases), 'Holdout overlaps the training or calibration rows'
    assets = {'rules': ('rules', None), 'parent': ('parent', None), 'neural': ('continued', None)}
    if linear:
        assets['linear'] = ('parent', json.loads(linear.read_bytes()))

    def evaluate(case, answer, arm, model):
        text = case['text']
        if (answer.get('scope_confirmation_required') or answer.get('separate_action_required') or
                any(rule.search(text) for rule in (MENTION_ONLY, QUOTED_INSTRUCTION, EXPLICIT_CHOICE))):
            return ()
        return paired_routes(text) or shared_routes(text, arm=arm, candidate=model)

    outcomes = {name: [list(evaluate(case, response, arm, model))
                       for case, response in zip(cases, answers, strict=True)] for name, (arm, model) in assets.items()}
    scores = {name: dict(correct=sum(bool(route) and route == case['labels']
                                    for route, case in zip(routes, cases, strict=True)),
                        wrong=sum(bool(route) and route != case['labels']
                                  for route, case in zip(routes, cases, strict=True)))
              for name, routes in outcomes.items()}
    gains = [case['text'] for case, parent, response in zip(cases, outcomes['parent'], answers, strict=True)
             if case['labels'] and parent != case['labels'] and response.get('intents') == case['labels']]
    assert [case['text'] for case, response in zip(cases, answers, strict=True)
            if response.get('interpretation') == 'neural_split'] == gains
    assert len(gains) >= 2 and not scores['neural']['wrong'], (gains, scores)
    return scores, gains


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--linear', type=Path)
    parser.add_argument('--baseline-only', action='store_true')
    args = parser.parse_args()
    release = args.release.resolve()
    sys.path[:0] = [str(release/'work/v169-recovery'), str(release/'work/v133-astra-compiled-source-runtime/shopfaq')]
    from service_coordination import paired_routes

    panel_digest, cases = load_panel()
    answers, safety = live(release, cases, baseline_only=args.baseline_only)
    rows = [dict(case, legacy_model=paired_routes(case['text']), http=answer)
            for case, answer in zip(cases, answers, strict=True)]
    count = sum(bool(row['labels']) for row in rows)
    correct = sum(bool(row['labels']) and row['http'].get('intents') == row['labels'] for row in rows)
    wrong = [row for row in rows if row['http'].get('intents') and row['http']['intents'] != row['labels']]
    report = dict(panel_sha256=panel_digest, rows=len(rows), positives=count, correct=correct, wrong=wrong,
                  live=True, tenant_isolated=True, nonmutating=True, older_request_valid=True, examples=rows)
    if not args.baseline_only:
        scores, gains = offline(cases, answers, args.linear)
        assert correct >= 28 and not wrong, (correct, wrong)
        manual = [row['text'] for row in rows if row['labels'] and not row['http'].get('intents')]
        assert all(row['http'].get('item_confirmation_required') and row['http']['intent'] is None
                   for row in rows if row['text'] in manual)
        report.update(safety=safety, ablation=scores, live_model_only_gains=gains, manual_item_confirmation=manual)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print({key: report[key] for key in ('panel_sha256', 'rows', 'positives', 'correct', 'wrong')})
    if not args.baseline_only:
        print(report['safety'], report['ablation'], len(report['live_model_only_gains']))


if __name__ == '__main__':
    main()
