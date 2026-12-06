"""Selective evidence acceptance for the v153 fictional catalogue text format."""
from collections import Counter
import json
from pathlib import Path
import re
import unicodedata

from replay import digest, read


CARD = re.compile(r'模拟资料｜(?P<source>[^｜]+)｜型号 (?P<sku>[^｜]+)｜修订 (?P<revision>[^｜]+)｜适用工况：(?P<condition>[^。]+)。(?P<field>[^：。]+)：(?P<value>[^。]+)。')
NUMBER = re.compile(r'[-+]?\d+(?:\.\d+)?(?:[\u4e00-\u9fff]+|[A-Za-zμµ%°/]+)')


def normalize(text):
    return unicodedata.normalize('NFKC', text).casefold()


def single(text, options):
    found = {item for item in options if normalize(item) in normalize(text)}
    return found.pop() if len(found) == 1 else None


def resolve(turns, facts):
    """Only visible dialogue and displayed catalogue fields enter this resolver."""
    if not turns or not facts:
        return None
    whole = '\n'.join(turns)
    if any(word in whole for word in ('实物','现场测量','实测我的','我的订单','退款','物流','实际收到')):
        return None
    vocab = {key: {v[key] for v in facts.values()} for key in ('sku','revision','condition','field','source')}
    scope = {}
    for turn in turns:
        for key in ('sku','revision','condition'):
            matches = {v for v in vocab[key] if normalize(v) in normalize(turn)}
            if len(matches) > 1:
                return None
            if key == 'revision':
                revisions = {v.casefold() for v in re.findall(r'(?i)(?<![a-z0-9])r\d+(?![a-z0-9])', normalize(turn))}
                if revisions - {v.casefold() for v in matches}:
                    return None
            if matches:
                value = matches.pop()
                if key == 'sku' and key in scope and scope[key] != value:
                    return None
                scope[key] = value
    field = single(turns[-1], vocab['field'])
    if set(scope) != {'sku','revision','condition'} or field is None:
        return None
    scope['field'] = field
    sources = {v for v in vocab['source'] if normalize(v) in normalize(whole)}
    titles = re.findall('《([^》]+)》', whole)
    if len(sources) > 1 or any(title not in sources for title in titles):
        return None
    if not sources and any(word in whole for word in ('来源','指定文件','只查','只认这份','只看','按照手册')):
        return None
    if sources:
        scope['source'] = sources.pop()
    return scope


def eligible(turns, menu):
    facts = {}
    for key, text in menu.items():
        match = CARD.fullmatch(text)
        if not match:
            return []
        facts[key] = match.groupdict()
    scope = resolve(turns, facts)
    if scope is None:
        return []
    hits = {key: data['value'] for key,data in facts.items()
            if all(data[field] == value for field,value in scope.items()) and NUMBER.fullmatch(data['value'])}
    if len(set(hits.values())) != 1:
        return []
    return list(hits)


def select(supported, rankings):
    if not supported:
        return None
    if not rankings:
        return sorted(supported)[0]
    positions = [{key: index for index, key in enumerate(ranking)} for ranking in rankings]
    if any(not set(supported) <= ranked.keys() for ranked in positions):
        raise ValueError('Supported item missing from ranking')
    return min(supported, key=lambda k: (sum(pos[k] for pos in positions), positions[0][k], k))


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def evaluate(panel, arms=None, families=None):
    seal = read(panel / 'seal.json')
    for name, pin in seal['files_sha256'].items():
        if digest(panel / name) != pin:
            raise ValueError('Incorrect seal: ' + name)
    cards = read(panel / 'cards.json')
    rows = [r for r in lines(panel / 'test.jsonl') if families is None or r['family_id'] in families]
    outcomes = {}
    detailed = {}
    identities = {r['case_id'] for r in rows}
    indexed = {}
    for arm, report in (arms or {}).items():
        mapping = {r['id']: r for r in report['cases']}
        if set(mapping) != identities or len(mapping) != len(report['cases']) or report['pins']['seal'] != digest(panel / 'seal.json'):
            raise ValueError('Incorrect score identities or seal: ' + arm)
        indexed[arm] = mapping
    for row in rows:
        ids = row['ids']
        scope_match = eligible(row['turns'], {key: cards[key] for key in ids})
        rankings, decisions = {}, {}
        for arm, mapping in indexed.items():
            cached = mapping[row['case_id']]
            if cached['ids'] != ids or len(cached['scores']) != len(ids):
                raise ValueError('Incorrect menu or scores')
            scores = dict(zip(ids, cached['scores'], strict=True))
            ordered = sorted(ids, key=lambda k: -scores[k])
            rankings[arm] = ordered
            top = ordered[0]
            decisions[arm] = top if scores[top] - cached['null'] >= arms[arm]['original_margin'] else None
        decisions['text_contract'] = select(scope_match, [])
        if indexed:
            decisions['v150_v151_constrained'] = select(scope_match, [rankings['v151'],rankings['v150']])
            # Fixed shadow diagnostic: consent only applies to the same evidence ID.
            shared = rankings['v150'][0] == rankings['v151'][0]
            decisions['same_top_v151_accept'] = decisions['v151'] if shared else None
        for name, choice in decisions.items():
            counts = outcomes.setdefault(name, Counter())
            positive = choice in row['gold']
            counts['groups'] += 1
            counts['correct_accept'] += positive
            counts['wrong_accept'] += choice is not None and not positive
            counts['null_correct'] += choice is None and not row['gold']
            counts['missed'] += choice is None and bool(row['gold'])
            detailed.setdefault(name,{})[row['case_id']] = positive or (choice is None and not row['gold'])
    for name, correct in detailed.items():
        counts = outcomes[name]
        pairs = [p for p in lines(panel / 'pairs.jsonl') if p['answerable'] in identities]
        counts['pairs_both_correct'] = sum(correct[p['answerable']] and correct[p['insufficient']] for p in pairs)
        counts['pairs'] = len(pairs)
    return outcomes


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('panel', type=Path)
    print(json.dumps(evaluate(p.parse_args().panel), indent=2))
