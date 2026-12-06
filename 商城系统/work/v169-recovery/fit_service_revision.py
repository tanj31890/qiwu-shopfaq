"""Continue the accepted service head on revised requests with original training replay."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from unicodedata import normalize

from fit_service_intent_model import dataset, record_digest
from service_intent import classify_service_intent
from service_intent_model import LABELS, MODEL, grams, vector
from service_revision import proposal


DATA = Path(__file__).with_name('service-revision-data.json')
PARENT_SHA256 = 'c83064b30d37104c4005c62684b4b37b34e7140b25174a80d806c31d05eb46a9'
SEED = 86227
EPOCHS = 18


def partitions(path=DATA):
    original, original_dev, _ = dataset()
    data = json.loads(path.read_bytes())
    sets = [[(normalize('NFKC', message).strip(), label) for label, messages in data[key].items()
             for message in messages] for key in ('train', 'dev')]
    used = {normalize('NFKC', text).strip() for text, _ in original + original_dev}
    for split in sets:
        texts = {text for text, _ in split}
        if len(texts) != len(split) or texts & used or any(label not in LABELS for _, label in split):
            raise ValueError('The revision partitions repeat a question or contain an unknown label')
        used.update(texts)
    return original, *sets, used


def fit(parent, original, added, *, seed=SEED, epochs=EPOCHS):
    rows = original + added
    frequency = Counter()
    for text, _ in rows:
        frequency.update(grams(text).keys())
    weights = {key: values[:] for key, values in parent['weights'].items()}
    for key, count in sorted(frequency.items()):
        if key not in weights and len(key) <= 3 and count >= 2:
            weights[key] = [1 + math.log((1 + len(rows)) / (1 + count))] + [0.0] * len(LABELS)
    encoded = [([(weights[key], value) for key, value in vector(text, weights)], LABELS.index(label))
               for text, label in rows]
    original_count = len(original)
    bias = parent['bias'][:]
    rng = random.Random(seed)
    for epoch in range(epochs):
        # Repeat the focused rows within every epoch and retain each original example.
        order = list(range(len(rows))) + list(range(original_count, len(rows))) * 3
        rng.shuffle(order)
        rate = .18 / math.sqrt(1 + epoch / 5)
        for index in order:
            terms, target = encoded[index]
            scores = bias[:]
            for row, value in terms:
                for lane, coefficient in enumerate(row[1:]):
                    scores[lane] += value * coefficient
            maximum = max(scores)
            probabilities = [math.exp(score - maximum) for score in scores]
            total = sum(probabilities)
            delta = [rate * (float(lane == target) - value / total) for lane, value in enumerate(probabilities)]
            for lane, update in enumerate(delta):
                bias[lane] += update
            for row, value in terms:
                for lane, update in enumerate(delta, start=1):
                    row[lane] += value * update
    return dict(format=parent['format'], labels=LABELS, bias=[round(value, 6) for value in bias],
                weights={key: [round(value, 6) for value in row] for key, row in weights.items()})


def calibrate(model, dev):
    remaining = [(text, truth) for text, truth in dev if classify_service_intent(text) is None]
    selected = {}
    for lane in LABELS[:-1]:
        choices = []
        for margin in (.12, .25, .4, .55, .7, .9, 1.1, 1.35, 1.75, 2.15):
            model['minimum_margin'] = {lane: margin}
            accepted = [truth for text, truth in remaining if classify_service_intent(
                text, proposal=lambda message: proposal(message, model)) == lane]
            if accepted and all(truth == lane for truth in accepted):
                choices.append((len(accepted), margin))
        if choices:
            selected[lane] = max(choices)[1]
    model['minimum_margin'] = selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    data = MODEL.read_bytes()
    if sha256(data).hexdigest() != PARENT_SHA256:
        raise ValueError('Revision must continue from the accepted service model')
    original, added, dev, _ = partitions()
    model = fit(json.loads(data), original, added)
    calibrate(model, dev)
    model['provenance'] = dict(parent_sha256=PARENT_SHA256, seed=SEED, epochs=EPOCHS,
                               replay_rows=len(original), added_rows=len(added), dev_rows=len(dev),
                               added_sha256=record_digest(added), dev_sha256=record_digest(dev))
    with args.output.open('x', encoding='utf-8', newline='\n') as handle:
        json.dump(model, handle, ensure_ascii=False, separators=(',', ':'))
        handle.write('\n')
    print(dict(training=model['provenance'], calibrated_margins=model['minimum_margin'],
               sha256=sha256(args.output.read_bytes()).hexdigest()))


if __name__ == '__main__':
    main()
