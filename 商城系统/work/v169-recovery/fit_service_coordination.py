"""Warm-start the approved intent head on independent Chinese request clauses."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from unicodedata import normalize

from fit_service_intent_model import record_digest
from fit_service_revision import fit, partitions
from service_coordination import resolve_clause
from service_intent_model import LABELS
from service_revision import WEIGHT as PARENT


DATA = Path(__file__).with_name('service-coordination-data.json')
PARENT_SHA256 = '922ac7b16d1b7e3cc8d0aa01f11484e3236ee0b9874868756fb7d4dc6f468659'
SEED = 45491
EPOCHS = 18


def rows():
    original, previous, _, used = partitions()
    data = json.loads(DATA.read_bytes())
    subsets = []
    for key in ('train', 'dev'):
        sample = [(normalize('NFKC', text).strip(), label) for label, messages in data[key].items() for text in messages]
        texts = {text for text, _ in sample}
        if len(texts) != len(sample) or texts & used or any(label not in LABELS for _, label in sample):
            raise ValueError(f'Overlapping or invalid coordination {key} labels')
        used.update(texts)
        subsets.append(sample)
    return original + previous, *subsets, used


def calibrate(model, dev):
    remaining = [(text, label) for text, label in dev if not resolve_clause(text)]
    selected = {}
    for lane in LABELS[:-1]:
        choices = []
        for margin in (.15, .30, .45, .60, .80, 1., 1.25, 1.55, 1.85, 2.20):
            model['minimum_margin'] = {lane: margin}
            accepted = [label for text, label in remaining if resolve_clause(text, model) == lane]
            if accepted and all(label == lane for label in accepted):
                choices.append((len(accepted), margin))
        if choices:
            selected[lane] = max(choices)[1]
    model['minimum_margin'] = selected


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    parent = PARENT.read_bytes()
    if sha256(parent).hexdigest() != PARENT_SHA256:
        raise ValueError('The continuation requires the approved previous weight')
    replay, added, dev, _ = rows()
    model = fit(json.loads(parent), replay, added, seed=SEED, epochs=EPOCHS)
    calibrate(model, dev)
    model['provenance'] = dict(parent_sha256=PARENT_SHA256, seed=SEED, epochs=EPOCHS,
                               replay_rows=len(replay), added_rows=len(added), calibration_rows=len(dev),
                               added_sha256=record_digest(added), calibration_sha256=record_digest(dev))
    with args.output.open('x', encoding='utf-8', newline='\n') as handle:
        json.dump(model, handle, ensure_ascii=False, separators=(',', ':'))
        handle.write('\n')
    print(model['provenance'],model['minimum_margin'],sha256(args.output.read_bytes()).hexdigest())
