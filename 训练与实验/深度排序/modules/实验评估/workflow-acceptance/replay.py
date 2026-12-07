"""Read-only replay of the previously exposed ePQA and hetPQA panels."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    h = sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def historical(root):
    old, new = [read(root / 'runs/v150-coverage' / (arm + '-cpu.json'))
                for arm in ('incumbent', 'candidate')]
    if old['pins']['input'] != new['pins']['input']:
        raise ValueError('Different CPU panels')
    for scores, ck in ((old, 'v149/large-mixed-wide'), (new, 'v150')):
        if scores['pins']['checkpoint'] != digest(root / 'runs' / ck / 'selected.pt'):
            raise ValueError('CPU cache checkpoint mismatch')
    results = {}
    seen = set()
    for a, b in zip(old['cases'], new['cases'], strict=True):
        if any(a[k] != b[k] for k in ('id', 'family', 'partition', 'has_gold')) or a['id'] in seen:
            raise ValueError('Incorrect ePQA pairing')
        seen.add(a['id'])
        totals = results.setdefault(a['partition'], {})
        accept_a = a['margin'] >= old['original_margin']
        accept_b = b['margin'] >= new['original_margin']
        for name, accept, item in [('v149', accept_a, a), ('v150', accept_b, b),
                                   ('shadow_v149_permission_v150_ranking', accept_a, b)]:
            counts = totals.setdefault(name, Counter())
            counts['correct_accept'] += bool(accept and item['top_is_gold'])
            counts['wrong_accept'] += bool(accept and not item['top_is_gold'])
            counts['null_correct'] += bool(not accept and not item['has_gold'])
            counts['total'] += 1
    folders = root / 'runs/v151'
    baseline, candidate = [read(folders / (arm + '-evaluation.json')) for arm in ('baseline','candidate')]
    if baseline['dataset'] != candidate['dataset']:
        raise ValueError('Different hetPQA panels')
    if baseline['checkpoint'] != old['pins']['checkpoint'] or candidate['checkpoint'] != digest(folders / 'selected.pt'):
        raise ValueError('hetPQA cache checkpoint mismatch')
    def index(report):
        rows = report['results']['hetpqa']['paired_cases']
        indexed = {r['case_id']: r for r in rows}
        if len(indexed) != len(rows):
            raise ValueError('Repeated hetPQA qid')
        return indexed
    x, y = index(baseline), index(candidate)
    if x.keys() != y.keys():
        raise ValueError('Different hetPQA identities')
    changes = {}
    def outcome(row):
        if row['wrong_accept']:
            return 'wrong_accept'
        if row['has_relevant']:
            return 'correct_accept' if row['correct'] else 'abstain'
        return 'null_correct'
    for qid, a in x.items():
        b = y[qid]
        if (a['asin'], a['has_relevant']) != (b['asin'], b['has_relevant']):
            raise ValueError('Changed hetPQA identity or label')
        group = changes.setdefault('relevant' if a['has_relevant'] else 'empty', Counter())
        group[outcome(a) + ' -> ' + outcome(b)] += 1
    return {'v150_exposed': results, 'v151_hetpqa_paired_transitions': changes}


if __name__ == '__main__':
    print(json.dumps(historical(Path.home() / 'shopfaq107'), sort_keys=True))
