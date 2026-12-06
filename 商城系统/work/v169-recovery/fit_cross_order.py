"""Warm-start the trained service encoder and head on terse order-neutral fragments."""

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

from cross_order import FORMAT, order_proposal_allowed, resolve_cross_intent
from fit_service_ellipsis import IntentResidual
from fit_service_intent_model import record_digest
from fit_service_plan import partitions as earlier_rows
from service_coordination import continued_model
from service_intent_model import LABELS, grams, logits, vector
from service_plan import WEIGHT as PRIOR, plan_model, task_intent


DATA = Path(__file__).with_name('cross-order-training.json')
PIN = 'ba3ff97633564e31a22d93455647c606dff45016dfc2fffacaf6708cdceb7a3c'
SEED = 78293
EPOCHS = 26
LEARNING_RATE = .007


def partitions():
    prior, recent, _, used = earlier_rows()
    data = json.loads(DATA.read_bytes())
    final = []
    for partition in ('train','dev'):
        if set(data[partition]) != set(LABELS):
            raise ValueError(f'Unexpected fragment labels in {partition}')
        rows = [('查一下'+normalize('NFKC', text).strip(), label)
                for label, texts in data[partition].items() for text in texts]
        keys = {text for text,_ in rows}
        if len(keys)!=len(rows) or keys & used:
            raise ValueError(f'Duplicate fragment in {partition}: {sorted(keys & used)}')
        used |= keys
        final.append(rows)
    return prior+recent, *final


def make_batch(rows, indices):
    tokens, offsets, coefficients = [], [], []
    for i in indices:
        offsets.append(len(tokens))
        for token, value in rows[i]:
            tokens.append(token)
            coefficients.append(value)
    return (torch.tensor(tokens, dtype=torch.long), torch.tensor(offsets, dtype=torch.long),
            torch.tensor(coefficients, dtype=torch.float32))


def fit(start, replay, additions):
    examples = replay+additions
    frequency = Counter(term for text,_ in examples for term in grams(text))
    inherited = start['embeddings']
    features = sorted(set(inherited) | {term for term,n in frequency.items() if n>=2})
    vocabulary = {term: [inherited[term][0] if term in inherited else
                         1+math.log((len(examples)+1)/(frequency[term]+1)), i]
                  for i,term in enumerate(features)}
    encoded = [[(vocabulary[term][1], weight) for term,weight in vector(text, vocabulary)] for text,_ in examples]
    parent = continued_model()
    base = torch.tensor([logits(text,parent) for text,_ in examples])
    targets = torch.tensor([LABELS.index(label) for _,label in examples])
    network = IntentResidual(len(vocabulary))
    with torch.no_grad():
        network.embedding.weight.zero_()
        indices = [vocabulary[term][1] for term in inherited]
        network.embedding.weight[indices] = torch.tensor([row[1:] for row in inherited.values()])
        network.hidden_bias.copy_(torch.tensor(start['hidden_bias']))
        network.head.weight.copy_(torch.tensor(start['output']))
        network.head.bias.copy_(torch.tensor(start['output_bias']))
        teacher = network(*make_batch(encoded,range(len(replay)))).detach()
    optimizer = torch.optim.AdamW(network.parameters(), lr=LEARNING_RATE, weight_decay=.015)
    generator = random.Random(SEED)
    losses = []
    for epoch in range(EPOCHS):
        order = list(range(len(examples))) + list(range(len(replay),len(examples)))*4
        generator.shuffle(order)
        optimizer.param_groups[0]['lr'] = LEARNING_RATE*(1+math.cos(math.pi*epoch/EPOCHS))/2
        total = 0.
        for i in range(0,len(order),48):
            ids = order[i:i+48]
            residual = network(*make_batch(encoded,ids))
            keep = [(j,index) for j,index in enumerate(ids) if index < len(replay)]
            loss = nn.functional.cross_entropy(base[ids]+residual,targets[ids])
            if keep:
                batch_rows,teacher_rows = zip(*keep)
                loss += .08*nn.functional.mse_loss(residual[list(batch_rows)],teacher[list(teacher_rows)])
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            total += loss.item()*len(ids)
        losses.append(round(total/len(order),6))

    def rounded(tensor):
        return [round(value,6) for value in tensor.detach().tolist()]

    return dict(format=FORMAT,labels=LABELS, embeddings={
        term:[round(weight,6), *rounded(network.embedding.weight[index])]
        for term,(weight,index) in vocabulary.items()
    },hidden_bias=rounded(network.hidden_bias),output=[rounded(row) for row in network.head.weight],
       output_bias=rounded(network.head.bias),loss=losses)


def calibration(model, dev, prior):
    candidates = [(text,label) for text,label in dev if order_proposal_allowed(text)
                  and not (task_intent(text,'continued') or resolve_cross_intent(text,prior))]
    margins = {}
    for label in LABELS[:-1]:
        options = []
        for gap in (.75,.9,1.2,1.5,1.8,2.1,2.5,2.8,3.2,3.8,4.5,5.5,6.5):
            candidate = dict(model,minimum_margin={label:gap})
            supported = [truth for text,truth in candidates if resolve_cross_intent(text,candidate)==label]
            if supported and all(item==label for item in supported):
                options.append((len(supported),gap))
        if options:
            margins[label] = max(options,key=lambda value:(value[0],-value[1]))[1]
    return margins, len(candidates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if sha256(PRIOR.read_bytes()).hexdigest()!=PIN:
        raise ValueError('The approved multi-product head is required for warm start')
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(SEED)
    old,new,dev=partitions()
    parent = plan_model()
    model = fit(parent,old,new)
    model['minimum_margin'], uncertain = calibration(model,dev,parent)
    model['parent_calibration'], _ = calibration(parent,dev,parent)
    model['provenance'] = dict(parent_sha256=PIN, seed=SEED, epochs=EPOCHS, rate=LEARNING_RATE,
                               replay_rows=len(old), added_rows=len(new), calibration_rows=len(dev),
                               unresolved_calibration_rows=uncertain,
                               training_sha256=record_digest(new), calibration_sha256=record_digest(dev))
    with args.output.open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(model,stream,ensure_ascii=False,separators=(',',':'))
        stream.write('\n')
    print(dict(weights_sha256=sha256(args.output.read_bytes()).hexdigest(),provenance=model['provenance'],
               thresholds=model['minimum_margin'],recalibrated_parent=model['parent_calibration']))


if __name__=='__main__':
    main()
