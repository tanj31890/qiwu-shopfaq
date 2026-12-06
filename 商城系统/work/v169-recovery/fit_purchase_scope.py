"""Train a calibrated order-line matcher from the approved text encoder and listing evidence."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import random

import torch
from torch import nn

from purchase_scope import features, normalized, ordered_candidates
from service_ellipsis import WEIGHT as TRANSFER


DATA = Path(__file__).with_name('purchase-scope-data.json')
PIN = '389612a6ca27234ee766a6775d3e0ab3da4fe70e07e0d4562d8215273a18186e'
SEED = 77891
WIDTH = 16
EPOCHS = 32


def partitions():
    payload = json.loads(DATA.read_bytes())
    seen = set()
    for name in ('train', 'dev'):
        for titles, aliases in payload[name]:
            values = {normalized(item) for item in titles+aliases}
            if not values or values & seen:
                raise ValueError(f'Product families must be disjoint across training and calibration ({name})')
            seen.update(values)
    if seen & {normalized(item) for item in payload['dev_missing']}:
        raise ValueError('A missing item overlaps an annotated product')
    return payload


def encode(groups):
    """Include difficult lexical neighbors and a broad deterministic sample of other listings."""
    rng = random.Random(SEED)
    inputs, labels = [], []
    for wanted, (_, aliases) in enumerate(groups):
        for alias in aliases:
            scored = [(index, features(alias, titles)) for index, (titles, _) in enumerate(groups)]
            negatives = sorted((pair for pair in scored if pair[0] != wanted),
                               key=lambda pair: sum(pair[1][:3]), reverse=True)
            selected = negatives[:5] + rng.sample(negatives[5:], 6)
            for index, vector in [scored[wanted], *selected]:
                inputs.append(vector)
                labels.append(float(index == wanted))
    return torch.tensor(inputs), torch.tensor(labels).unsqueeze(1)


def calibration(data, model, arm='learned'):
    options = [(str(i), titles) for i, (titles, _) in enumerate(data['dev'])]
    scored = []
    for i, (_, aliases) in enumerate(data['dev']):
        for query in aliases:
            scored.append((str(i), ordered_candidates(query, options, arm=arm, model=model)))
    for query in data['dev_missing']:
        scored.append((None, ordered_candidates(query, options, arm=arm, model=model)))
    valid = []
    thresholds = sorted({ranks[0][0]-1e-9 for _, ranks in scored if ranks})
    margins = sorted({max(1e-9, ranks[0][0]-ranks[1][0]-1e-9) for _, ranks in scored if len(ranks)>1} | {1e-9})
    for threshold in thresholds:
        for margin in margins:
            matches = []
            for expected, ranks in scored:
                if ranks and ranks[0][0] >= threshold and (len(ranks)==1 or ranks[0][0]-ranks[1][0] >= margin):
                    matches.append(ranks[0][1] == expected)
            if matches and all(matches):
                valid.append((len(matches), threshold, margin))
    if not valid:
        raise ValueError(f'No zero-error threshold for the independent calibration set ({arm})')
    covered, threshold, margin = max(valid)
    return dict(threshold=threshold, margin=margin, dev_correct=covered, dev_errors=0, dev_cases=len(scored))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sha256(TRANSFER.read_bytes()).hexdigest() != PIN:
        raise ValueError('Expected approved v169 shared-request text features')
    data = partitions()
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(SEED)
    x, y = encode(data['train'])
    model = nn.Sequential(nn.Linear(x.shape[1], WIDTH), nn.Tanh(), nn.Linear(WIDTH, 1))
    optimizer = torch.optim.AdamW(model.parameters(), lr=.012, weight_decay=.02)
    losses = []
    for _ in range(EPOCHS):
        total = 0.
        for indices in torch.randperm(len(x)).split(64):
            expected = y[indices]
            predictions = model(x[indices])
            loss = nn.functional.binary_cross_entropy_with_logits(predictions, expected, pos_weight=torch.tensor(4.0))
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            total += loss.item() * len(indices)
        losses.append(round(total/len(x), 6))

    def rounded(tensor):
        return [round(value, 6) for value in tensor.detach().tolist()]

    weights = dict(format='shopfaq-purchase-confirmation-v1', hidden=[rounded(row) for row in model[0].weight],
                   bias=rounded(model[0].bias), output=rounded(model[2].weight[0]), offset=rounded(model[2].bias)[0],
                   provenance=dict(parent_sha256=PIN, seed=SEED, epochs=EPOCHS, hidden_width=WIDTH,
                                   train_families=len(data['train']), dev_families=len(data['dev']),
                                   trained_pairs=len(x), data_sha256=sha256(DATA.read_bytes()).hexdigest(), losses=losses))
    weights.update(calibration(data, weights))
    weights['rule_reference'] = calibration(data, weights, arm='rules')
    with args.output.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(weights, stream, ensure_ascii=False, separators=(',', ':'))
        stream.write('\n')
    print({key: weights[key] for key in ('threshold', 'margin', 'dev_correct', 'dev_errors', 'dev_cases',
                                        'rule_reference', 'provenance')})


if __name__ == '__main__':
    main()
