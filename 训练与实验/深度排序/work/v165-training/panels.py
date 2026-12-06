"""Provide the model a merged copy of public inputs without either label file."""

from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
DIRECTORIES = {'primary':WORK/'v163-data','companion':HERE/'companion'}
_path = sys.path[:]
try:
    sys.path.insert(0,str(WORK/'v164-training'))
    spec = importlib.util.spec_from_file_location('v164_postflight',WORK/'v164-training/postflight.py')
    previous = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(previous)
    from authority_metrics import coverage
finally:
    sys.path[:] = _path
core = previous.core


def load(companion, with_labels=False):
    sources = dict(DIRECTORIES,companion=companion)
    output, used = {},set()
    for name,folder in sources.items():
        cases,catalogue,pins = core.load_panel(folder,labels=with_labels)
        family = {r['family'] for r in cases}
        if set(catalogue)!=family or family&used:
            raise ValueError(f'Overlapping or missing panel family: {name}')
        used.update(family)
        entry = dict(cases=cases,catalogue=catalogue,seal_sha256=core.digest(folder/'seal.json'))
        if with_labels:
            raw = core.lines(folder/'labels.jsonl')
            labels = {row['id']:row for row in raw}
            if len(raw)!=len(labels) or set(labels)!={r['id'] for r in cases}:
                raise ValueError(f'Unexpected private panel row IDs: {name}')
            entry.update(labels=labels,labels_sha256=pins['labels.jsonl'])
        output[name] = entry
    ids = [case['id'] for panel in output.values() for case in panel['cases']]
    if len(ids)!=len(set(ids)):
        raise ValueError('Combined panels contain duplicate case IDs')
    return output


def public_inputs(panels):
    cases = [row for panel in panels.values() for row in panel['cases']]
    catalogue = {family:roles for panel in panels.values() for family,roles in panel['catalogue'].items()}
    return {'cases.jsonl':''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n' for r in cases).encode(),
            'catalogue.json':json.dumps(catalogue,ensure_ascii=False,sort_keys=True).encode()}


def public_digests(panels):
    return {name:sha256(payload).hexdigest() for name,payload in public_inputs(panels).items()}


def export_public(panels, folder):
    for name,payload in public_inputs(panels).items():
        (folder/name).write_bytes(payload)
    core.write(folder/'seal.json',{'files_sha256':public_digests(panels)})
