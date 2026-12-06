"""Continue the frozen service classifier with a small neural residual for elided requests."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from unicodedata import normalize

import torch
from torch import nn

from fit_service_coordination import rows
from fit_service_intent_model import record_digest
from service_coordination import WEIGHT as PARENT
from service_ellipsis import FORMAT, neural_proposal, resolve_shared
from service_revision import proposal
from service_intent_model import LABELS, grams, logits, vector


DATA = Path(__file__).with_name('service-ellipsis-data.json')
PIN = 'c272f34caae8d33a97bcb4998c655c8c785acbc2cbad6a0355da77e21d451415'
SEED = 36529
WIDTH = 24
EPOCHS = 22
BATCH = 48


def partitions():
    original, previous, _, used = rows()
    data = json.loads(DATA.read_bytes())
    subsets = []
    for split in ('train', 'dev'):
        if set(data[split]) != set(LABELS):
            raise ValueError('Each partition must include the four routes and an out-of-scope class')
        examples = [('查一下' + normalize('NFKC', text).strip(), label)
                    for label, texts in data[split].items() for text in texts]
        texts = {text for text, _ in examples}
        if len(examples) != len(texts) or texts & used:
            raise ValueError(f'Shared-read examples overlap {split} or an older partition')
        used.update(texts)
        subsets.append(examples)
    return original + previous, *subsets, used


class IntentResidual(nn.Module):
    def __init__(self, vocabulary_size):
        super().__init__()
        self.embedding = nn.EmbeddingBag(vocabulary_size, WIDTH, mode='sum')
        nn.init.normal_(self.embedding.weight, std=.06)
        self.hidden_bias = nn.Parameter(torch.zeros(WIDTH))
        self.head = nn.Linear(WIDTH, len(LABELS))
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

    def forward(self, indices, offsets, weights):
        hidden = self.embedding(indices, offsets, per_sample_weights=weights) + self.hidden_bias
        return self.head(torch.tanh(hidden))


def train(parent, replay, added):
    examples = replay + added
    frequencies = Counter(token for text, _ in examples for token in grams(text))
    vocab = {token: [1 + math.log((len(examples) + 1) / (count + 1)), index]
             for index, (token, count) in enumerate(sorted((token, count) for token, count in frequencies.items()
                                                          if count >= 2))}
    encoded = [[(vocab[token][1], weight) for token, weight in vector(text, vocab)] for text, _ in examples]
    targets = torch.tensor([LABELS.index(label) for _, label in examples])
    baseline = torch.tensor([logits(text, parent) for text, _ in examples])
    model = IntentResidual(len(vocab))
    optimizer = torch.optim.AdamW(model.parameters(), lr=.012, weight_decay=.015)
    rng = random.Random(SEED)
    curve = []
    for epoch in range(EPOCHS):
        order = list(range(len(examples))) + list(range(len(replay), len(examples))) * 3
        rng.shuffle(order)
        optimizer.param_groups[0]['lr'] = .012 * (1 + math.cos(math.pi * epoch / EPOCHS)) / 2
        loss_sum = 0.
        for start in range(0, len(order), BATCH):
            batch = order[start:start+BATCH]
            indices, offsets, weights = [], [], []
            for index in batch:
                offsets.append(len(indices))
                for token, weight in encoded[index]:
                    indices.append(token)
                    weights.append(weight)
            residual = model(torch.tensor(indices, dtype=torch.long), torch.tensor(offsets),
                             torch.tensor(weights, dtype=torch.float32))
            retained = torch.tensor([index < len(replay) for index in batch], dtype=torch.float32)
            loss = nn.functional.cross_entropy(residual + baseline[batch], targets[batch])
            loss += .04 * (retained * residual.square().mean(dim=1)).mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            loss_sum += len(batch)*loss.item()
        curve.append(round(loss_sum/len(order), 6))

    def rounded(tensor):
        return [round(value, 6) for value in tensor.detach().tolist()]

    return dict(format=FORMAT, labels=LABELS,
                embeddings={token: [round(weight, 6), *rounded(model.embedding.weight[index])]
                            for token, (weight, index) in vocab.items()},
                hidden_bias=rounded(model.hidden_bias), output=[rounded(row) for row in model.head.weight],
                output_bias=rounded(model.head.bias), minimum_margin={}, loss=curve)


def calibrate(model, development, propose=neural_proposal):
    remaining = [(text, label) for text, label in development if not resolve_shared(text)]
    thresholds = {}
    for route in LABELS[:-1]:
        candidates = []
        for margin in (.15, .3, .5, .75, 1., 1.3, 1.65, 2., 2.4, 2.8, 3.3, 4.):
            model['minimum_margin'] = {route: margin}
            votes = [truth for text, truth in remaining if
                     resolve_shared(text, model, propose=propose) == route]
            if votes and all(truth == route for truth in votes):
                candidates.append((len(votes), margin))
        if candidates:
            thresholds[route] = max(candidates)[1]
    model['minimum_margin'] = thresholds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--linear-output', type=Path)
    args = parser.parse_args()
    source = PARENT.read_bytes()
    if sha256(source).hexdigest() != PIN:
        raise ValueError('Expected the approved coordination model as frozen logits')
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(SEED)
    old, new, dev, _ = partitions()
    model = train(json.loads(source), old, new)
    calibrate(model, dev)
    model['provenance'] = dict(parent_sha256=PIN, seed=SEED, replay_rows=len(old), added_rows=len(new),
                                calibration_rows=len(dev), epochs=EPOCHS, hidden_width=WIDTH,
                                added_sha256=record_digest(new), calibration_sha256=record_digest(dev))
    with args.output.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(model, stream, ensure_ascii=False, separators=(',', ':'))
        stream.write('\n')
    print(dict(provenance=model['provenance'], loss=model['loss'], minimum_margin=model['minimum_margin'],
               sha256=sha256(args.output.read_bytes()).hexdigest()))
    if args.linear_output:
        from fit_service_revision import fit

        linear = fit(json.loads(source), old, new, seed=SEED, epochs=EPOCHS)
        calibrate(linear, dev, proposal)
        with args.linear_output.open('x', encoding='utf-8', newline='\n') as stream:
            json.dump(linear, stream, ensure_ascii=False, separators=(',', ':'))
            stream.write('\n')
        print(dict(linear_margin=linear['minimum_margin'], linear_sha256=sha256(args.linear_output.read_bytes()).hexdigest()))


if __name__ == '__main__':
    main()
