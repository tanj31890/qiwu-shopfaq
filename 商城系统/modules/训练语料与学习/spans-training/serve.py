"""Score locally proposed public evidence candidates using a saved classifier."""
import argparse
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path

import torch

from model import build, encode, inventory, pad, restore
from protocol import LABELS, pairs


def scorer(base, checkpoint, device):
    device = torch.device(device)
    state = torch.load(checkpoint, map_location='cpu', weights_only=True)
    if inventory(base) != state['model']:
        raise ValueError('Checkpoint and base inventory differ')
    model, tokenizer = build(base, state['mode'], device)
    restore(model, state['params'])
    model.eval()

    def rank(payload):
        candidates = payload['candidates']
        examples = pairs(payload['turns'], candidates, payload.get('focus'), state['history'])
        ids = encode(tokenizer, examples, state['length'])
        scores = []
        with torch.inference_mode():
            for start in range(0, len(ids), 8):
                context = torch.autocast('cuda', dtype=torch.bfloat16) if device.type == 'cuda' else nullcontext()
                with context:
                    probabilities = model(**pad(tokenizer, ids[start:start + 8], device)).logits.float().softmax(-1).cpu()
                strengths, labels = probabilities.max(-1)
                for i, (strength, label) in enumerate(zip(strengths.tolist(), labels.tolist(), strict=True)):
                    scores.append(dict(id=candidates[start + i]['id'], label=LABELS[label], score=strength))
        return {'scores': scores}

    return rank


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--checkpoint', type=Path, required=True)
    p.add_argument('--device', choices=['cpu', 'cuda'], default='cpu')
    p.add_argument('--port', type=int, default=0)
    args = p.parse_args()
    rank = scorer(args.base, args.checkpoint, args.device)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != '/rank':
                self.send_error(404)
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 128 * 1024:
                    raise ValueError('Invalid payload length')
                payload = json.loads(self.rfile.read(size))
                reply = json.dumps(rank(payload), allow_nan=False).encode()
            except (KeyError, TypeError, ValueError, IndexError):
                self.send_error(400, 'Invalid ranking request')
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

    with HTTPServer(('127.0.0.1', args.port), Handler) as server:
        print(f'Local ranker http://127.0.0.1:{server.server_port}/rank', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
