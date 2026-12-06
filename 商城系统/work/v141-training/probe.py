"""Measure actual candidate throughput and peak memory on one isolated A100."""
import argparse
import json
from pathlib import Path
import time

import torch

from model import build, encode, pad, trainable
from protocol import flatten, load_rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, required=True)
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--length', type=int, default=768)
    p.add_argument('--receipt', type=Path, required=True)
    args = p.parse_args()
    if torch.cuda.device_count() != 1 or 'A100' not in torch.cuda.get_device_name(0) or not torch.cuda.is_bf16_supported():
        p.error('Expose exactly one allocated A100 with CUDA_VISIBLE_DEVICES before running this benchmark')
    device = torch.device('cuda')
    model, tokenizer = build(args.base, 'lora', device)
    model.train()
    parameters = list(trainable(model).values())
    optimizer = torch.optim.AdamW(parameters, lr=0)
    rows = flatten(load_rows(args.data), True)
    ids = encode(tokenizer, [(r[1], r[2]) for r in rows], args.length)
    longest = sorted(zip(ids, (r[3] for r in rows)), key=lambda r: len(r[0]), reverse=True)
    physical = torch.cuda.get_device_properties(0).total_memory
    records = []
    for size in (4, 8, 16, 24, 32):
        examined = longest[:min(size, len(longest))]
        optimizer.zero_grad(set_to_none=True)
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        try:
            elapsed = []
            for _ in range(3):
                torch.cuda.synchronize()
                start = time.perf_counter()
                with torch.autocast('cuda', dtype=torch.bfloat16):
                    logits = model(**pad(tokenizer, [r[0] for r in examined], device)).logits.float()
                    targets = torch.tensor([r[1] for r in examined], device=device)
                    loss = torch.nn.functional.cross_entropy(logits, targets)
                loss.backward()
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)
                torch.cuda.synchronize()
                elapsed.append(time.perf_counter() - start)
                del logits, targets, loss
            record = dict(batch=len(examined), nonpadding_tokens_per_s=round(sum(len(r[0]) for r in examined) * 2 / sum(elapsed[1:])),
                          peak_allocated=torch.cuda.max_memory_allocated(), peak_reserved=torch.cuda.max_memory_reserved())
            record['accept'] = record['peak_reserved'] <= physical * .9
            records.append(record)
            print(json.dumps(record), flush=True)
            if not record['accept']:
                break
        except torch.OutOfMemoryError:
            records.append(dict(batch=len(examined), oom=True, accept=False))
            break
    best = max((r for r in records if r['accept']), key=lambda r: r['nonpadding_tokens_per_s'], default=None)
    args.receipt.write_text(json.dumps(dict(device=torch.cuda.get_device_name(0), physical_memory=physical,
                                            lengths=sorted(map(len, ids)), trials=records, selected=best), indent=2) + '\n', encoding='utf8')
    if not best:
        raise SystemExit('No acceptable measured batch')


if __name__ == '__main__':
    main()
