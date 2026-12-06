"""Check the new temporal pairs, prediction seal and approval boundary on CPU."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from build_temporal import WORK,generate,publication,read
from plan import authorize
from postflight import receipt,verify_receipt


def rejects(callback):
    try:
        callback()
    except ValueError:
        return
    raise AssertionError('Expected tested invariant to fail closed')


def run():
    approval = {'scope':'shopfaq-v163-final-training','user_approved':True,
                'config_sha256':'signed-fixture','expires_at_epoch':3000}
    assert authorize(approval,'signed-fixture',2300,1000)==1000
    rejects(lambda:authorize(approval,'different',2300,1000))
    rejects(lambda:authorize(dict(approval,scope='shopfaq-v161-final-training'),'signed-fixture',2300,1000))
    rejects(lambda:authorize(dict(approval,user_approved=False),'signed-fixture',2300,1000))
    with TemporaryDirectory() as temp:
        artifact = Path(temp)/'predictions.json'
        artifact.write_bytes(b'complete candidate predictions')
        pin = receipt({},artifact,'panel-test')
        verify_receipt(pin,artifact,'panel-test')
        rejects(lambda:verify_receipt(pin,artifact,'wrong-panel'))
        artifact.write_bytes(b'predictions modified after locking')
        rejects(lambda:verify_receipt(pin,artifact,'panel-test'))
    source = WORK/'v161-data'
    records,_ = publication(source/'cases.jsonl',source/'seal.json')
    packs,cards,infos = generate(records)
    for rows in packs.values():
        for a,b in zip(rows[::2],rows[1::2],strict=True):
            assert a['scope_intent']==b['scope_intent'] and a['turns']==b['turns'] and a['focus']==b['focus']
            assert len(set(a['ids'])-set(b['ids']))==len(set(b['ids'])-set(a['ids']))==1
            assert len(a['gold'])==1 and not b['gold'] and all(key in cards for key in a['ids']+b['ids'])
    path = WORK/'v163-training/dataset/receipt.json'
    info = read(path)
    for split,rows in packs.items():
        assert info['rows'][split]['added']==len(rows) and info['rows'][split]['by_contrast']==dict(infos[split])
    print(json.dumps({'approval_cases':4,'prediction_receipt_cases':3,'temporal_pairs':sum(len(v)//2 for v in packs.values())}))


if __name__=='__main__':
    run()
