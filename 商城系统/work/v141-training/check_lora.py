import json
from pathlib import Path
import subprocess
import sys
import torch

root = Path.cwd()
base = root / 'work/model-cache/hub/models--BAAI--bge-reranker-v2-m3/snapshots/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e'
run = root / 'work/v141-training/final-bge-cpu'
latest = torch.load(run / 'latest.pt', map_location='cpu', weights_only=True)
best = torch.load(run / 'best.pt', map_location='cpu', weights_only=True)
assert latest['step'] == 2 and best['step'] == 0
changed = sum(not torch.equal(now, best['params'][name]) for name, now in latest['params'].items())
assert changed > 0
command = [sys.executable, '-B', '-X', 'utf8', str(run.parent / 'serve.py'), '--base', str(base), '--checkpoint', str(run / 'latest.pt')]
with subprocess.Popen(command, stdout=subprocess.PIPE, encoding='utf8') as proc:
    try:
        line = proc.stdout.readline().strip()
        if not line.startswith('Local ranker '):
            raise RuntimeError(line)
        output = root / 'work/v141-model-http/final-lora-http'
        args = [str(root / 'work/v141-model-http/replay.py'), '--suite', 'smoke', '--out', str(output), '--model-mode', 'shadow', '--model-timeout', '30', '--model-rank-url', line.split()[-1]]
        subprocess.run([sys.executable, '-B', '-X', 'utf8', *args], timeout=160, check=True)
        result = json.loads((output / 'summary.json').read_bytes())
        assert result['model_status'].get('ok',0) > 0
        assert sum(x['http_200'] for x in result['routes'].values()) == 14
        assert not any(x['wrong_public_citations'] for x in result['routes'].values())
        print('Trained LoRA tensors changed:', changed)
    finally:
        proc.terminate()
        proc.wait(timeout=15)
