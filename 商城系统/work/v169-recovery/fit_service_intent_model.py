"""Fit the portable service router on the existing training partitions."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import re

from service_intent_model import FORMAT, LABELS, MODEL, grams, rank, vector


ROOT = Path(__file__).resolve().parent
TRAIN = ('after-evidence-train.jsonl', 'after-intent-train.jsonl', 'after-scope-train.jsonl')
# The two development panels used for threshold selection by train_after_scope.py.
DEV = ('after-evidence-blind.jsonl', 'after-intent-blind.jsonl')
CROSS = ROOT.parent / 'v169-scope-transfer-result' / 'crosswoz-sample.json'
SEED = 19317
FOCUS = re.compile(r'什么|怎么|为何|为什么|多久|哪里|哪儿|哪[一张笔个家天步]|何时|几[件天元笔]|'
                   r'能否|能不能|可以|是否|多少|没有|了吗|了没|[吗么]$|到没|查一下|查下|想[知道查问看]')


def load(paths):
    rows = []
    for name in paths:
        for line in (ROOT / name).read_text(encoding='utf8').splitlines():
            row = json.loads(line)
            rows.append((row['text'].strip(), row['label']))
    return rows


def record_digest(rows):
    payload = json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode()
    return sha256(payload).hexdigest()


def dataset(crosswoz=CROSS):
    external = json.loads(crosswoz.read_bytes())
    training = load(TRAIN)
    training += [(r['text'], r['label']) for r in external['train']]
    development = load(DEV)
    development += [(r['text'], r['label']) for r in external['dev']]
    if {r['dialogue'] for r in external['train']} & {r['dialogue'] for r in external['dev']}:
        raise ValueError('Duplicate CrossWOZ dialogue')
    seen = set()
    unique = []
    for text, kind in training:
        if text not in seen:
            seen.add(text)
            unique.append((text, kind))
    calibration = [(text, kind) for text, kind in development if text not in seen]
    calibration_texts = {text for text, _ in calibration}
    views = list(unique)
    for text, kind in unique:
        if kind == 'other':
            continue
        clauses = [p.strip() for p in re.split(r'[，,。；;！？?!]', text) if p.strip()]
        if (len(clauses) > 1 and len(clauses[-1]) >= 6 and FOCUS.search(clauses[-1])
                and clauses[-1] not in calibration_texts):
            views.append((clauses[-1], kind))
    by_question = {}
    for text, kind in views:
        by_question.setdefault(text, set()).add(kind)
    views = [(text, next(iter(kinds))) for text, kinds in by_question.items() if len(kinds) == 1]
    return views, calibration, dict(training_sources=list(TRAIN) + ['crosswoz-sample.json#train'],
                                   calibration_sources=list(DEV) + ['crosswoz-sample.json#dev'],
                                   unique_train=len(unique), train_views=len(views), calibration=len(calibration),
                                   train_sha256=record_digest(views), calibration_sha256=record_digest(calibration),
                                   seed=SEED)


def fit(rows, labels=LABELS):
    frequency = Counter()
    for text, _ in rows:
        frequency.update(grams(text).keys())
    weights = {key: [1.0 + math.log((1 + len(rows)) / (1 + df))] + [0.0] * len(labels)
               for key, df in sorted(frequency.items()) if df >= 2 and len(key) <= 3}
    features = [([(weights[k], x) for k, x in vector(text, weights)], labels.index(label)) for text, label in rows]
    proportions = Counter(y for _, y in features)
    balance = {y: math.sqrt(len(rows) / (len(labels) * freq)) for y, freq in proportions.items()}
    bias = [0.0] * len(labels)
    rng = random.Random(SEED)
    for epoch in range(32):
        rng.shuffle(features)
        rate = 0.45 / math.sqrt(1 + epoch / 4)
        for terms, y in features:
            logits = bias[:]
            for row, value in terms:
                for i in range(len(labels)):
                    logits[i] += row[i + 1] * value
            maximum = max(logits)
            exp = [math.exp(s - maximum) for s in logits]
            total = sum(exp)
            delta = [rate * balance[y] * ((i == y) - e / total) for i, e in enumerate(exp)]
            for i, d in enumerate(delta):
                bias[i] += d
            for row, value in terms:
                for i, d in enumerate(delta, start=1):
                    row[i] += d * value
        for row in weights.values():
            for i in range(1, len(row)):
                row[i] *= 0.995
    return dict(format=FORMAT, labels=labels, bias=[round(v, 6) for v in bias],
                weights={key: [round(v, 6) for v in row] for key, row in weights.items()})


def calibrate(model, dev):
    results = [(label, *rank(text, model)) for text, label in dev]
    margins = {}
    retained = {}
    for kind in LABELS[:-1]:
        # Select a proposal threshold. The separate evidence gate determines eligibility for display.
        for limit in (0.35, 0.6, 0.85, 1.1, 1.35, 1.6, 1.85, 2.1, 2.35, 2.6, 3.0, 3.5):
            hits = [label == kind for label, top, gap in results if top == kind and gap >= limit]
            if len(hits) >= 6 and sum(hits) >= 0.90 * len(hits):
                margins[kind] = limit
                retained[kind] = dict(correct=sum(hits), proposed=len(hits))
                break
    model.update(minimum_margin=margins, calibration_proposals=retained)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--crosswoz', type=Path, default=CROSS, help='CrossWOZ train/dev sample JSON')
    parser.add_argument('--output', type=Path, default=MODEL, help='Path to write the fitted JSON weights')
    args = parser.parse_args()
    rows, dev, provenance = dataset(args.crosswoz)
    model = fit(rows)
    model['provenance'] = provenance
    calibrate(model, dev)
    args.output.write_bytes((json.dumps(model, ensure_ascii=False, separators=(',', ':')) + '\n').encode())
    print(provenance, model['minimum_margin'], model['calibration_proposals'], sha256(args.output.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
