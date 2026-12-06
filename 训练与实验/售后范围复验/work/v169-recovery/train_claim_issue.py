"""Continue the issue classifier with hard negatives and evaluate a fresh blind panel."""

from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import sys

from claim_issue import WEIGHTS, advise
from claim_language import LABELS, WEIGHTS as PARENT, advise as previous, predict
from fit_route import features
from train_claim_language import DEV, TRAIN

HERE = Path(__file__).resolve().parent
SEED = 42628


def load(name):
    text = (HERE/name).read_text(encoding='utf-8-sig')
    rows = [(row['text'], row['label']) for row in map(json.loads, filter(str.strip, text.splitlines()))]
    assert len({q for q, _ in rows}) == len(rows) and all(label in LABELS for _, label in rows)
    return rows


def scores(rows, inference):
    counts = Counter()
    for text, label in rows:
        result = inference(text)
        counts['positive'] += label != 'other'
        counts['right'] += label == result
        counts['wrong'] += result is not None and label != result
        counts['abstain'] += result is None
    return dict(counts)


def fit():
    import torch
    from torch import nn
    from train_anchor import catalogue

    def patterns(groups):
        return [(q, label) for label, qs in zip(LABELS, groups, strict=True) for q in qs]

    def render(data, products):
        return [(q.replace('{p}', product), label) for q, label in data for product in products]

    base = patterns(TRAIN)
    fresh = load('claim-language-targeted-train.jsonl')
    rng = random.Random(SEED)
    rng.shuffle(fresh)
    val_patterns, train_patterns = [], []
    seen = Counter()
    for row in fresh:
        seen[row[1]] += 1
        (val_patterns if seen[row[1]] % 5 == 0 else train_patterns).append(row)
    product_names = sorted({name for name, _ in catalogue()})
    rng.shuffle(product_names)
    train = render(base + train_patterns, product_names[16:])
    dev = render(patterns(DEV) + val_patterns, product_names[:16])
    diagnostic = load('claim-language-holdout.jsonl') + load('claim-language-release.jsonl')
    parent = json.loads(PARENT.read_bytes())
    vocab = dict(parent['vocab'])
    counts = Counter(token for q, _ in train for token in features(q))
    for token, n in sorted(counts.items()):
        if n >= 7 and token not in vocab:
            vocab[token] = len(vocab)

    torch.set_num_threads(3)
    torch.manual_seed(SEED)
    def tensor(rows):
        x = torch.zeros((len(rows), len(vocab)))
        for i, (q, _) in enumerate(rows):
            ids = sorted({vocab[token] for token in features(q) if token in vocab})
            x[i, ids] = 1 / max(1, math.sqrt(len(ids)))
        return x, torch.tensor([LABELS.index(label) for _, label in rows])

    x, y = tensor(train)
    dx, dy = tensor(dev)
    net = nn.Sequential(nn.Linear(len(vocab), 32), nn.Tanh(), nn.Linear(32, len(LABELS)))
    with torch.no_grad():
        net[0].weight[:, :len(parent['vocab'])].copy_(torch.tensor(parent['hidden']).T)
        net[0].bias.copy_(torch.tensor(parent['bias']))
        net[2].weight.copy_(torch.tensor(parent['output']))
        net[2].bias.copy_(torch.tensor(parent['out_bias']))
    optim = torch.optim.AdamW(net.parameters(), lr=.0013, weight_decay=.035)
    gen = torch.Generator().manual_seed(SEED)
    best, steps = None, 0
    for _ in range(14):
        for ids in torch.randperm(len(x), generator=gen).split(128):
            loss = nn.functional.cross_entropy(net(x[ids]), y[ids], label_smoothing=.04)
            optim.zero_grad(set_to_none=True)
            loss.backward()
            optim.step()
            steps += 1
        with torch.no_grad():
            loss = nn.functional.cross_entropy(net(dx), dy).item()
        if best is None or loss < best[0]:
            best = (loss, steps, {k: v.detach().clone() for k, v in net.state_dict().items()})
    net.load_state_dict(best[2])

    def values(vec):
        return [round(float(v), 7) for v in vec]

    model = dict(vocab=vocab, hidden=[values(row) for row in net[0].weight.T], bias=values(net[0].bias),
                 output=[values(row) for row in net[2].weight], out_bias=values(net[2].bias), threshold=1.01)
    options = []
    for threshold in (.48, .55, .63, .7, .76, .82, .88, .93, .97):
        model['threshold'] = threshold
        diagnose = scores(diagnostic, lambda q: advise(q, model))
        validation = scores(dev, lambda q: advise(q, model))
        if diagnose['wrong'] == 0 and validation['wrong'] == 0:
            options.append((diagnose['right'], validation['right'], threshold))
    model['threshold'] = max(options, default=(0, 0, 1.01))[2]
    model['training'] = dict(seed=SEED, steps=steps, selected_step=best[1], train_rows=len(train), dev_rows=len(dev),
                             train_patterns=len(base)+len(train_patterns), dev_patterns=sum(map(len, DEV))+len(val_patterns),
                             diagnostic_rows=len(diagnostic), parent_sha256=sha256(PARENT.read_bytes()).hexdigest())
    WEIGHTS.write_text(json.dumps(model, separators=(',', ':')), encoding='utf-8')
    print(model['training'], model['threshold'], flush=True)


def assess():
    blind = 'claim-language-third-blind.jsonl'
    panel = load(blind)
    assert len(panel) >= 60
    model = json.loads(WEIGHTS.read_bytes())
    baseline = scores(panel, previous)
    candidate = scores(panel, lambda q: advise(q, model))
    report = dict(adopted=candidate['wrong'] == 0 and candidate['right'] >= max(12, baseline['right'] + 4),
                  training=model['training'], threshold=model['threshold'], count=len(panel), baseline=baseline,
                  candidate=candidate, model_sha256=sha256(WEIGHTS.read_bytes()).hexdigest(),
                  holdout_sha256=sha256((HERE/blind).read_bytes()).hexdigest(),
                  cases=[dict(text=q, label=y, baseline=previous(q), prediction=predict(q, model)[0],
                              hint=advise(q, model)) for q, y in panel])
    (HERE/'claim-issue-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print({k: v for k, v in report.items() if k != 'cases'}, flush=True)


if __name__ == '__main__':
    {'fit': fit, 'assess': assess}[sys.argv[1]]()
