"""Convert public dialogue updates and audited product spans into model rows."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random


def read(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def text(turn):
    return turn if isinstance(turn, str) else turn['content']


def find_span(turns, value, strict=True):
    if not isinstance(value, str) or not value.strip():
        return None
    folded = value.casefold()
    length = len(value)
    for i in range(len(turns) - 1, -1, -1):
        utterance = text(turns[i])
        if strict and isinstance(turns[i], dict) and turns[i]['role'] != 'user':
            continue
        lower = utterance.casefold()
        if len(lower) != len(utterance) or len(folded) != length or folded not in lower:
            continue
        start = lower.rfind(folded)
        return [i, start, start + length]
    return None


def crosswoz(path, limit, seed, with_history=True):
    """Gold states only derive operations and labels. Dialogue and slot name are inputs."""
    state = defaultdict(dict)
    buckets = defaultdict(list)
    for row in read(path):
        dialogue = row['dialogue_id']
        turns = row['turns']
        before = state[dialogue]
        active = row['state']
        updates = {(u['domain'], u['slot']): u for u in row['updates']}
        carries = [(domain, slot) for domain, slots in before.items() for slot in slots
                   if (domain, slot) not in updates and slot in active.get(domain, {})]
        # At most one unchanged slot per user turn, chosen by a reproducible hash.
        if carries:
            domain, slot = min(carries, key=lambda key: sha256(repr((row['id'], key)).encode()).digest())
            updates[domain, slot] = {'op': 'carry'}
        state[dialogue] = active
        for (domain, slot), event in updates.items():
            anchor = find_span(turns, event.get('value')) if event['op'] == 'set' else None
            buckets[event['op']].append(dict(id=f'{row["id"]}/{domain}/{slot}', group=dialogue,
                turns=turns, focus=None, card=f'对话槽位 {domain} / {slot}', task='operation',
                label=event['op'], spans={'condition': anchor} if anchor else {}, history=with_history))
    if limit:
        rng = random.Random(seed)
        for group in buckets.values():
            rng.shuffle(group)
        counts = {key: min(len(rows), max(1, round(limit * len(rows) / sum(map(len,buckets.values()))))) for key,rows in buckets.items()}
        subsets = [rows[:counts[key]] for key,rows in buckets.items()]
    else:
        subsets = buckets.values()
    return [r for group in subsets for r in group]


def audited_product(path, span_path=None, limit=0):
    """Use maskable candidate supervision and recorded raw spans only."""
    supervision = {r['id']: r for r in read(span_path)} if span_path else {}
    rows = []
    for row in read(path):
        gold = supervision.get(row['id'], {})
        roles = defaultdict(list)
        for kind, target in gold.get('targets', []):
            if kind == 'request' and len(target) == 8:
                for role, *span in target[-1]:
                    roles[role].append(span)
        reviewed=[c for c in row['candidates'] if c.get('supervised', True)]
        weight=(.4 if row.get('provenance')=='synthetic_reviewed_train_only' else 1.)/max(1,len(reviewed))
        for candidate in reviewed:
            spans = {}
            if candidate['label'] == 'support':
                formal = candidate['text'].splitlines()[0].removeprefix('商品 ')
                owner = find_span(row['turns'], formal)
                field = next(iter(roles['measure']), None)
                typed = gold.get('spans', {})
                spans.update({k:v for k,v in dict(owner=owner,field=field).items() if v})
                spans.update({k:v for k,v in typed.items() if k in {'owner','field','condition'} and v})
            rows.append(dict(id=f'{row["id"]}/{candidate["id"]}', group=row['group'], turns=row['turns'],
                             focus=row.get('focus'), card=candidate['text'], task='evidence', label=candidate['label'],
                             spans=spans, history=True, weight=weight, query=row['id']))
    return rows[:limit] if limit else rows


def assert_disjoint(*splits):
    seen = set()
    for rows in splits:
        groups = {r['group'] for r in rows}
        if seen & groups:
            raise ValueError('Dialogue group overlaps another split')
        seen.update(groups)


