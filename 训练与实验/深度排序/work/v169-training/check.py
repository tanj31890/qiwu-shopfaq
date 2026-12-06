"""Verify plan locking, staged scoring and actual tokenizer coverage on CPU."""

import argparse
import ast
import importlib.util
import json
from pathlib import Path

from plan import DATA, OLDER_DATA, WORK, authorize, core, describe
from postflight import evaluator, load, GUARD
from history import render


def plan_check():
    fit=core.read(OLDER_DATA/'receipt.json')
    frozen=core.read(WORK/'v168-fit/audit.json')
    fixture=dict(data=fit['files'],recipe=core.RECIPE,base='fixture-only',weights_sha256='fixture-only',
                 config_sha256='fixture-only',calibration_seal_sha256=fit['calibration_seal_sha256'],
                 model_panel_seals={name:panel['seal_sha256'] for name,panel in frozen['panels'].items()})
    plan=describe(fixture,DATA)
    assert plan['update_budget']==4496
    assert plan['recipe'][plan['recipe'].index('--eval-every')+1]=='2248'
    stamp=dict(scope='shopfaq-v169-final-training',user_approved=True,config_sha256=plan['config_sha256'],expires_at_epoch=5000)
    assert authorize(stamp,plan['config_sha256'],4000,1000)==2700
    for changed in (dict(stamp,scope='shopfaq-v168-final-training'),dict(stamp,user_approved=False),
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
    assert bound['history_sha256']==plan['files']['v169-training/history.py']
    config=load('v169_completion_unit',GUARD).config_for(plan,8,{},'cuda')
    assert config['entrypoint']==plan['files']['v169-training/train_entry.py']
    return dict(update_budget=4496,approval_binding_verified=True,quality_binding_verified=True,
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
    ns['render']=render
    cards=ns['catalogue'](DATA)
    train=ns['prepare'](DATA/'train.jsonl',cards)
    dev=ns['prepare'](DATA/'dev.jsonl',cards)
    added=train[53700:]
    assert len(train)==53940 and len(dev)==924 and len(cards)==355762
    assert len({row[0] for row in added})==120 and sum(not row[2] for row in added)==120
    pairs=[(prompt,card) for prompt,ids,_,_ in added for card in [*(cards[id] for id in ids),ns['NULL']]]
    tokenizer=Tokenizer.from_file(str(base/'tokenizer.json'))
    largest=max(len(code.ids) for code in tokenizer.encode_batch(pairs))
    assert len(pairs)==1080 and largest<=256
    test_path=WORK/'v169-data/check.py'
    spec=importlib.util.spec_from_file_location('v169_public_history',test_path)
    test=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(test)
    cases=test.read(test_path.with_name('cases.json'))
    fit_challenge=set()
    for case in cases:
        left,right=test.variants(case)
        old=test.legacy_render()
        assert old(left[0],left[0][-1])==old(right[0],right[0][-1])
        messages=[render(turns,turns[-1]) for turns,_,_ in (left,right)]
        tokenizer.enable_truncation(max_length=256,strategy='longest_first')
        for card in case['cards']:
            a,b=[tokenizer.encode(message,card) for message in messages]
            assert a.ids!=b.ids and not a.overflowing and not b.overflowing,case['family']
        fit_challenge.add(case['family'])
    assert all(name not in DATA.joinpath('train.jsonl').read_text(encoding='utf8') for name in fit_challenge)
    return dict(groups=len(train),development=len(dev),new_contexts=120,new_pairs=len(pairs),max_tokens=largest,
                truncated=0,tokenizer_sha256=pin,independent_history_collisions_fixed=len(cases))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',type=Path)
    args=parser.parse_args()
    result=plan_check()
    if args.base:
        result['encoding']=tokenize(args.base)
    print(json.dumps(result,sort_keys=True))
