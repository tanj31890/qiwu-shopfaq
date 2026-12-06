"""Reuse the warm-start ranker with separate field selection and evidence tasks."""

from pathlib import Path
import pickle
import sys
import time


sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v151-maturity'))
import engine

original_stack = engine.stack
original_weight = engine.weight
original_use_null = engine.use_null
original_calibrate = engine.calibrate


def use_null(scenario):
    return scenario != 'v160_scope_role' and original_use_null(scenario)


def weight(scenario):
    if scenario.startswith('v160_scope_'):
        return 8.
    if scenario.startswith('sim_rank_'):
        return .5
    return original_weight(scenario)


def stack(rows,cards,tokenizer,args,rng=None):
    return original_stack(rows,cards,tokenizer,args,rng)


def calibrate(values):
    return original_calibrate([row for row in values if use_null(row[2])])


def restore(folder):
    required = {'config','model','optimizer','rng','cuda_rng','epoch','cursor','step','best'}
    errors = []
    for name in ('latest.pt','previous.pt'):
        path = folder/name
        if not path.exists():
            continue
        try:
            state = engine.torch.load(path,map_location='cpu',weights_only=True)
            if not isinstance(state,dict) or not required<=state.keys():
                raise ValueError('Checkpoint state is incomplete')
            return state
        except (RuntimeError,EOFError,ValueError,OSError,pickle.UnpicklingError,IndexError) as error:
            errors.append(f'{name}: {error}')
            if name=='latest.pt':
                path.replace(folder/f'latest.corrupt-{time.time_ns()}.pt')
    raise ValueError('No readable checkpoint. '+'; '.join(errors))


if __name__ == '__main__':
    engine.use_null = use_null
    engine.weight = weight
    engine.stack = stack
    engine.calibrate = calibrate
    engine.restore = restore
    engine.main()
