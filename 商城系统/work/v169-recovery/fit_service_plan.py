"""Continue the approved neural output head on merchandise-neutral task fragments."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import random
from unicodedata import normalize

import torch
from torch import nn

from fit_service_ellipsis import partitions as history_partitions
from fit_service_intent_model import record_digest
from purchase_scope import text_embedding
from service_coordination import continued_model
from service_ellipsis import WEIGHT as PARENT, ellipsis_model, resolve_shared
from service_intent_model import LABELS, logits
from service_plan import FORMAT, resolve_fragments


DATA = Path(__file__).with_name('service-plan-data.json')
PIN = '389612a6ca27234ee766a6775d3e0ab3da4fe70e07e0d4562d8215273a18186e'
SEED = 49413
EPOCHS = 30


def partitions():
    old, recent, _, used = history_partitions()
    groups = json.loads(DATA.read_bytes())
    data = []
    for split in ('train', 'dev'):
        if set(groups[split]) != set(LABELS):
            raise ValueError(f'Unexpected {split} labels')
        rows = [('查一下'+normalize('NFKC', text).strip(), label)
                for label, examples in groups[split].items() for text in examples]
        unique = {text for text, _ in rows}
        if len(unique) != len(rows) or unique & used:
            raise ValueError(f'Duplicate {split} fragments: {sorted(unique & used)}')
        used |= unique
        data.append(rows)
    return old+recent, *data, used


def train(replay, added, base):
    samples = replay+added
    parent = continued_model()
    x = torch.tensor([text_embedding(text) for text, _ in samples])
    frozen_logits = torch.tensor([logits(text, parent) for text, _ in samples])
    target = torch.tensor([LABELS.index(label) for _, label in samples])
    head = nn.Linear(x.shape[1], len(LABELS))
    with torch.no_grad():
        head.weight.copy_(torch.tensor(base['output']))
        head.bias.copy_(torch.tensor(base['output_bias']))
        teacher = head(x).detach()
    optimizer = torch.optim.AdamW(head.parameters(), lr=.015, weight_decay=.01)
    rng = random.Random(SEED)
    losses = []
    for _ in range(EPOCHS):
        order = list(range(len(samples))) + list(range(len(replay),len(samples)))*5
        rng.shuffle(order)
        total = 0.
        for start in range(0, len(order), 48):
            batch = order[start:start+48]
            current = head(x[batch])
            retain = torch.tensor([float(i<len(replay)) for i in batch])
            loss = nn.functional.cross_entropy(frozen_logits[batch]+current, target[batch])
            loss += .10*(retain*(teacher[batch]-current).square().mean(dim=1)).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            total += loss.item()*len(batch)
        losses.append(round(total/len(order),6))
    return dict(output=[[round(val,6) for val in row] for row in head.weight.detach().tolist()],
                output_bias=[round(val,6) for val in head.bias.detach().tolist()], loss=losses)


def calibrate(model, examples, base):
    reference = continued_model()
    rows = [(text, truth) for text, truth in examples
            if not (resolve_shared(text, reference) or resolve_fragments(text, base))]
    results = {}
    for label in LABELS[:-1]:
        choices = []
        for gap in (.15, .35, .55, .75, 1., 1.3, 1.6, 2.0, 2.4, 2.8, 3.3, 4., 5.):
            model['minimum_margin'] = {label:gap}
            hits = [truth for text,truth in rows if resolve_fragments(text, model)==label]
            if hits and all(truth==label for truth in hits):
                choices.append((len(hits),gap))
        if choices:
            results[label] = max(choices)[1]
    return results, len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sha256(PARENT.read_bytes()).hexdigest() != PIN:
        raise ValueError('Only continue the approved neural head')
    torch.manual_seed(SEED)
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    replay, added, dev, _ = partitions()
    base = ellipsis_model()
    weights = train(replay, added, base)
    thresholds, unresolved = calibrate(dict(base, **weights), dev, base)
    model = dict(format=FORMAT, labels=LABELS, **weights, minimum_margin=thresholds,
                 provenance=dict(parent_sha256=PIN, seed=SEED, epochs=EPOCHS, replay_rows=len(replay),
                                 added_rows=len(added), calibration_rows=len(dev), unresolved_calibration_rows=unresolved,
                                 training_sha256=record_digest(added), calibration_sha256=record_digest(dev)))
    with args.output.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(model, stream, ensure_ascii=False, separators=(',',':'))
        stream.write('\n')
    print(dict(sha256=sha256(args.output.read_bytes()).hexdigest(), provenance=model['provenance'],
               thresholds=thresholds))


if __name__ == '__main__':
    main()
