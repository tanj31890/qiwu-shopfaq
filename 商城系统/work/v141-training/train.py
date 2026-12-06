"""Fit the same four-way applicability objective on a local BGE or Qwen backbone."""
import argparse
from collections import Counter
from contextlib import nullcontext
import json
from importlib.metadata import version
import math
import os
from pathlib import Path
import random
import signal
import shutil
import sys
import time

import torch
from transformers import get_linear_schedule_with_warmup

from model import build, encode, inventory, pad, restore, trainable
from protocol import LABELS, assert_disjoint, digest, flatten, label_counts, load_rows, synthetic


def batch_order(encoded, size, seed):
    rng = random.Random(seed)
    indexes = list(range(len(encoded)))
    rng.shuffle(indexes)
    batches = []
    for start in range(0, len(indexes), size * 16):
        bucket = sorted(indexes[start:start + size * 16], key=lambda i: len(encoded[i]))
        batches.extend(bucket[i:i + size] for i in range(0, len(bucket), size))
    rng.shuffle(batches)
    return batches


def windows(batches, accumulation):
    return [batches[i:i + accumulation] for i in range(0, len(batches), accumulation)]


def save(state, file):
    temp = file.with_suffix('.tmp')
    with temp.open('wb') as stream:
        torch.save(state, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, file)


def score(logits, rows):
    matrix = [[0] * len(LABELS) for _ in LABELS]
    ranking = {}
    for probabilities, row in zip(logits.softmax(-1).tolist(), rows, strict=True):
        expected = row[3]
        predicted = max(range(len(LABELS)), key=probabilities.__getitem__)
        if expected >= 0:
            matrix[expected][predicted] += 1
        ranking.setdefault(row[0], []).append((probabilities[0], expected, predicted))
    f1 = []
    for i, row in enumerate(matrix):
        if sum(row):
            f1.append(2 * row[i] / (sum(row) + sum(r[i] for r in matrix)))
    supported = [values for values in ranking.values() if any(i[1] == 0 for i in values)]
    tops = []
    for group in supported:
        strongest = max(candidate[0] for candidate in group)
        tied = [candidate[1] for candidate in group if candidate[0] == strongest]
        tops.append(tied[0] if len(tied) == 1 else -2)
    return {'macro_f1': sum(f1) / len(f1), 'labels': LABELS, 'confusion': matrix,
            'supported_groups': len(supported), 'top_support_groups': tops.count(0),
            'top_unreviewed_groups': tops.count(-1), 'top_tied_groups': tops.count(-2),
            'groups_with_reviewed_alternative': sum(any(item[1] > 0 for item in group) for group in supported),
            'false_support_pairs': sum(row[0] for row in matrix[1:]), 'reviewed_pairs': sum(map(sum, matrix)),
            'all_candidates': len(rows)}


def evaluate(model, tokenizer, ids, rows, device, batch):
    model.eval()
    result = []
    with torch.inference_mode():
        for i in range(0, len(ids), batch):
            inputs = pad(tokenizer, ids[i:i + batch], device)
            context = torch.autocast('cuda', dtype=torch.bfloat16) if device.type == 'cuda' else nullcontext()
            with context:
                result.append(model(**inputs).logits.float().cpu())
    model.train()
    return score(torch.cat(result), rows)


