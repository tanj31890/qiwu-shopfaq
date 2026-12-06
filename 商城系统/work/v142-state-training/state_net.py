"""Shared Chinese encoder with operation, evidence and raw-text span heads."""
from pathlib import Path
import sys

import torch
from transformers import AutoModel, AutoTokenizer

from examples import text

LABELS = {'operation': ['carry','set','clear'], 'evidence': ['support','conflict','unknown','no_evidence']}
ROLES = ('owner','field','condition')


def render(row):
    turns = row['turns']
    indexes = range(max(0, len(turns) - 8) if row.get('history', True) else len(turns) - 1, len(turns))
    chunks, sections, cursor = [], [], 0
    for i in indexes:
        role = '客服 ' if isinstance(turns[i], dict) and turns[i]['role'] == 'assistant' else '买家 '
        raw = text(turns[i])
        block = role + raw + '\n'
        sections.append((cursor + len(role),cursor + len(role) + len(raw),i))
        chunks.append(block)
        cursor += len(block)
    question = ''
    if row.get('focus') is not None:
        i,a,b = row['focus']
        question = '\n本次子问 ' + text(turns[i])[a:b]
    return ''.join(chunks), row['card'] + question, sections


def batch(tokenizer, rows, length, device):
    values = [render(row) for row in rows]
    packed = tokenizer([x[0] for x in values], [x[1] for x in values], max_length=length, truncation='longest_first',
                       padding=True, return_offsets_mapping=True, return_tensors='pt')
    offsets = packed.pop('offset_mapping').tolist()
    mapped = []
    for i, pair in enumerate(values):
        mapping = []
        for sequence, (a,b) in zip(packed.sequence_ids(i), offsets[i], strict=True):
            member = next(((t,a-x,b-x) for x,y,t in pair[2] if x <= a < b <= y), None) if sequence == 0 else None
            mapping.append(member)
        mapped.append(mapping)
    mask = torch.tensor([[p is not None for p in raw] for raw in mapped], device=device)
    return packed.to(device), mask, mapped


def locate(token_spans, gold):
    if gold is None or len(gold) != 3:
        return None
    t,a,b = gold
    first = next((i for i,p in enumerate(token_spans) if p and p[0]==t and p[1]<=a<p[2]), None)
    last = next((i for i,p in enumerate(token_spans) if p and p[0]==t and p[1]<b<=p[2]), None)
    return (first,last) if first is not None and last is not None and first <= last else None


def pointer(logits, mapping, region=None, max_span=40):
    indexed = [i for i,p in enumerate(mapping) if p and (not region or (p[0] == region[0] and region[1] <= p[1] < p[2] <= region[2]))]
    best = None
    left, right = logits.tolist()
    for j,i in enumerate(indexed):
        t,a,_ = mapping[i]
        for k in indexed[j:j+max_span]:
            u,_,b = mapping[k]
            if t != u or b-a > 120:
                break
            score=left[i]+right[k]
            if best is None or score > best[0]:
                best = (score,[t,a,b])
    return best[1] if best else None


class StateNet(torch.nn.Module):
    def __init__(self, base, layers):
        super().__init__()
        self.encoder = AutoModel.from_pretrained(base, local_files_only=True, trust_remote_code=False, weights_only=True)
        self.encoder.requires_grad_(False)
        if layers:
            self.encoder.encoder.layer[-layers:].requires_grad_(True)
        size = self.encoder.config.hidden_size
        self.classifiers = torch.nn.ModuleDict({task:torch.nn.Linear(size,len(labels)) for task,labels in LABELS.items()})
        self.pointers = torch.nn.ModuleDict({role:torch.nn.Linear(size,2) for role in ROLES})

    def forward(self, inputs, mask, task):
        encoded = self.encoder(**inputs).last_hidden_state
        logits = self.classifiers[task](encoded[:,0])
        pointers = {role:head(encoded).transpose(1,2).masked_fill(~mask[:,None,:],-1e4) for role,head in self.pointers.items()}
        return logits,pointers


def initialize(base, layers, device):
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True, trust_remote_code=False)
    tokenizer.truncation_side='left'
    model = StateNet(base,layers).to(device)
    return model,tokenizer
