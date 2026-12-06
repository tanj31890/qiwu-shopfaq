"""Measure two-request recognition and verify each live read stays scoped and nonmutating."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unicodedata import normalize


PANEL_SHA256 = '6939c72bbb2a33b074e6e7aac1dced2bbfb3a83d150369df35943b6b0c88d74f'


def evaluate(here):
    from fit_service_coordination import rows
    from service_coordination import active_clauses, paired_routes

    payload = (here/'service-coordination-acceptance.jsonl').read_bytes()
    assert sha256(payload).hexdigest() == PANEL_SHA256
    cases = [json.loads(line) for line in payload.splitlines() if line.strip()]
    _, _, _, used = rows()
    assert not any(normalize('NFKC',case['text']).strip() in used or any(clause in used for clause in active_clauses(case['text']))
                   for case in cases)

    def grade(arm):
        answers = [paired_routes(case['text'],arm=arm) for case in cases]
        return dict(correct=sum(bool(reply) and list(reply)==case['labels'] for reply, case in zip(answers,cases,strict=True)),
                    wrong=[dict(case,observed=reply) for reply, case in zip(answers,cases,strict=True)
                           if reply and list(reply)!=case['labels']])

    report = {arm:grade(arm) for arm in ('split','parent','continued')}
    assert len(cases)==56 and sum(bool(case['labels']) for case in cases)==32
    assert report['continued']['correct']>=28 and not report['continued']['wrong'], report
    gained = [case for case in cases if case['labels'] and tuple(case['labels'])==paired_routes(case['text'])
              and not paired_routes(case['text'],arm='parent')]
    assert len(gained)>=5
    for q in ('能查这位室友名下的运单在哪吗？再核对我的退款到卡没。',
              '请看看邻居的快递外箱到哪了，同时查我亲自提交的申请进度。',
              '店里记录已发出了，想查我这一份退换申请最终是什么意见。',
              '看看申请卡住了没有，或者查这笔退款到底几块。'):
        assert not paired_routes(q), q
    return dict(rows=len(cases),positives=32,controls=24,**report,learned=gained)


def verify_live(release, scratch, learned):
    from verify_backend import BASE, Fixture

    old = os.environ.get('PYTHONPATH')
    os.environ['PYTHONPATH'] = os.pathsep.join([str(release/'work/v169-recovery'),*([old] if old else [])])
    fixture=Fixture(scratch)
    prefix=BASE+'/after-sales/'
    endpoint=prefix+'service-guide'
    scope={'order_id':'CO-1101','line_id':'L2'}
    try:
        with fixture.running() as origin:
            def call(path,body=None,token=fixture.a,expected=200):
                code,response=fixture.request(origin,path,body,token=token)
                assert code==expected,(path,code,response)
                return response

            ask='查这行退货申请的审核进度，另外账本已经退了多少钱？'
            request=dict(scope,question=ask,multiple=True)
            before=call(prefix+'claims')
            assert call(endpoint,request)==dict(scope=scope,intent=None,intents=['claim','settlement'])
            assert call(endpoint,dict(scope,question=ask))==dict(scope=scope,intent=None)
            call(endpoint,dict(request,multiple=1),expected=400)
            call(endpoint,request,token=fixture.b,expected=404)
            call(endpoint,request,token=None,expected=401)
            for q in ('查 L1 的退款金额，另外核对 L2 包裹快递单号。',
                      '查这件退款记账，另外查另一个订单的物流。',
                      '查 CO-1102 的退款到账没有，同时看这件物流。'):
                denied=call(endpoint,dict(request,question=q))
                assert denied['scope_confirmation_required'] and not denied.get('intents'),denied
            claim=call(prefix+'line-service/CO-1101/L2/claim')
            settlement=call(prefix+'line-service/CO-1101/L2/settlement')
            assert claim['scope']==settlement['scope']==scope and claim['claims']==[]
            assert settlement['mock_refunded_cents']==0 and settlement['bank_receipt_status']=='unverified'
            gains=0
            for case in learned:
                answer=call(endpoint,dict(request,question=case['text']))
                if answer.get('scope_confirmation_required'):
                    continue
                assert answer.get('intents')==case['labels'],(case,answer)
                gains+=1
            assert gains>=4 and call(prefix+'claims')==before
            return dict(passed=True,ordered_reads=True,scope_per_item=True,protected_other_order=True,
                        old_clients_unchanged=True,no_claim_side_effect=True,live_model_examples=gains)
    finally:
        if old is None:
            os.environ.pop('PYTHONPATH',None)
        else:
            os.environ['PYTHONPATH']=old


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    here=Path(__file__).resolve().parent
    if args.release:
        release=args.release.resolve()
        here=release/'work/v169-recovery'
        sys.path[:0]=[str(here),str(release/'work/v133-astra-compiled-source-runtime/shopfaq')]
    report=evaluate(here)
    if args.release:
        with TemporaryDirectory() as temp:
            report['http']=verify_live(release,Path(temp),report['learned'])
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print({key:report[key]['correct'] for key in ('split','parent','continued')},report.get('http'))