def train(args):
    device = torch.device(args.device)
    if device.type == 'cuda' and (not torch.cuda.is_available() or not torch.cuda.is_bf16_supported()):
        raise ValueError('CUDA with bfloat16 is required for this run')
    torch.set_num_threads(args.cpu_threads)
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    train_rows, dev_rows = map(load_rows, (args.train, args.dev))
    if args.augmentation:
        added = load_rows(args.augmentation)
        if not all(map(synthetic, added)):
            raise ValueError('The augmentation file must declare synthetic provenance')
        train_rows.extend(added)
    if args.dev_contrast:
        dev_rows.extend(load_rows(args.dev_contrast))
    if len({r['id'] for r in dev_rows}) != len(dev_rows):
        raise ValueError('Development rows must have unique IDs')
    assert_disjoint(train_rows, dev_rows)
    train_set = flatten(train_rows, not args.no_history, args.synthetic_weight)
    dev_set = flatten(dev_rows, not args.no_history, include_unsupervised=True)
    counts = Counter(row[3] for row in train_set)
    if len(counts) < 2 or 0 not in counts:
        raise ValueError('Training needs verified support and at least one alternative label')
    weights = torch.tensor([min(4, math.sqrt(max(counts.values()) / max(1, counts[i]))) for i in range(len(LABELS))], device=device)
    run = {key: value for key, value in vars(args).items() if key not in {'base', 'train', 'dev', 'dev_contrast', 'out', 'augmentation', 'resume', 'minutes', 'stop_after', 'device', 'cpu_threads'}}
    run.update(model=inventory(args.base), train_sha=digest(args.train), dev_sha=digest(args.dev), dev_contrast_sha=digest(args.dev_contrast) if args.dev_contrast else None, augmentation_sha=digest(args.augmentation) if args.augmentation else None,
               code={p: digest(Path(__file__).with_name(p)) for p in ('train.py', 'model.py', 'protocol.py')},
               torch=str(torch.__version__), packages={name: version(name) for name in ('transformers','peft','tokenizers','safetensors')}, train_pairs=label_counts(train_set), dev_pairs=label_counts(dev_set),
               precision='bf16' if device.type == 'cuda' else 'fp32')
    latest = args.out / 'latest.pt'
    manifest_file = args.out / 'run.json'
    if args.resume:
        if run != json.loads(manifest_file.read_bytes()) or not latest.is_file():
            raise ValueError('Resume environment, configuration, weights or data changed')
    elif manifest_file.exists() or latest.exists():
        raise ValueError('Run directory already exists. Use --resume or choose a new run directory')
    else:
        manifest_file.write_text(json.dumps(run, indent=2) + '\n', encoding='utf8')
    model, tokenizer = build(args.base, args.mode, device)
    train_ids = encode(tokenizer, [(r[1], r[2]) for r in train_set], args.length)
    dev_ids = encode(tokenizer, [(r[1], r[2]) for r in dev_set], args.length)
    plans = [windows(batch_order(train_ids, args.batch, args.seed + epoch), args.accumulate) for epoch in range(args.epochs)]
    total = sum(map(len, plans))
    parameters = trainable(model)
    optimizer = torch.optim.AdamW(parameters.values(), lr=args.lr, weight_decay=.01)
    scheduler = get_linear_schedule_with_warmup(optimizer, num_warmup_steps=max(1, round(total * .06)), num_training_steps=total)
    step, epoch, cursor, best = 0, 0, 0, None
    if args.resume:
        state = torch.load(latest, map_location='cpu', weights_only=True)
        restore(model, state['params'])
        optimizer.load_state_dict(state['optimizer'])
        scheduler.load_state_dict(state['scheduler'])
        random.setstate(state['python_rng'])
        torch.set_rng_state(state['torch_rng'])
        if device.type == 'cuda':
            torch.cuda.set_rng_state(state['cuda_rng'])
        step, epoch, cursor, best = (state[k] for k in ('step', 'epoch', 'cursor', 'best'))
        print(f'Resumed at optimizer step {step}, epoch {epoch}, batch window {cursor}', flush=True)
    model.train()
    start = time.monotonic()
    stop = False

    def interrupt(*_):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGINT, interrupt)

    def snapshot():
        return {name: p.detach().cpu() for name, p in parameters.items()}

    def checkpoint():
        if latest.is_file():
            previous_link = args.out / 'previous.link'
            previous_link.unlink(missing_ok=True)
            try:
                os.link(latest, previous_link)
            except OSError:
                with latest.open('rb') as source, previous_link.open('wb') as backup:
                    shutil.copyfileobj(source, backup)
                    backup.flush()
                    os.fsync(backup.fileno())
            os.replace(previous_link, args.out / 'previous.pt')
        save(dict(params=snapshot(), optimizer=optimizer.state_dict(), scheduler=scheduler.state_dict(),
                  python_rng=random.getstate(), torch_rng=torch.get_rng_state(), cuda_rng=torch.cuda.get_rng_state() if device.type == 'cuda' else None,
                  step=step, epoch=epoch, cursor=cursor, best=best, model=run['model'], mode=args.mode,
                  length=args.length, history=not args.no_history), latest)

    def dev_eval():
        nonlocal best
        report = evaluate(model, tokenizer, dev_ids, dev_set, device, args.batch)
        quality = (report['macro_f1'], -report['false_support_pairs'], report['top_support_groups'])
        if best is None or quality > best:
            best = quality
            save(dict(params=snapshot(), step=step, metrics=report, mode=args.mode,
                      length=args.length, history=not args.no_history, model=run['model']), args.out / 'best.pt')
        record = dict(step=step, **report)
        with (args.out / 'metrics.jsonl').open('a', encoding='utf8') as stream:
            stream.write(json.dumps(record) + '\n')
        print(json.dumps(record), flush=True)

    print(json.dumps({'total_steps': total, 'train_pairs': len(train_set), 'dev_pairs': len(dev_set),
                      'trainable_parameters': sum(p.numel() for p in parameters.values()), 'device': str(device)}), flush=True)
    if not args.resume:
        dev_eval()
        checkpoint()
    while epoch < args.epochs:
        plan = plans[epoch]
        for i in range(cursor, len(plan)):
            start_step = time.monotonic()
            window = plan[i]
            denominator = sum(train_set[ind][4] for micro in window for ind in micro)
            optimizer.zero_grad(set_to_none=True)
            loss_value, tokens = 0, 0
            for indexes in window:
                inputs = pad(tokenizer, [train_ids[ind] for ind in indexes], device)
                matched = [train_set[ind] for ind in indexes]
                targets = torch.tensor([r[3] for r in matched], device=device)
                row_weights = torch.tensor([r[4] for r in matched], device=device)
                context = torch.autocast('cuda', dtype=torch.bfloat16) if device.type == 'cuda' else nullcontext()
                with context:
                    logits = model(**inputs).logits.float()
                    losses = torch.nn.functional.cross_entropy(logits, targets, weight=weights, reduction='none')
                    loss = (losses * row_weights).sum() / denominator
                if not torch.isfinite(loss).item():
                    raise ValueError('Nonfinite loss, preserving the previous complete checkpoint')
                loss.backward()
                loss_value += loss.detach().item()
                tokens += sum(len(train_ids[ind]) for ind in indexes)
            torch.nn.utils.clip_grad_norm_(list(parameters.values()), 1.0, error_if_nonfinite=True)
            optimizer.step()
            scheduler.step()
            step, cursor = step + 1, i + 1
            perf = dict(step=step, loss=loss_value, tokens_per_s=round(tokens / (time.monotonic() - start_step)))
            if device.type == 'cuda':
                perf.update(peak_allocated=torch.cuda.max_memory_allocated(), peak_reserved=torch.cuda.max_memory_reserved())
            print(json.dumps(perf), flush=True)
            if cursor == len(plan) or cursor == (len(plan) + 1) // 2:
                dev_eval()
            timed_out = args.minutes and time.monotonic() - start >= args.minutes * 60
            stopping = stop or timed_out or bool(args.stop_after and step >= args.stop_after)
            if stopping or cursor == len(plan) or step % args.save_every == 0:
                checkpoint()
            if stopping:
                return
        epoch, cursor = epoch + 1, 0
    checkpoint()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('base', 'train', 'dev', 'out'):
        p.add_argument('--' + name, required=True, type=Path)
    p.add_argument('--mode', choices=['frozen', 'lora'], default='lora')
    p.add_argument('--device', choices=['cpu', 'cuda'], default='cuda')
    p.add_argument('--augmentation', type=Path)
    p.add_argument('--dev-contrast', type=Path)
    p.add_argument('--no-history', action='store_true')
    p.add_argument('--resume', action='store_true')
    p.add_argument('--epochs', type=int, default=3)
    p.add_argument('--batch', type=int, default=4)
    p.add_argument('--accumulate', type=int, default=4)
    p.add_argument('--length', type=int, default=768)
    p.add_argument('--seed', type=int, default=24601)
    p.add_argument('--cpu-threads', type=int, default=4)
    p.add_argument('--save-every', type=int, default=10)
    p.add_argument('--lr', type=float, default=8e-5)
    p.add_argument('--synthetic-weight', type=float, default=.35)
    p.add_argument('--minutes', type=float, default=0)
    p.add_argument('--stop-after', type=int, default=0)
    args = p.parse_args()
    if min(args.epochs, args.batch, args.accumulate, args.save_every, args.cpu_threads) < 1 or args.length < 64 or not 0 <= args.synthetic_weight <= 1:
        p.error('Invalid epoch, batching, length or synthetic weight')
    train(args)


if __name__ == '__main__':
    main()






