"""Check upright fit using only applicable, current outer dimensions."""

import importlib.util
from functools import lru_cache
from pathlib import Path


AXES = ('width', 'height', 'depth')
WORK = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def previous():
    spec = importlib.util.spec_from_file_location('comparison_v167', WORK/'v167-runtime/comparison.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def dimension_index(catalogue):
    mapped = []
    amount = previous().amount
    for doc in catalogue:
        fields = {axis: doc['fields'][name] for axis, name in doc.get('dimensions', {}).items()
                  if axis in AXES and name in doc['fields'] and doc['fields'][name]['unit'] in ('mm', 'cm', 'm')
                  and amount(doc['fields'][name]['value']) > 0}
        mapped.append(dict(doc, fields=fields))
    return previous().index_catalogue(mapped)


def assess(job, index, *, explain=False):
    must = {'key', 'op', 'product', 'condition', 'limits'}
    message = '请选择商品和工况，并填入三个正数净尺寸（毫米）。'
    if not must <= job.keys() <= must | {'rotate', 'clearance'}:
        raise ValueError(message)
    product, condition, limits = (job[name] for name in ('product', 'condition', 'limits'))
    rotate = job.get('rotate', False)
    if (not all(isinstance(text, str) and 1 <= len(text.strip()) <= 120 for text in (product, condition)) or
            not isinstance(limits, dict) or set(limits) != set(AXES) or type(rotate) is not bool):
        raise ValueError(message)
    amount = previous().amount
    clear = amount(job.get('clearance', 0)) * 2
    allowances = {axis: amount(limits[axis]) for axis in AXES}
    if any(size <= 0 for size in allowances.values()):
        raise ValueError(message)

    evidence = {axis: previous().resolve([dict(product=product, condition=condition, field=axis)], index)
                for axis in AXES}
    from space_detail import evaluate
    answer=evaluate(evidence,allowances,clear,rotate)
    return answer if explain else answer[:3]


def execute(catalogue, jobs, *, explain=False):
    if type(jobs) is not list or not 1 <= len(jobs) <= 8:
        raise ValueError('每次请选择一至八项查询。')
    keys = set()
    custom, ordinary = [], []
    for job in jobs:
        key = job.get('key') if isinstance(job, dict) else None
        if not isinstance(key, str) or not 1 <= len(key) <= 80 or key in keys:
            raise ValueError('查询编号无效或重复。')
        keys.add(key)
        (custom if job.get('op') in ('space_fit','purchase_quantity','interface_compat') else ordinary).append(job)
    results = {item['key']: item for item in previous().execute(catalogue, ordinary)} if ordinary else {}
    if custom:
        index = dimension_index(catalogue)
        for job in custom:
            key = job['key']
            if job['op']=='interface_compat':
                from interface_compat import execute as compare_interface
                results[key]=compare_interface(catalogue,job,previous().normalized,explain=explain)
                continue
            if job['op']=='purchase_quantity':
                from purchase_quantity import execute as purchase
                results[key]=purchase(catalogue,job,previous().normalized,explain=explain)
                continue
            try:
                output=assess(job,index,explain=explain)
                status,value,refs=output[:3]
                detail=output[3] if explain else None
            except ValueError:
                status, value, refs = 'invalid', None, set()
                detail=None
            results[key] = dict(key=key, status=status, value=value, citations=sorted(refs))
            if detail is not None:
                ids={ref for orientation in detail['orientations'] for measurement in orientation['measurements']
                     for ref in measurement['citations']}
                detail['documents']=[dict(id=doc['id'],title=doc['title'],condition=doc['condition'],
                         axes={axis:dict(field=field,**doc['fields'][field]) for axis,field in doc['dimensions'].items()
                               if axis in AXES and field in doc['fields']})
                         for doc in catalogue if doc['id'] in ids and doc['status']=='active']
                results[key]['geometry']=detail
    return [results[job['key']] for job in jobs]
