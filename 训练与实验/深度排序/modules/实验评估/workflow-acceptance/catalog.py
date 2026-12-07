"""Scoped evidence choice for two fictional catalogue renderers, using visible inputs."""
from pathlib import Path
import re

from evaluate_sim import CARD, NUMBER, normalize, resolve, select
from replay import read

ALIASES = read(Path(__file__).with_name('v152-field-aliases.json'))
V152 = (
    re.compile(r'模拟目录｜(?P<sku>[^｜]+)｜(?P<source>商品规格页)。(?P<revision>[^，]+)，适用(?P<condition>[^：]+)：(?P<field>[^。]+?)为(?P<value>[^。]+)。'),
    re.compile(r'模拟(?P<source>随件说明)：适用组合(?P<condition>[^／]+)／(?P<revision>[^（]+)（(?P<sku>[^）]+)）。(?P<field>[^：]+)：(?P<value>[^。]+)。'),
)
OUTSIDE = ('收到的','收到这','我的订单','我的退款','现场测量','到手的','实物','实付','物流轨迹')


def dialogue_scope(turns, facts):
    options = {key: {f[key] for f in facts.values()} for key in ('sku','revision','condition','field','source')}
    scope = {}
    for turn in turns:
        seen = set()
        for key in ('sku','revision','condition'):
            hits = {v for v in options[key] if normalize(v) in normalize(turn)}
            if len(hits) > 1:
                return None
            if hits:
                value = hits.pop()
                if key == 'sku' and key in scope and scope[key] != value:
                    return None
                scope[key] = value
                seen.add(key)
        # A change with no recognized new configuration must not revive the old one.
        if any(cue in turn for cue in ('改成','换成','改为','更改为','换用')) and not seen.intersection(('revision','condition')):
            return None
    final = normalize(turns[-1])
    fields = {v for v in options['field'] if normalize(v) in final or
              (v in ALIASES and normalize(ALIASES[v]) in final)}
    if len(scope) != 3 or len(fields) != 1:
        return None
    scope['field'] = fields.pop()
    whole = ''.join(turns)
    sources = {v for v in options['source'] if normalize(v) in normalize(whole)}
    if len(sources) > 1 or any(s not in sources for s in re.findall('《([^》]+)》', whole)):
        return None
    if not sources and any(cue in whole for cue in ('只看','来源','指定文件','只查','按照手册')):
        return None
    if sources:
        scope['source'] = sources.pop()
    return scope


def decide(turns, menu, rankings=()):
    """Return a cited single fact or a clarification/abstention in a trusted simulated catalogue."""
    def abstain(reason):
        return {'action':'clarify', 'reason':reason}
    if not turns or not all(isinstance(t,str) and t.strip() for t in turns) or not menu:
        return abstain('missing_input')
    whole = ''.join(turns)
    if any(cue in whole for cue in OUTSIDE):
        return abstain('different_evidence_domain')
    formats, facts = set(), {}
    for key, text in menu.items():
        for name, parser in [('v153', CARD), *(('v152', p) for p in V152)]:
            match = parser.fullmatch(text)
            if match:
                formats.add(name)
                facts[key] = match.groupdict()
                break
        else:
            return abstain('unrecognized_catalogue')
    if len(formats) != 1:
        return abstain('unrecognized_catalogue')
    if any(cue in whole for cue in ('记不清','还没决定','不确定是不是','可能是','好像是','不知道是不是')):
        return abstain('unresolved_scope')
    sku_pattern = r'(?:[a-z]{1,6}[0-9]{2,}[a-z0-9-]*|模拟件[0-9a-f]{9,})'
    known_codes = {code for f in facts.values() for code in re.findall(sku_pattern, normalize(f['sku']))}
    observed_codes = {code for code in re.findall(sku_pattern, normalize(whole))
                      if not re.fullmatch(r'r\d+', code)}
    if observed_codes - known_codes:
        return abstain('unknown_sku')
    for f in facts.values():
        for k in ('sku','revision','condition','field','source'):
            if re.search(r'(?:不是|不选|排除|不用|不要引用)\s*《?'+re.escape(normalize(f[k])), normalize(whole)):
                return abstain('unresolved_exclusion')
    for turn in turns:
        if any(cue in turn for cue in ('改成','换成','改为','更改为','换用')):
            changed = {k for f in facts.values() for k in ('revision','condition','sku')
                       if normalize(f[k]) in normalize(turn)}
            if not changed or (('工况' in turn or '条件' in turn) and 'condition' not in changed):
                return abstain('unresolved_correction')
    # Negated/source-exclusion and alternative selections need an explicit scope.
    if re.search(r'(?:不要用|不要引用|不能用|排除|除了|别查|别引用)(?:《[^》]+》|.{0,2}(?:手册|说明|规格页))',whole):
        return abstain('unresolved_exclusion')
    scope = resolve(turns, facts) if 'v153' in formats else dialogue_scope(turns, facts)
    if scope is None:
        return abstain('unresolved_scope')
    hits = {k: f for k,f in facts.items() if all(f[s] == value for s,value in scope.items())
            and NUMBER.fullmatch(f['value'])}
    if not hits:
        return abstain('no_applicable_fact')
    if len({f['value'] for f in hits.values()}) != 1:
        return abstain('conflicting_values')
    if any(len(r) != len(menu) or set(r) != menu.keys() for r in rankings):
        raise ValueError('Each model ranking must contain the exact candidate menu once')
    key = select(hits, rankings)
    return {'action':'cite', 'card_id':key, 'value':hits[key]['value'], 'source':hits[key]['source'],
            'scope':scope}


def field_options(turns, menu):
    """Offer all visible fields without guessing which one an alias means."""
    if decide(turns, menu).get('reason') != 'unresolved_scope':
        return []
    fields = set()
    for text in menu.values():
        for parser in (CARD, *V152):
            matched = parser.fullmatch(text)
            if matched:
                fields.add(matched.group('field'))
                break
        else:
            return []
    # A field picker cannot clear an unresolved SKU, source, revision or condition.
    if not any(decide([*turns, '我选择的字段是'+f+'。'], menu).get('reason')
               not in ('unresolved_scope','unresolved_correction') for f in fields):
        return []
    return sorted(fields)


def confirm_field(turns, menu, selected_field, rankings=()):
    if selected_field not in field_options(turns, menu):
        return {'action':'clarify', 'reason':'unrecognized_selection'}
    return decide([*turns, '我选择的字段是'+selected_field+'。'], menu, rankings)


if __name__ == '__main__':
    import argparse
    import json
    import sys
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('request', nargs='?', type=Path,
                   help='JSON with turns, menu, optional rankings and optional selected_field; default stdin')
    args = p.parse_args()
    request = read(args.request) if args.request is not None else json.load(sys.stdin)
    turns, menu, rankings = request['turns'], request['menu'], request.get('rankings', ())
    if 'selected_field' in request:
        result = confirm_field(turns, menu, request['selected_field'], rankings)
    else:
        result = decide(turns, menu, rankings)
        options = field_options(turns, menu) if result['action'] == 'clarify' else []
        if options:
            result['available_fields'] = options
    print(json.dumps(result, ensure_ascii=False))
