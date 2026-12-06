"""Exercise the release boundaries and actual CPU LoRA restoration on a tiny BERT."""
from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import field_suggestions as lane
import promote


@contextmanager
def rejects():
    try:
        yield
    except ValueError:
        return
    raise AssertionError('Unexpected acceptance')


def policy_tests():
    pins = {'selected.pt':'synthetic'}
    approval = promote.approval_for(pins)
    n = 0
    for wrong in (dict(approval, approved=False), dict(approval, approved=1), dict(approval, scope='training'),
                  dict(approval, files_sha256={}), dict(approval, issuer_sha256='different')):
        with rejects():
            promote.check_approval(wrong, approval)
        n += 1
    passed = {'passed':True}
    grade = dict(shadow_quality_passed=True, pooled={'shadow_quality_passed':True}, public_activation=False,
                 quality_gate=dict(passed=True, comparisons={k:passed.copy() for k in ('companion','primary','pooled')}))
    predictions = dict(arms={name:{'checkpoint_sha256':name} for name in ('candidate','incumbent')})
    completion = {'weights_sha256':'candidate'}
    for bad in (dict(grade, shadow_quality_passed=False), dict(grade, public_activation=True),
                dict(grade, quality_gate=dict(passed=False)), dict(grade, pooled={'shadow_quality_passed':False})):
        with rejects():
            promote.check_reports(completion, predictions, bad, 'candidate','incumbent')
        n += 1
    for k in ('companion','primary','pooled'):
        bad = deepcopy(grade)
        bad['quality_gate']['comparisons'][k]['passed'] = False
        with rejects():
            promote.check_reports(completion, predictions, bad, 'candidate', 'incumbent')
        n += 1
    for before, after in (('other','candidate'), ('incumbent','other')):
        with rejects():
            promote.check_reports(completion, predictions, grade, after, before)
        n += 1
    return n


def miniature(tmp):
    import torch
    from peft import LoraConfig, get_peft_model, get_peft_model_state_dict
    from transformers import BertConfig, BertForSequenceClassification

    torch.manual_seed(169)
    torch.set_num_threads(1)
    cfg = BertConfig(vocab_size=30, hidden_size=16, num_labels=1, intermediate_size=24,
                     num_attention_heads=2, num_hidden_layers=1)
    base = BertForSequenceClassification(cfg)
    model = get_peft_model(deepcopy(base), LoraConfig(r=32, lora_alpha=64, lora_dropout=.05,
                           target_modules=['query','value'], modules_to_save=['classifier']))
    batch = torch.tensor([[2,6,8,3,4],[2,9,7,3,5]])
    optim = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=.005)
    model.train()
    loss = torch.nn.functional.cross_entropy(model(input_ids=batch).logits.T, torch.tensor([1]))
    loss.backward()
    optim.step()
    state = get_peft_model_state_dict(model.eval())
    pins = {'fixture':'CPU-only'}
    selected = tmp/'selected.pt'
    doc = {'config':dict(rank=32, base=pins), 'model':state}
    torch.save(doc, selected)
    with torch.inference_mode():
        expected = model(input_ids=batch).logits
        restored = lane.attach_adapter(deepcopy(base), pins, selected).eval()(input_ids=batch).logits
        original = base.eval()(input_ids=batch).logits
    assert torch.equal(expected, restored) and not torch.equal(original, restored)
    manifest = tmp/'manifest.json'
    release = dict(scope=lane.SCOPE, base=pins, runtime_sha256=lane.source_pin(), weights_sha256=lane.digest(selected))
    promote.write(manifest, release)
    with patch.dict(os.environ, {lane.MANIFEST_ENV:str(manifest),lane.PIN_ENV:lane.digest(manifest)}):
        assert lane.approved_adapter(pins) == selected
        with patch.dict(os.environ,{lane.PIN_ENV:'1'*64}), rejects():
            lane.approved_adapter(pins)
        with patch.dict(os.environ,{lane.PIN_ENV:''}), rejects():
            lane.approved_adapter(pins)
        for key, value in [('scope','full-answer'),('runtime_sha256','other'),('base',{}),('weights_sha256','changed')]:
            manifest.write_text(json.dumps(dict(release, **{key:value})), encoding='utf8')
            with patch.dict(os.environ,{lane.PIN_ENV:lane.digest(manifest)}), rejects():
                lane.approved_adapter(pins)
    for name in ('missing','extra','nan','shape'):
        bad = dict(state)
        k = next(iter(bad))
        if name == 'missing':
            del bad[k]
        elif name == 'extra':
            bad['unexpected'] = bad[k]
        elif name == 'nan':
            bad[k] = torch.full_like(bad[k], float('nan'))
        else:
            bad[k] = bad[k].flatten()[:1]
        torch.save(dict(doc, model=bad), selected)
        with rejects():
            lane.attach_adapter(deepcopy(base), pins, selected)
    return dict(model='miniature BERT', device='cpu', optimizer_steps=1,
                restored_logits_identical=True, different_from_base=True, bad_manifest_or_pin_rejected=6,
                bad_adapter_tensor_sets_rejected=4)


def directory_tests():
    from check_fields import catalogue
    rows = catalogue()
    body = dict(product='浅屿桌夹灯 S1', condition='夹具张开', question='夹口能放多厚的板？')
    n = 0
    with patch.dict(os.environ,{lane.BASE_ENV:''}):
        result = lane.suggest(rows, body)
        assert result == dict(mode='directory',fields=['接口','最大厚度'])
        for bad in (dict(body, choice='force'), dict(body, product='别的型号'),dict(body, condition='停用'),
                    dict(body, question=''), dict(body,question='a'*141), {'product':[]}, [], None):
            with rejects():
                lane.suggest(rows, bad)
            n += 1
    with patch.dict(os.environ,{lane.BASE_ENV:'missing'}), patch.object(lane,'_failed',False), patch.object(lane,'_ranker',None):
        for q in ('别推荐，让我自己选','退款进度','最大厚度'):
            assert lane.suggest(rows, dict(body, question=q)) == result and lane.status()['enabled']
        with patch.object(lane,'load_ranker',side_effect=ValueError('synthetic failure')) as loader:
            assert lane.suggest(rows,body)==result and not lane.status()['enabled']
            assert lane.suggest(rows,body)==result and loader.call_count==1
    return dict(invalid_request_or_scope_rejected=n, neutral_or_account_or_exact_fallback=3,
                bad_model_falls_back=True)


if __name__ == '__main__':
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path)
    args = cli.parse_args()
    with TemporaryDirectory() as path:
        result = dict(official_candidate_issued=False, sealed_labels_read=False, gpu_used=False,
                      directory=directory_tests(), incorrect_approvals_or_reports_rejected=policy_tests(),
                      adapter=miniature(Path(path)))
    data = json.dumps(result, ensure_ascii=False, indent=2)+'\n'
    if args.out:
        args.out.write_text(data, encoding='utf8')
    print(data)
