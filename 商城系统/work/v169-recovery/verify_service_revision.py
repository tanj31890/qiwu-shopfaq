"""Compare the released and continued readers and exercise scoped follow-ups and parcels."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unicodedata import normalize


PANEL_SHA256 = 'c6fcc955a14e43bb27184f863fb3c8c4cec3869d421ddd9ddb902d8c395c7f03'
PREVIOUS_PANELS = {'after-scope-blind.jsonl': 56, 'service-guide-confirmation.jsonl': 36,
                   'service-guide-release-panel.jsonl': 40, 'service-guide-composition.jsonl': 24}


def evaluate(here):
    from fit_service_revision import partitions
    from service_intent import classify_service_intent
    from service_revision import revised_read, route

    raw = (here/'service-revision-acceptance.json').read_bytes()
    assert sha256(raw).hexdigest() == PANEL_SHA256
    cases = [(normalize('NFKC', text), label) for label, group in json.loads(raw).items() for text in group]
    _, _, _, trained = partitions()
    texts = {text for text, _ in cases}
    assert len(texts) == len(cases) and not (texts & trained)
    assert not ({revised_read(text) for text in texts} & trained)

    def grade(rows, answer):
        correct = Counter()
        wrong = []
        for text, label in rows:
            result = answer(text)
            if result == label:
                correct[label] += 1
            elif result is not None:
                wrong.append(dict(text=text, expected=label, predicted=result))
        return dict(correct=sum(correct.values()), by_intent=dict(correct), wrong=wrong)

    original = grade(cases, classify_service_intent)
    structure = grade(cases, lambda text: route(text, enable_continuation=False))
    live = grade(cases, route)
    learned = [(text, label) for text, label in cases if route(text) == label and
               route(text, enable_continuation=False) is None]
    assert live['correct'] >= 23 and not live['wrong'] and len(learned) >= 2
    assert all(value >= 3 for value in live['by_intent'].values()) and len(live['by_intent']) == 4
    prior = {}
    for name, floor in PREVIOUS_PANELS.items():
        rows = [(row['text'],row['label']) for line in (here/name).read_bytes().splitlines()
                if line.strip() for row in [json.loads(line)]]
        score = grade(rows, lambda text: route(normalize('NFKC',text)))
        assert score['correct'] >= floor and not score['wrong'], (name,score)
        prior[name] = dict(rows=len(rows), **score)
    return dict(rows=len(cases), original=original, revised_structure=structure, continued=live,
                learned_examples=[dict(text=text,label=label) for text,label in learned], previous_panels=prior)


def http_check(release, scratch, learned):
    from verify_backend import BASE, Fixture, OPERATIONS, SALES

    old = os.environ.get('PYTHONPATH')
    os.environ['PYTHONPATH'] = os.pathsep.join([str(release/'work/v169-recovery'), *([old] if old else [])])
    fixture = Fixture(scratch)
    try:
        with fixture.running() as origin:
            def call(path, body=None, *, token=fixture.a, staff=False, status=200):
                code, data = fixture.request(origin,path,body,token=token,operator=staff)
                assert code == status,(path,code,status,data)
                return data

            guide = BASE+'/after-sales/service-guide'
            parcel = BASE+'/after-sales/line-service/'
            order = {'order_id':'CO-1101','line_id':'L2'}
            original = call(parcel+'CO-1101/L2/parcel')
            assert [row['tracking'] for row in original['fulfillment']['records']] == ['DEMO-O1101-2']
            assert original['fulfillment']['records'][0]['events'][-1]['status']=='承运商记录妥投'
            call(parcel+'CO-1101/L2/parcel',token=fixture.b,status=404)
            call(parcel+'CO-1101/L2/parcel',token=None,status=401)
            prior = dict(order,intent='parcel')
            for scope, wanted in ((order,'parcel'),(dict(order,line_id='L1'),None),(dict(order,order_id='CO-1007',line_id='L1'),None)):
                result = call(guide,dict(scope,question='那现在怎么样了？',prior=prior))
                assert result['intent']==wanted and result.get('continued',False) == bool(wanted),result
            assert call(guide,dict(order,question='那现在怎么样了？'))['intent'] is None
            for row in learned:
                payload = dict(order, question=row['text'])
                plain = call(guide, payload)
                assert plain['intent'] == row['label'] and 'interpretation' not in plain
                assert call(guide, dict(payload, explain=True)) == dict(plain, interpretation='revision_learned')

            data=dict(order_id='CO-1007',line_id='L1',kind='exchange',quantity=1,opened=False,
                      reason='读卡器无法正常读取',request_id='revision-exchange-demo')
            claim=call(SALES,data,status=201)['claim']

            def step(action, **extra):
                body=dict(action=action,expected_revision=claim['revision'],request_id=f'revision-{action}',
                          note='已核对本地凭据',**extra)
                return call(f"{OPERATIONS}/{claim['id']}/transition",body,staff=True)['claim']

            claim=step('approve',quality_verified=True)
            claim=call(f"{SALES}/{claim['id']}/handoff",dict(expected_revision=claim['revision'],
                       request_id='revision-handoff',mode='courier',carrier='顾客提交的渠道',tracking='DEMO-RET-8211'))['claim']
            pending=call(parcel+'CO-1007/L1/parcel')
            assert pending['handoffs'][0]['warehouse_received_quantity']==0 and not pending['replacement_shipments']
            assert pending['handoffs'][0]['handoff']['tracking']=='DEMO-RET-8211'
            claim=step('receive',quantity_received=1)
            claim=step('dispatch_replacement',carrier='模拟承运',tracking='DEMO-REPL-829')
            assert claim['status']=='replacement_shipped' and not claim['ledger']
            sent=call(parcel+'CO-1007/L1/parcel')
            assert sent['handoffs'][0]['warehouse_received_quantity']==1
            assert sent['replacement_shipments'][0]['tracking']=='DEMO-REPL-829'
            assert sent['replacement_shipments'][0]['delivered_at'] is None
            chat=dict(order_id='CO-1007',question='换发的运单号是多少？')
            assert 'DEMO-REPL-829' in call(BASE+'/chat',chat)['text']
            assert 'DEMO-REPL-829' not in call(BASE+'/chat',dict(chat,as_of='2026-11-21'))['text']
            claim=step('confirm_replacement_delivery',delivery_confirmed=True)
            assert claim['status']=='completed' and [row['amount_cents'] for row in claim['ledger']]==[0]
            assert call(parcel+'CO-1007/L1/parcel')['replacement_shipments'][0]['delivered_at']
        return dict(passed=True, private_parcel_tracking=True, confirmed_same_line_followup=True, no_cross_line_carry=True,
                    learned_routes_live=len(learned), original_return_replacement_kept_separate=True,
                    no_warehouse_receipt_inferred_from_handoff=True, no_ledger_before_delivery=True,
                    historic_queries_exclude_new_tracking=True)
    finally:
        if old is not None:
            os.environ['PYTHONPATH'] = old
        else:
            os.environ.pop('PYTHONPATH',None)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    here=Path(__file__).resolve().parent
    if args.release:
        root=args.release.resolve()
        here=root/'work/v169-recovery'
        sys.path[:0]=[str(here),str(root/'work/v133-astra-compiled-source-runtime/shopfaq')]
    report=evaluate(here)
    if args.release:
        with TemporaryDirectory() as folder:
            report['http']=http_check(root,Path(folder),report['learned_examples'])
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print({key:report[key]['correct'] for key in ('original','revised_structure','continued')},report.get('http'))
