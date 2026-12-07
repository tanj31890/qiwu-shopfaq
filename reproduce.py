"""Run the storefront training and experiments from the project root."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
EXPERIMENTS = ROOT / '训练与实验'
WORK = EXPERIMENTS / '深度排序/work'
TRAINER = WORK / 'v169-training'
PANEL = WORK / 'v169-targeted-panel'
BASE = ROOT / '商城系统/models/bge-reranker-v2-m3'
DATA = WORK / 'v169-recovery/conversation-fit'
INITIAL_ADAPTER = EXPERIMENTS / '排序训练/起始权重.pt'


def run(script, *args):
    return subprocess.call([sys.executable, '-B', '-X', 'utf8', str(script), *map(str, args)], cwd=ROOT)


def main():
    from prepare_layout import prepare
    prepare()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', choices=['dialogue', 'ranking', 'resume-demo', 'train'])
    parser.add_argument('--out', type=Path, help='Output file for an experiment or directory for training')
    initialization = parser.add_mutually_exclusive_group()
    initialization.add_argument('--initial-adapter', type=Path, help='Use a different initial LoRA adapter')
    initialization.add_argument('--from-base', action='store_true', help='Train a new LoRA adapter from the public backbone')
    parser.add_argument('--resume', action='store_true', help='Continue the same A100 training run')
    args = parser.parse_args()
    if args.task != 'train' and (args.initial_adapter or args.from_base or args.resume):
        parser.error('Initialization and resume options apply to A100 training.')
    if args.task == 'resume-demo':
        return run(TRAINER / 'check_cpu.py')

    names = {'train': 'ranker', 'dialogue': 'dialogue-intent.json', 'ranking': 'ranking-comparison.json'}
    output = (args.out or ROOT / 'runs' / names[args.task]).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.task == 'dialogue':
        code = run(EXPERIMENTS / '对话意图/训练角色区分.py', output)
        if not code:
            published = ROOT / '商城系统/models/bge-small-zh-dialogue/intent.json'
            print('与商城权重逐字节一致' if output.read_bytes() == published.read_bytes() else '重建的权重文件与商城文件存在差异')
        return code
    if args.task == 'ranking':
        return run(WORK / 'v169-recovery/grade_targeted.py', '--panel', PANEL,
                   '--decisions', PANEL / 'cuda-decisions.json', '--out', output)

    recipe = ['--base', BASE, '--data', DATA, '--out', output, '--device', 'cuda',
              '--rank', 32, '--length', 256, '--batch', 24, '--microbatch', 12,
              '--epochs', 2, '--lr', 1e-5, '--seed', 160, '--negatives', 8,
              '--eval-every', 2360, '--eval-batch', 4, '--checkpoint-every', 25, '--threads', 2]
    if not args.from_base:
        initial = args.initial_adapter or INITIAL_ADAPTER
        if not initial.is_file():
            parser.error(f'Cannot read the initial adapter at {initial}')
        recipe.extend(['--init', initial.resolve()])
    if args.resume:
        recipe.append('--resume')
    return run(TRAINER / 'train_entry.py', 'train', *recipe)


if __name__ == '__main__':
    raise SystemExit(main())
