"""Exercise completion checks with a real four-step CPU run and disposable copies."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import torch

from completion import WORK, config_for, digest, read, recoverable, verify, verify_run


RECIPE = ['--rank', '2', '--length', '56', '--batch', '2', '--epochs', '2', '--lr', '0.0002',
          '--seed', '148', '--negatives', '8', '--eval-every', '2', '--eval-batch', '4', '--checkpoint-every', '1']
HERE = Path(__file__).resolve().parent


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def train_cpu(root):
    from transformers import BertConfig, BertForSequenceClassification, BertTokenizerFast

    base, data, out = (root / name for name in ('base', 'data', 'run'))
    base.mkdir()
    data.mkdir()
    torch.manual_seed(167)
    (base / 'vocab.txt').write_text('[PAD]\n[UNK]\n[CLS]\n[SEP]\n[MASK]\nwidth\nsize\n', encoding='utf-8')
    BertTokenizerFast(vocab_file=str(base / 'vocab.txt')).save_pretrained(base)
    config = BertConfig(vocab_size=7, hidden_size=16, intermediate_size=24, num_hidden_layers=1,
                        num_attention_heads=2, num_labels=1)
    BertForSequenceClassification(config).save_pretrained(base)
    write(data / 'cards.json', {'a': 'width', 'b': 'size'})
    write(data / 'descriptions.json', {})
    rows = [dict(turns=[q], focus=q, ids=['a', 'b'], gold=gold, scenario='v160_scope_proof')
            for q, gold in [('width', ['a']), ('size', ['b']), ('size', []), ('width', [])]]
    for name in ('train.jsonl', 'dev.jsonl'):
        (data / name).write_text(''.join(json.dumps(row) + '\n' for row in rows), encoding='utf-8')
    command = [sys.executable, '-B', str(WORK / 'v166-training/train_entry.py'), 'train',
               '--base', str(base), '--data', str(data), '--out', str(out), '--threads', '1',
               '--device', 'cpu', '--microbatch', '1', *RECIPE]
    subprocess.run([*command, '--stop-step', '2'], check=True, stdout=sys.stderr)
    subprocess.run([*command, '--resume'], check=True, stdout=sys.stderr)
    report = read(out / 'training.json')
    cfg = torch.load(out / 'selected.pt', map_location='cpu', weights_only=True)['config']
    plan = dict(recipe=RECIPE, update_budget=4, weights_sha256=None, data=cfg['files'],
                config_sha256='cpu-only-fixture')
    (out / 'recipe.sha256').write_text(plan['config_sha256'])
    expected = config_for(plan, 1, cfg['base'], 'cpu')
    (out / 'selected.pt').write_bytes(b'interrupted export')
    (out / 'training.json').write_bytes(b'{')
    assert recoverable(out, plan, 4, expected)['ready_to_reexport']
    subprocess.run([*command, '--resume'], check=True, stdout=sys.stderr)
    recovered = read(out / 'training.json')
    assert recovered['session_steps'] == 0 and recovered['selected_step'] == report['selected_step']
    assert verify(out, plan, 4, expected, 'cpu')['optimizer_steps'] == 4
    return out


def checks(source, scratch):
    def load(path):
        return torch.load(path, map_location='cpu', weights_only=True)

    published = read(source / 'training.json')
    selected = load(source / 'selected.pt')
    cfg = selected['config']
    plan = dict(recipe=RECIPE, data=cfg['files'], weights_sha256=cfg['initialization'],
                update_budget=4, config_sha256='cpu-only-fixture')
    expected = config_for(plan, 1, cfg['base'], 'cpu')
    controls = []
    def fresh():
        shutil.copytree(source, scratch, dirs_exist_ok=True)
        (scratch / 'recipe.sha256').write_text(plan['config_sha256'])

    def deny(name, operation):
        try:
            operation()
        except (ValueError, FileNotFoundError):
            controls.append(name)
        else:
            raise AssertionError(f'Unexpected acceptance: {name}')

    def check():
        return verify(scratch, plan, 4, expected, 'cpu')

    fresh()
    good = check()
    assert good['optimizer_steps'] == 4
    old_passed = digest(scratch / 'selected.pt') == published['weights_sha256']
    assert old_passed
    simulated_data = scratch / 'formal-data'
    simulated_data.mkdir()
    fit = read(WORK / 'v166-training/dataset/receipt.json')
    write(simulated_data / 'receipt.json', fit)
    formal = dict(plan, recipe=['--rank','32','--length','256','--batch','24','--epochs','2',
                               '--lr','2e-5','--seed','160','--negatives','8','--eval-every','2223',
                               '--eval-batch','4','--checkpoint-every','50'], update_budget=4446, data=fit['files'])
    (scratch / 'cuda-resume.ok').write_text(plan['config_sha256'])
    write(scratch / 'profile.json', dict(config_sha256=plan['config_sha256'], selected_microbatch=8,
          attempts=[dict(microbatch=8, status='measured', device='fixture A100')]))
    deny('cpu_smoke_as_formal', lambda: verify_run(scratch, formal, simulated_data))
    write(scratch / 'training.json', dict(published, train_groups=53340, optimizer_steps=4446))
    deny('unrelated_run_with_edited_counts', lambda: verify_run(scratch, formal, simulated_data))
    fresh()
    for key, value in [('initialization', 'different'), ('files', {}), ('seed', 42), ('microbatch', 2)]:
        deny(f'changed_{key}', lambda: verify(scratch, plan, 4, dict(expected, **{key: value}), 'cpu'))
    (scratch / 'training.json').unlink()
    deny('clean_process_exit_without_delivery', check)
    fresh()
    stamp = scratch / 'checkpoint-integrity.json'
    stamp.unlink()
    deny('missing_journal', check)
    fresh()
    for name in ('latest.pt','previous.pt'):
        value = load(scratch / name)
        value['step'] = 3
        torch.save(value, scratch / name)
    write(stamp, {'format': 1, 'files': {n: digest(scratch / n) for n in ('latest.pt', 'previous.pt')}})
    deny('only_early_committed_states', check)
    deny('reexport_from_incomplete_run', lambda: recoverable(scratch, plan, 4, expected))
    fresh()
    swapped = load(scratch / 'selected.pt')
    next(iter(swapped['model'].values())).view(-1)[0] += 1
    torch.save(swapped, scratch / 'selected.pt')
    write(scratch / 'training.json', dict(published, weights_sha256=digest(scratch / 'selected.pt')))
    deny('different_tensor_with_matching_receipt_hash', check)
    fresh()
    (scratch / 'latest.pt').write_bytes(b'incomplete')
    assert check() == good
    return dict(legacy_accepted_four_step_cpu_as_complete=old_passed,
                completed_cpu_fixture_verified=True, previous_terminal_copy_verified=True,
                rejected=controls, gpu_used=False, blind_labels_opened=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cpu-fixture', type=Path)
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        result = checks(args.cpu_fixture or train_cpu(root), root / 'copy')
    result['partial_export_repaired_at_zero_additional_updates'] = True if args.cpu_fixture is None else None
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))
