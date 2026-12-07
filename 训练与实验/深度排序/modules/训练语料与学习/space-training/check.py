"""Verify plan locking, staged scoring and actual tokenizer coverage on CPU."""

import argparse
import ast
import json
from pathlib import Path

from plan import DATA, OLDER_DATA, WORK, authorize, core, describe
from postflight import evaluator


def plan_check():
    fit=core.read(OLDER_DATA/'receipt.json')
    frozen=core.read(WORK/'v167-data/disjointness.json')
    fixture=dict(data=fit['files'],recipe=core.RECIPE,base='fixture-only',weights_sha256='fixture-only',
                 config_sha256='fixture-only',calibration_seal_sha256=fit['calibration_seal_sha256'],
                 model_panel_seals={name:panel['seal_sha256'] for name,panel in frozen['panels'].items()})
    plan=describe(fixture,DATA)
    assert plan['update_budget']==4476
    assert plan['recipe'][plan['recipe'].index('--eval-every')+1]=='2238'
    stamp=dict(scope='shopfaq-v168-final-training',user_approved=True,config_sha256=plan['config_sha256'],expires_at_epoch=5000)
    assert authorize(stamp,plan['config_sha256'],4000,1000)==2700
    for changed in (dict(stamp,scope='shopfaq-v167-final-training'),dict(stamp,user_approved=False),
                    dict(stamp,config_sha256='wrong')):
        try:
            authorize(changed,plan['config_sha256'],4000,1000)
        except ValueError:
            continue
        raise AssertionError('Wrong launch approval was accepted')
    runner=evaluator()
    local_audit=WORK/'v168-fit/audit.json'
    bound=runner.receipt(local_audit,{}, {})
    assert bound['quality_gate_sha256']==plan['files']['v168-model/quality_gate.py']
    assert bound['fit_receipt_sha256']==plan['fit_receipt_sha256']
    assert runner.sealed_fit()['files']==plan['data']
    return dict(update_budget=4476,approval_binding_verified=True,quality_binding_verified=True,
                blind_labels_read=False,actual_warm_start_verified=False)


def tokenize(base):
    from tokenizers import Tokenizer

    pin=core.read(WORK/'v151-maturity/bge.json')['files']['tokenizer.json']
    if core.hash_file(base/'tokenizer.json')!=pin:
        raise ValueError('Incorrect tokenizer revision')
    engine=WORK/'v151-maturity/engine.py'
    names={'task','use_null','render','prepare','catalogue'}
    src=ast.parse(engine.read_bytes())
    declarations=[node for node in src.body if isinstance(node,ast.FunctionDef) and node.name in names]
    nil=next(node for node in src.body if isinstance(node,ast.Assign) and
             any(isinstance(t,ast.Name) and t.id=='NULL' for t in node.targets))
    ns={'json':json}
    exec(compile(ast.Module(body=[nil,*declarations],type_ignores=[]),str(engine),'exec'),ns)
    cards=ns['catalogue'](DATA)
    train=ns['prepare'](DATA/'train.jsonl',cards)
    dev=ns['prepare'](DATA/'dev.jsonl',cards)
    added=train[53460:]
    assert len(train)==53700 and len(dev)==924 and len(cards)==355762
    assert len({row[0] for row in added})==120 and sum(not row[2] for row in added)==120
    pairs=[(prompt,card) for prompt,ids,_,_ in added for card in [*(cards[id] for id in ids),ns['NULL']]]
    tokenizer=Tokenizer.from_file(str(base/'tokenizer.json'))
    largest=max(len(code.ids) for code in tokenizer.encode_batch(pairs))
    assert len(pairs)==1080 and largest<=256
    return dict(groups=len(train),development=len(dev),new_contexts=120,new_pairs=len(pairs),max_tokens=largest,
                truncated=0,tokenizer_sha256=pin)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',type=Path)
    args=parser.parse_args()
    result=plan_check()
    if args.base:
        result['encoding']=tokenize(args.base)
    print(json.dumps(result,sort_keys=True))
