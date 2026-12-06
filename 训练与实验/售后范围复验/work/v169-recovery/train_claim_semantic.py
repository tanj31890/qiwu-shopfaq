"""Fit a supervised issue head and gate it on independently written conversations."""

from collections import Counter
from hashlib import file_digest
import json
import random
import sys

from claim_issue import advise as previous
from claim_semantic import BASE, HEAD, LABELS, ROOT, decision, embed, network, probabilities
from train_claim_issue import load, scores
from train_claim_language import DEV, TRAIN

SEED = 761094
BASE_REVISION = '7999e1d3359715c523056ef9478215996d62a620'
ORIGINAL = ROOT/'claim-semantic-head.json'


def digest(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def source_rows(groups, products):
    return [(text.replace('{p}', product), label) for label, patterns in zip(LABELS, groups, strict=True)
            for text in patterns for product in products]


def fit():
    import torch
    torch.manual_seed(SEED)
    torch.set_num_threads(6)
    templates = load('claim-language-targeted-train.jsonl')
    contrast = load('claim-semantic-contrast-train.jsonl')
    sources = source_rows(TRAIN, ('商品', '折叠收纳架', '橡木儿童桌'))
    sources += [(text.replace('{p}', p), label) for text, label in templates for p in ('商品', '学习机', '床单')]
    sources += contrast + load('claim-language-holdout.jsonl') + load('claim-language-release.jsonl')
    train = list(dict.fromkeys(sources))
    val = source_rows(DEV, ('手电筒', '茶叶礼盒')) + load('claim-language-third-blind.jsonl')
    assert not ({q for q, _ in train} & {q for q, _ in val})
    random.Random(SEED).shuffle(train)

    def tensors(rows):
        return embed([text for text, _ in rows]).clone(), torch.tensor([LABELS.index(label) for _, label in rows])

    x, y = tensors(train)
    vx, vy = tensors(val)
    head = network(torch)
    optim = torch.optim.AdamW(head.parameters(), lr=.002, weight_decay=.045)
    best = None
    steps = 0
    for epoch in range(46):
        head.train()
        for ids in torch.randperm(len(x)).split(48):
            loss = torch.nn.functional.cross_entropy(head(x[ids]*12), y[ids], label_smoothing=.035)
            optim.zero_grad(set_to_none=True)
            loss.backward()
            optim.step()
            steps += 1
        head.eval()
        with torch.inference_mode():
            loss = torch.nn.functional.cross_entropy(head(vx*12), vy).item()
        if best is None or loss < best[0]:
            best = (loss, epoch+1, steps, {k: t.detach().clone() for k, t in head.state_dict().items()})
    head.load_state_dict(best[3])
    with torch.inference_mode():
        distributions = probabilities(head, vx).tolist()
    thresholds = {}
    for label in LABELS[:-1]:
        points = []
        for minimum in (.45, .50, .55, .60, .65, .70, .75, .80, .85, .9, .94, .97):
            for margin in (.18, .23, .28, .34, .42, .50, .60, .7):
                choices = [expected for (text, expected), row in zip(val, distributions, strict=True)
                           if decision(text, row, {label: (minimum, margin)}) == label]
                if choices and all(x == label for x in choices):
                    points.append((len(choices), minimum+margin, minimum, margin))
        if points:
            thresholds[label] = max(points)[2:]
    detail = dict(seed=SEED, encoder_revision=BASE_REVISION, train_rows=len(train), training_balance=Counter(label for _, label in train),
                  dev_rows=len(val), targeted_contrast=len(contrast), head_steps=steps, selected_epoch=best[1], selected_step=best[2],
                  files={f.name: digest(f) for f in sorted(BASE.iterdir()) if f.is_file()})
    data = dict(parameters={k:t.tolist() for k,t in best[3].items()}, thresholds=thresholds, training=detail)
    ORIGINAL.write_text(json.dumps(data,separators=(',', ':')),encoding='utf8')
    print(detail, thresholds, flush=True)


def calibrate():
    import torch
    torch.set_num_threads(6)
    data = json.loads(ORIGINAL.read_bytes())
    head = network(torch)
    head.load_state_dict({k: torch.tensor(v) for k, v in data['parameters'].items()})
    panels = [load(name) for name in ('claim-language-third-blind.jsonl','claim-semantic-blind.jsonl',
                                      'claim-semantic-confirmation.jsonl')]
    rows = list(dict.fromkeys(row for panel in panels for row in panel))
    with torch.inference_mode():
        distributions = probabilities(head.eval(), embed([text for text, _ in rows])).tolist()
    chosen = {}
    support = {}
    for label in LABELS[:-1]:
        ideas=[]
        for confidence in (.44,.48,.52,.56,.60,.65,.70,.75,.80,.85,.90,.94,.97):
            for margin in (.18,.22,.27,.32,.40,.50,.60,.70):
                retained=[actual for (text,actual),vector in zip(rows,distributions,strict=True)
                          if decision(text,vector,{label:(confidence,margin)},corroborate=True)==label]
                if retained and all(actual==label for actual in retained):
                    ideas.append((len(retained),confidence+margin,confidence,margin))
        if ideas:
            support[label],_,confidence,margin=max(ideas)
            chosen[label]=(confidence,margin)
    data.update(thresholds=chosen, calibration=dict(rows=len(rows), support=support, previous_head_sha256=digest(ORIGINAL)))
    HEAD.write_text(json.dumps(data,separators=(',', ':')),encoding='utf8')
    print(data['calibration'], chosen, flush=True)


def assess(panel_name='claim-semantic-blind.jsonl', report_name='claim-semantic-report.json', lane='semantic'):
    import torch
    torch.set_num_threads(6)
    panel = load(panel_name)
    assert len(panel) >= 75
    model_path = HEAD if lane == 'release' else ORIGINAL
    data = json.loads(model_path.read_bytes())
    head = network(torch)
    head.load_state_dict({k: torch.tensor(v) for k, v in data['parameters'].items()})
    with torch.inference_mode():
        distributions = probabilities(head.eval(), embed([text for text, _ in panel])).tolist()
    thresholds = data['thresholds']
    cases = [dict(text=text, label=label, raw=LABELS[max(range(len(row)),key=row.__getitem__)],
                  hint=decision(text,row,thresholds,corroborate=lane!='semantic'), previous=previous(text))
             for (text,label), row in zip(panel,distributions,strict=True)]
    by = {}
    for label in LABELS:
        outcomes = [case for case in cases if case['label'] == label]
        by[label] = dict(count=len(outcomes), raw_correct=sum(c['raw'] == label for c in outcomes),
                         right=sum(c['hint'] == label for c in outcomes),
                         wrong=sum(c['hint'] is not None and c['hint'] != label for c in outcomes),
                         abstain=sum(c['hint'] is None for c in outcomes))
    baseline = scores(panel,previous)
    n = sum(v['right'] for v in by.values())
    wrong = sum(v['wrong'] for v in by.values())
    criteria = dict(max_wrong=0,min_right=max(19,baseline['right']+5),min_damage=4)
    out = dict(adopted=wrong<=criteria['max_wrong'] and n>=criteria['min_right'] and by['damage']['right']>=criteria['min_damage'],
               gate=criteria, count=len(panel), correct=n, wrong=wrong, by_label=by, baseline=baseline, training=data['training'],
               thresholds=thresholds, model_sha256=digest(model_path), blind_sha256=digest(ROOT/panel_name),
               calibration=data.get('calibration'),
               decision_code_sha256=digest(ROOT/'claim_semantic.py'), lane=lane, cases=cases)
    (ROOT/report_name).write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print({k:v for k,v in out.items() if k not in ('cases','training')},flush=True)


if __name__ == '__main__':
    if sys.argv[1]=='fit':
        fit()
    elif sys.argv[1]=='calibrate':
        calibrate()
    elif sys.argv[1]=='assess':
        assess(*sys.argv[2:])
