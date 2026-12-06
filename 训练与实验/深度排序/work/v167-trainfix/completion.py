"""Verify the selected adapter against the approved plan and final journaled state."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys


WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK / 'v166-training'))
from checkpoint_integrity import pins


def digest(path):
    with path.open('rb') as stream:
        return sha256_stream(stream)


def sha256_stream(stream):
    result = sha256()
    for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
        result.update(block)
    return result.hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def config_for(plan, batch, base_files, device):
    parser = argparse.ArgumentParser(add_help=False)
    for flag in ('rank', 'length', 'batch', 'epochs', 'seed', 'negatives', 'eval-every',
                 'eval-batch', 'checkpoint-every'):
        parser.add_argument('--' + flag, required=True, type=int)
    parser.add_argument('--lr', dest='rate', required=True, type=float)
    fields = vars(parser.parse_args(plan['recipe']))
    # The engine records cadence for validation but not for checkpoint writes.
    fields.pop('checkpoint_every')
    return dict(fields, base=base_files, files=plan['data'], device=device,
                trainer=digest(WORK / 'v151-maturity/engine.py'),
                entrypoint=digest(WORK / 'v160-training/train_entry.py'),
                initialization=plan['weights_sha256'], microbatch=batch, limit=0, max_updates=0)


def terminal_state(folder, expected, steps, groups):
    import torch

    allowed = pins(folder)
    for name in ('latest.pt', 'previous.pt'):
        path = folder / name
        if not path.is_file() or digest(path) not in allowed:
            continue
        state = torch.load(path, map_location='cpu', weights_only=True)
        config = state['config']
        position = state['epoch'], state['cursor']
        # A last-step checkpoint also contains the final validation. Rotation
        # can leave it as the surviving copy before the epoch-closing save.
        if (state['step'] == steps and position in ((config['epochs'], 0), (config['epochs'] - 1, groups))
                and all(config.get(k) == v for k, v in expected.items()) and state['optimizer']['state']
                and (config['device'] != 'cuda' or state['cuda_rng'] is not None)):
            return config, state['best']
        # The training engine will restore the first committed, readable state.
        # An older copy cannot authorize re-export over a different active run.
        break
    raise ValueError('No journaled checkpoint contains the completed training schedule')


def budget(folder, plan, groups, expected):
    require((folder / 'recipe.sha256').read_text().strip() == plan['config_sha256'], 'Run recipe differs')
    steps = plan['update_budget']
    require(steps == ((groups + expected['batch'] - 1) // expected['batch']) * expected['epochs'],
            'Plan update budget disagrees with the fit receipt')
    return steps


def recoverable(folder, plan, groups, expected):
    steps = budget(folder, plan, groups, expected)
    _, best = terminal_state(folder, expected, steps, groups)
    require(isinstance(best, dict) and best.get('model') and 0 < best['step'] <= steps,
            'No selected adapter can be recovered from the final checkpoint')
    return dict(ready_to_reexport=True, optimizer_steps=steps, selected_step=best['step'])


def verify(folder, plan, groups, expected, gpu_name):
    import torch

    steps = budget(folder, plan, groups, expected)
    report = read(folder / 'training.json')
    require(report['train_groups'] == groups and report['optimizer_steps'] == steps,
            'Training receipt has the wrong group or update count')
    selected_step = report['selected_step']
    require(type(selected_step) is int and 0 < selected_step <= steps and
            (selected_step == steps or selected_step % expected['eval_every'] == 0),
            'Selected step is outside the planned validations')
    require(report['device'] == gpu_name and (expected['device'] != 'cuda' or report['cuda']),
            'Training receipt device differs from the measured device')
    path = folder / 'selected.pt'
    weights_pin = digest(path)
    require(weights_pin == report['weights_sha256'], 'Selected file differs from its training receipt')
    selected = torch.load(path, map_location='cpu', weights_only=True)
    config = selected['config']
    require(all(config.get(key) == value for key, value in expected.items()) and
            config['torch'] == report['torch'], 'Selected adapter configuration differs from the approved run')
    final_config, best = terminal_state(folder, config, steps, groups)
    require(config == final_config and isinstance(best, dict) and best['step'] == selected_step and
            report['dev'] == best['dev'] and report['auxiliary_dev'] == best['auxiliary_dev'],
            'Final validation result differs from the training receipt')
    require(set(selected) == set(best) | {'config'} and
            all(selected[k] == v for k, v in best.items() if k != 'model'),
            'Exported selection differs from the final checkpoint')
    actual, wanted = selected['model'], best['model']
    require(wanted and actual.keys() == wanted.keys() and
            all(actual[k].dtype == v.dtype and torch.equal(actual[k], v) for k, v in wanted.items()),
            'Exported adapter tensors differ from the selected checkpoint')
    return dict(config_sha256=plan['config_sha256'], weights_sha256=weights_pin, train_groups=groups,
                optimizer_steps=steps, selected_step=selected_step)


def verify_run(folder, plan, data, recoverable_export=False):
    pin = plan['config_sha256']
    require((folder / 'cuda-resume.ok').read_text().strip() == pin, 'Unverified CUDA resume probe')
    profile = read(folder / 'profile.json')
    batch = profile['selected_microbatch']
    measured = [r for r in profile['attempts'] if r['microbatch'] == batch and r['status'] == 'measured']
    require(profile['config_sha256'] == pin and batch in (8, 12, 24) and len(measured) == 1 and
            'A100' in measured[0]['device'], 'Profile does not describe the approved A100 run')
    fit = read(data / 'receipt.json')
    require(fit['files'] == plan['data'], 'Fit receipt differs from the approved data')
    groups = fit['rows']['train']['total']
    expected = config_for(plan, batch, read(WORK / 'v151-maturity/bge.json')['files'], 'cuda')
    if recoverable_export:
        return recoverable(folder, plan, groups, expected)
    return verify(folder, plan, groups, expected, measured[0]['device'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir', type=Path)
    parser.add_argument('data', type=Path)
    parser.add_argument('--recoverable-export', action='store_true')
    args = parser.parse_args()
    print(json.dumps(verify_run(args.run_dir, json.load(sys.stdin), args.data, args.recoverable_export), sort_keys=True))
