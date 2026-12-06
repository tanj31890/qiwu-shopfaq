"""Compare frozen, incumbent and candidate on isolated development categories."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from types import SimpleNamespace

import torch
from peft import set_peft_model_state_dict
from transformers import AutoModelForSequenceClassification,AutoTokenizer

from build import SCOPES, add_groups, scope_groups
from train_entry import engine,use_null


def panels():
    splits = {'calibration':'calibration','dev':'diagnostic'}
    grouped, pin = scope_groups(SCOPES/'cases.jsonl',splits)
    cards = {}
    groups, _ = add_groups(grouped,cards,splits)
    assert set(groups)==set(splits.values())
    def rows(items):
        return [(engine.render(r['turns'],r['focus']),r['ids'],frozenset(r['gold']),r['scenario']) for r in items]
    return {name:(items,rows(items)) for name,items in groups.items()},cards,pin


def top_and_margin(score, task):
    public = score[:-1] if use_null(task) else score
    top = int(public.argmax())
    margin = float(public[top]-score[-1]) if use_null(task) else None
    if not public.isfinite().all() or (margin is not None and not math.isfinite(margin)):
        raise ValueError('Model scores are not finite')
    return top,margin


def cutoff(values):
    bad = []
    for score,target,task in values:
        top,margin = top_and_margin(score,task)
        if margin is not None and top not in target:
            bad.append(margin)
    return math.nextafter(max([0.,*bad]),math.inf)


def grade(items, values, threshold):
    grouped = defaultdict(dict)
    for row,(score,target,task) in zip(items,values,strict=True):
        top,margin = top_and_margin(score,task)
        if margin is None:
            label, right = 'role', top in target
        elif row['gold']:
            label, right = 'positive', margin>=threshold and top in target
        else:
            label, right = 'negative', margin<threshold
        record = grouped[(row['scope_family'],row['scope_intent'])]
        if label in record:
            raise ValueError('Two rows in the same intent had the same applicability')
        record[label] = right
        if margin is not None:
            record[label+'_wrong_accept'] = margin>=threshold and top not in target
    return grouped


def paired_gain(baseline,candidate):
    families = defaultdict(list)
    for key, before in baseline.items():
        after = candidate[key]
        score = lambda item: item['positive'] and item['negative']
        families[key[0]].append(int(score(after))-int(score(before)))
    means = [sum(v)/len(v) for v in families.values()]
    rng = random.Random(160)
    samples = sorted(sum(rng.choices(means,k=len(means)))/len(means) for _ in range(10000))
    return {'families':len(means),'mean':sum(means)/len(means),'lower_95_one_sided':samples[499]}


def run(args):
    engine.use_null = use_null
    torch.set_num_threads(4)
    groups,cards,pin = panels()
    tuning = SimpleNamespace(device=args.device,length=256,eval_batch=args.eval_batch)
    tokenizer = AutoTokenizer.from_pretrained(args.base,local_files_only=True)
    base_hashes = engine.metadata(args.base)
    arms = {}
    metrics = {}
    for name,checkpoint in [('frozen',None),('incumbent',args.incumbent),('candidate',args.candidate)]:
        if checkpoint is None:
            model = AutoModelForSequenceClassification.from_pretrained(args.base,local_files_only=True,num_labels=1).to(args.device)
        else:
            state = torch.load(checkpoint,map_location='cpu',weights_only=True)
            if state['config']['base']!=base_hashes:
                raise ValueError('Checkpoint base differs from evaluation base')
            model = engine.model_for(args.base,state['config']['rank'],args.device)
            set_peft_model_state_dict(model,state['model'])
        threshold = cutoff(engine.predict(model,groups['calibration'][1],cards,tokenizer,tuning))
        details = grade(groups['diagnostic'][0],engine.predict(model,groups['diagnostic'][1],cards,tokenizer,tuning),threshold)
        arms[name] = details
        metrics[name] = {'groups':len(details),'threshold':threshold,
                         'checkpoint_sha256':engine.digest(checkpoint) if checkpoint else None,
                         'metrics':{key:sum(row[key] for row in details.values()) for key in next(iter(details.values()))},
                         'paired_passed':sum(r['positive'] and r['negative'] for r in details.values())}
        del model
        print(name,metrics[name],flush=True)
    report = {'scope_source_sha256':pin,'base_sha256':base_hashes,'arms':metrics,
              'proof_pair_gain':{k:paired_gain(arms[k],arms['candidate']) for k in ('incumbent','frozen')},
              'status':'development_diagnostic_only','public_activation':False}
    with args.out.open('x',encoding='utf-8') as f:
        json.dump(report,f,indent=2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('base','incumbent','candidate','out'):
        parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    parser.add_argument('--eval-batch',type=int,default=4)
    run(parser.parse_args())
