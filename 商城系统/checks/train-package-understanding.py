"""Train a small package extraction head without altering the local BGE weights."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import runpy
from unicodedata import normalize

import torch
from torch.nn import functional as F

import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"work/v169-recovery"))
from package_understanding import CHECKPOINT, LAYERS, MINIMUM, LocalEncoder, decode, make_head


def best_span(text, tags, kind):
    spans = []
    start = None
    for position, tag in enumerate([*tags, 0]):
        if tag == kind:
            if start is None:
                start = position
        elif start is not None:
            spans.append(text[start:position])
            start = None
    return max(spans, key=len, default=None)


def encoded(examples, encoder, batch=32):
    ordered = sorted(examples, key=lambda row: len(row[0]))
    output = []
    for start in range(0, len(ordered), batch):
        rows = ordered[start:start + batch]
        features, offsets = encoder.encode([text for text, _, _ in rows])
        for (text, label, chars), matrix, positions in zip(rows, features, offsets):
            tags = [max(Counter(chars[left:right]), key=Counter(chars[left:right]).get) if right > left else 0
                    for left, right in positions]
            bounds = []
            for kind in (1, 2):
                hit = [index for index, (left, right) in enumerate(positions) if kind in chars[left:right]]
                bounds.extend((hit[0], hit[-1]) if hit else (0, 0))
            output.append((matrix[:len(positions)].to(torch.float16), text, label, chars, positions, tags, bounds))
    return output


def batches(items, batch=64):
    for i in range(0, len(items), batch):
        rows = items[i:i + batch]
        length = torch.tensor([len(row[0]) for row in rows])
        features = torch.nn.utils.rnn.pad_sequence([row[0].float() for row in rows], batch_first=True)
        tags = torch.nn.utils.rnn.pad_sequence([torch.tensor(row[-2]) for row in rows], batch_first=True, padding_value=-100)
        boundaries = torch.tensor([row[-1] for row in rows])
        labels = torch.tensor([row[2] for row in rows])
        yield rows, features, length, labels, tags, boundaries


@torch.inference_mode()
def evaluate(model, data, span):
    scores = Counter()
    for rows, features, length, _, _, _ in batches(data):
        logits, tags, bounds = model(features, length)
        for (_, text, label, chars, offsets, _, _), confidence, raw, pointer in zip(rows, logits.softmax(-1), tags, bounds):
            probability, predicted = confidence.max(0)
            predicted = int(predicted) if float(probability) >= MINIMUM else 0
            result = decode(text, offsets, raw.tolist(), pointer.tolist()) if predicted else (None, None)
            expected = tuple(span(text, chars, kind) for kind in (1, 2))
            if label:
                scores['answerable'] += 1
                scores['intent'] += predicted == label
                scores['object'] += predicted == label and result[0] == expected[0]
                scores['exact'] += predicted == label and result == expected
            else:
                scores['negative'] += 1
                scores['false'] += predicted != 0 and result[0] is not None
    return dict(scores)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, default=ROOT / 'models' / 'bge-reranker-v2-m3')
    parser.add_argument('--layers', type=int, default=LAYERS)
    parser.add_argument('--epochs', type=int, default=8)
    parser.add_argument('--repeats', type=int, default=20)
    parser.add_argument('--dataset', type=Path, default=Path(__file__).with_name('package-training-materials.json'))
    parser.add_argument('--output', type=Path, default=CHECKPOINT)
    args = parser.parse_args()
    torch.set_num_threads(3)
    torch.manual_seed(169)
    material = json.loads(args.dataset.read_bytes())
    train, dev, extended = (material[key] for key in ('train', 'short_dev', 'long_dev'))
    print(json.dumps({'train': len(train), 'short_dev': len(dev), 'long_dev': len(extended), 'layers': args.layers}), flush=True)
    encoder = LocalEncoder(args.base, args.layers)
    train = encoded(train, encoder)
    print('training features ready', flush=True)
    dev = encoded(dev, encoder)
    extended = encoded(extended, encoder)
    print('development features ready', flush=True)
    model = make_head(torch)
    optimizer = torch.optim.AdamW(model.parameters(), lr=.003)
    span_weights = torch.tensor([1., 2.2, 1.7])
    best = float('-inf')
    for epoch in range(args.epochs):
        random.Random(epoch + 99).shuffle(train)
        model.train()
        for _, features, length, labels, tags, bounds in batches(train):
            optimizer.zero_grad()
            logits, spans, pointers = model(features, length)
            loss = F.cross_entropy(logits, labels)
            positives = labels.ne(0)
            if positives.any():
                tag_loss = F.cross_entropy(spans[positives].transpose(1, 2), tags[positives], weight=span_weights)
                pointer_loss = F.cross_entropy(pointers[positives], bounds[positives])
                loss = loss + .55 * tag_loss + .9 * pointer_loss
            loss.backward()
            optimizer.step()
        model.eval()
        short = evaluate(model, dev, best_span)
        long = evaluate(model, extended, best_span)
        print(json.dumps({'epoch': epoch + 1, 'short': short, 'long': long}), flush=True)
        score = sum(report['exact'] + .3 * report['intent'] - 6 * report['false'] for report in (short, long))
        if score > best:
            best = score
            torch.save({'version': 1, 'layers': args.layers, 'weights': model.state_dict(), 'short': short, 'long': long}, args.output)


if __name__ == '__main__':
    main()
