"""Shared, answer-free model input and supervised data handling."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

LABELS = ['support', 'conflict', 'unknown', 'no_evidence']


def digest(path):
    checksum = sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            checksum.update(block)
    return checksum.hexdigest()


def pairs(turns, candidates, focus=None, history=True):
    if not 1 <= len(turns) <= 12 or any(not isinstance(t, str) or not 0 < len(t) <= 1200 for t in turns):
        raise ValueError('Invalid public buyer turns')
    if not 1 <= len(candidates) <= 64:
        raise ValueError('Invalid candidate count')
    if focus is not None and (not isinstance(focus, list) or len(focus) != 3 or
                              any(type(x) is not int for x in focus) or not 0 <= focus[0] < len(turns) or
                              not 0 <= focus[1] < focus[2] <= len(turns[focus[0]])):
        raise ValueError('Invalid question span')
    question = turns[-1] if focus is None else turns[focus[0]][focus[1]:focus[2]]
    context = '\n'.join(turns) if history else turns[-1]
    query = f'买家对话\n{context}\n当前子问\n{question}\n'
    identifiers = set()
    result = []
    for candidate in candidates:
        ref, card = candidate['id'], candidate['text']
        if not isinstance(ref, str) or not ref.startswith('PUBLIC/') or len(ref) > 240 or ref in identifiers:
            raise ValueError('Invalid or repeated public candidate')
        if not isinstance(card, str) or not 0 < len(card) <= 1800:
            raise ValueError('Invalid candidate card')
        identifiers.add(ref)
        result.append((query, card))
    return result


def load_rows(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        rows = [json.loads(line) for line in stream if line.strip()]
    if not rows or len({r['id'] for r in rows}) != len(rows):
        raise ValueError(f'Empty or duplicate rows in {path}')
    return rows


def synthetic(row):
    return row.get('provenance') == 'synthetic_reviewed_train_only'


def flatten(rows, history, synthetic_weight=1.0, *, include_unsupervised=False):
    items = []
    for row in rows:
        turns = [m['content'] if isinstance(m, dict) else m for m in row['turns']]
        focus = row.get('focus')
        if not isinstance(focus, list) or len(focus) != 3 or any(type(v) is not int for v in focus):
            focus = row.get('focus_span')
        candidates = row['candidates']
        text_pairs = pairs(turns, candidates, focus, history)
        supervised = [(i, c) for i, c in enumerate(candidates) if c.get('supervised', True)]
        weight = (synthetic_weight if synthetic(row) else 1.0) / max(1, len(supervised))
        for i, c in enumerate(candidates):
            if c.get('supervised', True) and weight:
                items.append((row['id'], *text_pairs[i], LABELS.index(c['label']), weight))
            elif include_unsupervised:
                items.append((row['id'], *text_pairs[i], -1, 0.0))
    if not items:
        raise ValueError('No supervised candidate comparisons')
    return items


def assert_disjoint(train, dev):
    for field in ('id', 'group', 'families', 'original_documents', 'publishers'):
        def values(rows):
            return {json.dumps(v, sort_keys=True) for row in rows for v in
                    (row.get(field, []) if isinstance(row.get(field), list) else [row.get(field)]) if v is not None}
        if values(train) & values(dev):
            raise ValueError(f'Train and development share {field}')
    def dialogue(rows):
        return {sha256(json.dumps(row['turns'], ensure_ascii=False).encode()).hexdigest() for row in rows}
    if dialogue(train) & dialogue(dev):
        raise ValueError('Train and development share a buyer dialogue')


def label_counts(items):
    return dict(Counter(LABELS[row[3]] for row in items if row[3] >= 0))



