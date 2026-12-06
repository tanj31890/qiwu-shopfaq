"""Check both backbone code paths, resume equivalence and the real rank HTTP response."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import torch
from transformers import AutoTokenizer, Qwen3Config, Qwen3ForSequenceClassification
from transformers import XLMRobertaConfig, XLMRobertaForSequenceClassification

from protocol import LABELS, load_rows

HERE = Path(__file__).resolve().parent


def fixture(source, target, kind):
    tokenizer = AutoTokenizer.from_pretrained(source, local_files_only=True, trust_remote_code=False)
    tokenizer.save_pretrained(target)
    common = dict(vocab_size=len(tokenizer), hidden_size=32, intermediate_size=64, num_hidden_layers=1,
                  num_attention_heads=4, num_labels=4, pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id)
    if kind == 'bge':
        model = XLMRobertaForSequenceClassification(XLMRobertaConfig(max_position_embeddings=258, **common))
    else:
        model = Qwen3ForSequenceClassification(Qwen3Config(num_key_value_heads=2, head_dim=8, **common))
    model.save_pretrained(target)


def rows(path, out):
    source = load_rows(path)
    selected = {}
    for row in source:
        for candidate in row['candidates']:
            label = candidate['label']
            if candidate.get('supervised', True) and label not in selected:
                selected[label] = row
    selected = {r['id']: r for r in selected.values()}
    if len(selected) < 2:
        raise ValueError('Smoke requires at least two candidate groups')
    with out.open('w', encoding='utf8') as stream:
        for row in selected.values():
            stream.write(json.dumps(row, ensure_ascii=False) + '\n')
    return next(iter(selected.values()))


def case(root, args, kind):
    root.mkdir()
    target = root / 'base'
    fixture(args.bge if kind == 'bge' else args.qwen, target, kind)
    rows(args.data / 'train.jsonl', root / 'train.jsonl')
    question = rows(args.data / 'dev.jsonl', root / 'dev.jsonl')
    base = [sys.executable, '-B', '-X', 'utf8', str(HERE / 'train.py'), '--base', str(target), '--device', 'cpu',
            '--train', str(root / 'train.jsonl'), '--dev', str(root / 'dev.jsonl'), '--batch', '2', '--accumulate', '1',
            '--length', '160', '--epochs', '1', '--cpu-threads', '2', '--save-every', '1', '--mode', 'lora']
    uninterrupted = root / 'uninterrupted'
    resumed = root / 'resumed'
    subprocess.run([*base, '--out', str(uninterrupted)], check=True, timeout=130)
    subprocess.run([*base, '--out', str(resumed), '--stop-after', '1'], check=True, timeout=130)
    subprocess.run([*base, '--out', str(resumed), '--resume'], check=True, timeout=130)
    load = lambda path: torch.load(path / 'latest.pt', map_location='cpu', weights_only=True)
    whole, split = map(load, (uninterrupted, resumed))
    assert (whole['step'], whole['epoch'], whole['cursor']) == (split['step'], split['epoch'], split['cursor'])
    assert whole['scheduler'] == split['scheduler']
    assert whole['params'].keys() == split['params'].keys()
    assert all(torch.equal(p, split['params'][name]) for name, p in whole['params'].items())
    command = [sys.executable, '-B', '-X', 'utf8', str(HERE / 'serve.py'), '--base', str(target),
               '--checkpoint', str(resumed / 'best.pt')]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, env=dict(os.environ, OMP_NUM_THREADS='2')) as proc:
        try:
            url = proc.stdout.readline().strip().removeprefix('Local ranker ')
            payload = {k: question[k] for k in ('turns', 'focus') if k in question}
            payload['candidates'] = [{k: c[k] for k in ('id', 'text')} for c in question['candidates']]
            with urlopen(Request(url, json.dumps(payload).encode(), {'Content-Type': 'application/json'}), timeout=25) as res:
                scores = json.load(res)['scores']
            assert [r['id'] for r in scores] == [r['id'] for r in payload['candidates']]
            assert all(r['label'] in LABELS and 0 <= r['score'] <= 1 for r in scores)
            payload['candidates'] = [dict(id='PUBLIC/long-probe', text='规格显示' * 320)]
            try:
                with urlopen(Request(url, json.dumps(payload).encode(), {'Content-Type': 'application/json'}), timeout=25):
                    raise AssertionError('Overlong candidate was accepted')
            except HTTPError as exc:
                assert exc.code == 400
        finally:
            proc.terminate()
            proc.wait(timeout=20)
    return dict(backbone=kind, optimizer_steps=whole['step'], equal_resume=True, ranked=len(scores), overlong_http_400=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('bge', 'qwen', 'data', 'receipt'):
        p.add_argument('--' + name, type=Path, required=True)
    args = p.parse_args()
    with TemporaryDirectory(dir=HERE) as temp:
        results = [case(Path(temp) / kind, args, kind) for kind in ('bge', 'qwen')]
    args.receipt.write_text(json.dumps(results, indent=2) + '\n', encoding='utf8')
    print(results)


if __name__ == '__main__':
    main()

