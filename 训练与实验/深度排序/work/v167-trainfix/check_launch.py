"""Run both Bash entry points with mocked allocation and an empty training child."""

import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
WORK = HERE.parent
SHELL = """
function flock() { return 0; }
function nvidia-smi() {
    if [[ "$1" == --query-gpu=* ]]; then echo 'Simulated A100, 81920'; fi
}
source "$1" "${@:2}"
"""


def posix(path):
    name = Path(path).resolve().as_posix()
    return '/' + name[0].lower() + name[2:] if os.name == 'nt' else name


def write(path, obj):
    path.write_text(json.dumps(obj), encoding='utf-8')


def check(root, bash):
    folders = {name: root / name for name in ('v166-training', 'v167-training', 'v167-trainfix',
                                               'v167-data/dataset', 'v151-maturity', 'v160-training')}
    for folder in folders.values():
        folder.mkdir(parents=True)
    for path in ('v166-training/run107.sh', 'v166-training/checkpoint_integrity.py', 'v151-maturity/bge.json',
                 'v151-maturity/engine.py', 'v160-training/train_entry.py', 'v167-trainfix/completion.py'):
        shutil.copyfile(WORK / path, root / path)
    shutil.copyfile(WORK / 'v167-training/run107.sh', root / 'v167-training/run107.sh')
    fit = json.loads((WORK / 'v167-data/dataset/receipt.json').read_bytes())
    write(root / 'v167-data/dataset/receipt.json', fit)
    recipe = ['--batch','24','--rank','32','--length','256','--epochs','2','--lr','2e-5',
              '--negatives','8','--eval-every','2228','--eval-batch','4','--seed','160','--checkpoint-every','50']
    plan = dict(config_sha256='cpu-only-shell-test', authorized_seconds=1200, update_budget=4456, recipe=recipe,
                weights_sha256='cpu-only-shell-fixture', data=fit['files'])
    for version in ('v166', 'v167'):
        (root / (version + '-training') / 'plan.py').write_text('print(' + repr(json.dumps(plan)) + ')\n')
    (root / 'v166-training/train_entry.py').write_text('print("Fixture process exited without an export")\n')
    token = root / 'fixture.json'
    write(token, {'fixture': True})
    python = posix(sys.executable)
    if os.name == 'nt':
        # Git Bash calls native Windows Python, which emits CRLF on its pipe.
        shim = root / 'posix-python'
        shim.write_bytes(('#!/usr/bin/env bash\nset -o pipefail\n' + shlex.quote(python) +
                          ' "$@" | tr -d "\\r"\n').encode())
        python = posix(shim)
    results = {}
    for version in ('v166', 'v167'):
        for key in ('unrelated_export', 'zero_exit_without_export'):
            output = root / (version + '-' + key)
            output.mkdir()
            (output / 'recipe.sha256').write_text(plan['config_sha256'])
            (output / 'cuda-resume.ok').write_text(plan['config_sha256'])
            write(output / 'profile.json', dict(config_sha256=plan['config_sha256'], selected_microbatch=8,
                  attempts=[dict(status='measured', device='Simulated A100', microbatch=8)]))
            if key == 'unrelated_export':
                from hashlib import sha256
                payload = b'unrelated fixture export'
                (output / 'selected.pt').write_bytes(payload)
                write(output / 'training.json', dict(weights_sha256=sha256(payload).hexdigest(),
                      optimizer_steps=4, train_groups=4, device='cpu'))
            cmd = [bash, '-c', SHELL, 'fixture', posix(root / (version + '-training/run107.sh')),
                   python, posix(root), posix(root), posix(output), posix(token), '2000000000']
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
            expected = version == 'v166'
            if (result.returncode == 0) != expected:
                raise AssertionError((version, key, result.returncode, result.stdout, result.stderr))
            if not expected:
                assert not (output / 'completion.json').exists()
                marker = ('No journaled checkpoint' if key == 'unrelated_export' else 'training.json')
                assert marker in result.stderr, result.stderr
            results[f'{version}_{key}'] = result.returncode
    return dict(exit_codes=results, process_fixture=True, gpu_used=False, blind_labels_opened=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bash', default='bash')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        result = check(Path(directory), args.bash)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))
