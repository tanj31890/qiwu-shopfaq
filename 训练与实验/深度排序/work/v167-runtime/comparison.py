"""Answer independent, explicitly scoped questions from simulated product documents."""

from collections import defaultdict
from decimal import Decimal
from operator import mul
from functools import reduce
import re


UNITS = {'mm': (1, 'length'), 'cm': (10, 'length'), 'm': (1000, 'length'),
         'count': (1, 'count'), 'code': (None, 'code')}
OPS = {'read': (1,), 'consensus': (1,), 'multiply': (1, 2, 3),
       'difference': (2,), 'at_most': (1,), 'match': (2, 4, 6), 'capacity': (4, 5, 6)}


def amount(value):
    if type(value) is int and 0 <= value <= 10**9:
        return Decimal(value)
    if (isinstance(value, str) and re.fullmatch(r'[0-9]{1,9}(?:\.[0-9]{1,6})?', value)):
        return Decimal(value)
    raise ValueError('数值须为有限的非负数，最多六位小数。')


def bounded_int(value, name):
    if type(value) is not int or not 1 <= value <= 10000:
        raise ValueError(f'{name}必须是 1 至 10000 的整数。')
    return value


def normalized(field):
    unit = field['unit']
    scale, kind = UNITS[unit]
    value = field['value']
    if kind == 'code':
        if not isinstance(value, str) or not value.strip() or len(value) > 120:
            raise ValueError('资料中的型号或接口无效。')
        return kind, value
    value = amount(value)
    if kind == 'count':
        if value != int(value):
            raise ValueError('资料中的件数须为整数。')
        return kind, int(value)
    return kind, value * scale


def index_catalogue(catalogue):
    index = defaultdict(list)
    references = set()
    for row in catalogue:
        ref = row['id']
        if ref in references or row['status'] not in {'active', 'withdrawn', 'superseded'}:
            raise ValueError('资料编号或状态无效。')
        references.add(ref)
        if row['status'] != 'active':
            continue
        for field, value in row['fields'].items():
            index[row['product'], row['condition'], field].append((row['source'], normalized(value), ref))
    return index


def resolve(group, index):
    if type(group) is not list or not 1 <= len(group) <= 6:
        raise ValueError('每个输入至少选择一项资料。')
    found = defaultdict(set)
    complete = True
    scope, used_sources = None, set()
    for selector in group:
        required = {'product', 'condition', 'field'}
        if (not isinstance(selector, dict) or not required <= selector.keys() <= required | {'source'} or
                any(not isinstance(s, str) or not 1 <= len(s) <= 120 for s in selector.values())):
            raise ValueError('请选择商品、工况和资料字段。')
        current_scope = selector['product'], selector['condition'], selector['field']
        origin = selector.get('source')
        if (scope is not None and current_scope != scope or origin in used_sources or
                len(group) > 1 and origin is None):
            raise ValueError('同一资料项须选择相同商品、工况与字段下的不同来源。')
        scope = current_scope
        used_sources.add(origin)
        candidates = index[scope]
        matches = [(value, ref) for source, value, ref in candidates
                   if 'source' not in selector or source == selector['source']]
        complete &= bool(matches)
        for value, ref in matches:
            found[value].add(ref)
    refs = set().union(*found.values())
    if len(found) > 1:
        return 'conflict', None, refs
    if not complete:
        return 'missing', None, refs
    return 'answered', next(iter(found)), refs


def calculate(op, values, job):
    kinds, numbers = zip(*values)
    if op in ('read', 'consensus'):
        return numbers[0]
    if op == 'multiply' and all(kind == 'count' for kind in kinds):
        return reduce(mul, numbers, job['quantity'])
    if op == 'difference' and len(set(kinds)) == 1 and kinds[0] != 'code':
        return numbers[0] - numbers[1]
    if op == 'at_most' and kinds[0] != 'code':
        return numbers[0] <= amount(job['limit'])
    if op == 'match' and kinds[::2] == kinds[1::2]:
        minimum = job.get('minimum', [])
        if any(kinds[i * 2] == 'code' for i in minimum):
            raise ValueError('不能比较接口的最小值。')
        return all(left >= right if i in minimum else left == right
                   for i, (left, right) in enumerate(zip(numbers[::2], numbers[1::2])))
    if (op == 'capacity' and all(kind == 'count' for kind in kinds[:-2]) and
            kinds[-2:] == ('code', 'code') and numbers[-3] > 0):
        total = reduce(mul, numbers[:-3], job['quantity'])
        return total // numbers[-3] if numbers[-2] == numbers[-1] else 0
    raise ValueError('所选字段的量纲不适用于此计算。')


def execute(catalogue, jobs):
    if type(jobs) is not list or not 1 <= len(jobs) <= 8:
        raise ValueError('每次请选择一至八项查询。')
    index = index_catalogue(catalogue)
    results = []
    seen = set()
    for job in jobs:
        required = {'key', 'op', 'inputs'}
        if not isinstance(job, dict) or not required <= job.keys():
            raise ValueError('查询格式无效。')
        key, op, groups = (job[name] for name in ('key', 'op', 'inputs'))
        if (not isinstance(key, str) or not 1 <= len(key) <= 80 or key in seen or
                not isinstance(op, str) or op not in OPS or type(groups) is not list or len(groups) not in OPS[op]):
            raise ValueError('查询编号、操作或资料项数无效。')
        seen.add(key)
        optional = {'multiply': {'quantity'}, 'capacity': {'quantity'}, 'at_most': {'limit'}, 'match': {'minimum'}}.get(op, set())
        if job.keys() - required - optional or (op != 'match' and not optional <= job.keys()):
            raise ValueError('查询参数与所选操作不匹配。')
        if 'quantity' in job:
            bounded_int(job['quantity'], '购买数量')
        if 'limit' in job:
            amount(job['limit'])
        if op == 'consensus' and (type(groups[0]) is not list or len(groups[0]) < 2):
            raise ValueError('核对一致性至少需要明确选择两个来源。')
        if 'minimum' in job and (type(job['minimum']) is not list or
                                  any(type(i) is not int or i not in range(len(groups) // 2) for i in job['minimum'])):
            raise ValueError('最小值约束的输入位置无效。')

        resolved = [resolve(group, index) for group in groups]
        conflicts = [refs for status, _, refs in resolved if status == 'conflict']
        status, value = 'answered', None
        refs = set().union(*(x[2] for x in resolved))
        if conflicts:
            status, refs = 'conflict', set().union(*conflicts)
        elif any(x[0] == 'missing' for x in resolved):
            status = 'missing'
            if op == 'match' and not any(refs for _, _, refs in resolved[::2]):
                refs = set()  # A target's requirements alone cannot identify a completely undocumented part.
        else:
            try:
                value = calculate(op, [x[1] for x in resolved], job)
            except ValueError:
                status, refs = 'invalid', set()
            if isinstance(value, Decimal):
                value = int(value) if value == int(value) else format(value.normalize(), 'f')
        results.append(dict(key=key, status=status, value=value, citations=sorted(refs)))
    return results
