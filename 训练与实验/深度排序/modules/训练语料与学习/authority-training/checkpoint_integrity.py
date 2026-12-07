"""Resume only checkpoint payloads that reached the durable training journal."""

from hashlib import sha256
import json
import os
from pathlib import Path
import pickle
import time


JOURNAL = 'checkpoint-integrity.json'
FILES = ('latest.pt','previous.pt')
REQUIRED = {'config','model','optimizer','rng','cuda_rng','epoch','cursor','step','best'}


def digest(path):
    result = sha256()
    with path.open('rb') as stream:
        for data in iter(lambda:stream.read(4*1024*1024),b''):
            result.update(data)
    return result.hexdigest()


def pins(folder):
    allowed = set()
    for name in (JOURNAL,JOURNAL+'.pending'):
        path = folder/name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_bytes())
            files = data['files']
            if data['format']==1 and isinstance(files,dict) and set(files)<=set(FILES):
                allowed.update(v for v in files.values() if isinstance(v,str) and len(v)==64)
        except (KeyError,TypeError,ValueError):
            continue
    return allowed


def persist(folder,state,original):
    old = pins(folder)
    original(folder,state)
    files = {'latest.pt':digest(folder/'latest.pt')}
    previous = folder/'previous.pt'
    if previous.is_file():
        previous_pin = digest(previous)
        if previous_pin in old:
            files['previous.pt'] = previous_pin
    target = folder/JOURNAL
    pending = folder/(JOURNAL+'.pending')
    with pending.open('w',encoding='utf-8') as f:
        json.dump({'format':1,'files':files},f,sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    pending.replace(target)
    if os.name!='nt':
        directory = os.open(folder,os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def restore(folder):
    import torch

    if not isinstance(folder,Path):
        folder = Path(folder)
    known = pins(folder)
    errors = []
    for name in FILES:
        p = folder/name
        if not p.is_file():
            continue
        try:
            if digest(p) not in known:
                raise ValueError('payload not present in integrity journal')
            state = torch.load(p,map_location='cpu',weights_only=True)
            if not isinstance(state,dict) or not REQUIRED<=state.keys():
                raise ValueError('checkpoint state is incomplete')
            return state
        except (RuntimeError,EOFError,ValueError,OSError,pickle.UnpicklingError,IndexError) as error:
            errors.append(f'{name}: {error}')
            if name=='latest.pt':
                p.replace(folder/f'latest.unverified-{time.time_ns()}.pt')
    raise ValueError('No verified checkpoint. '+'; '.join(errors))
