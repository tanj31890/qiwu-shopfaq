"""Measure field selection and applicability without exposing test labels to inference."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import sys


WORK = Path(__file__).resolve().parents[1]
ARMS = ('frozen','incumbent','candidate')
FILES = ('cases.jsonl','catalogue.json','labels.jsonl')


def digest(path):
    result = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(4*1024*1024),b''):
            result.update(block)
    return result.hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def write(path, value):
    with path.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)
        f.write('\n')


def load_panel(folder, labels=False):
    seal = read(folder/'seal.json')['files_sha256']
    names = FILES if labels else FILES[:2]
    for name in names:
        if digest(folder/name)!=seal[name]:
            raise ValueError(f'Changed panel input: {name}')
    cases = lines(folder/'cases.jsonl')
    catalogue = read(folder/'catalogue.json')
    if len({r['id'] for r in cases})!=len(cases):
        raise ValueError('Duplicate case ID')
    if any(set(r)!={'id','category','family','fields','menu','turns'} or r['fields']!={
            field:axes['reference'] for field,axes in catalogue[r['family']].items()} for r in cases):
        raise ValueError('Unexpected public data schema or catalogue definition')
    return cases,catalogue,{k:seal[k] for k in names}


def requested(cases,catalogue,render,masked,axes):
    cards, rows, groups = {},[],[]
    for case in cases:
        key = case['id']
        fields = sorted(case['fields'])
        turns = masked(case['turns'],fields)
        role_ids = []
        for i,field in enumerate(fields):
            role_id = f'{key}/role/{i}'
            role_ids.append(role_id)
            role = catalogue[case['family']][field]
            scope = '。'.join(f'{label}：{role[axis]}' for axis,label in axes.items())
            cards[role_id] = f'商品规格字段：{field}。含义：{case["fields"][field]}。{scope}'
        role_query = render(turns,'选择顾客所指的规格字段。'+turns[-1])
        rows.append((role_query,role_ids,frozenset(role_ids[:1]),'v160_scope_role'))
        original_ids = sorted(case['menu'])
        card_ids = [f'{key}/proof/{i}' for i in range(len(original_ids))]
        cards.update((code,case['menu'][original]) for code,original in zip(card_ids,original_ids,strict=True))
        for field in fields:
            focus = f'顾客已选择规格字段“{field}”。查找当前适用原件。'+case['turns'][-1]
            rows.append((render(case['turns'],focus),card_ids,frozenset(),'v160_scope_proof'))
        groups.append((key,fields,original_ids))
    return cards,rows,groups


def decisions(groups,values,threshold,top_and_margin):
    stream = iter(values)
    out = {}
    for key,fields,cards in groups:
        rank,_,task = next(stream)
        first,_ = top_and_margin(rank,task)
        proofs = {}
        for field in fields:
            scores,_,task = next(stream)
            top,margin = top_and_margin(scores,task)
            proofs[field] = cards[top] if margin>=threshold else None
        out[key] = {'field':fields[first],'evidence_by_field':proofs}
    if next(stream,None) is not None:
        raise ValueError('Inference yielded extra outputs')
    return out


def predict(args):
    sys.path.insert(0,str(WORK/'v160-training'))
    from build import AXES,masked
    from evaluate_scope import cutoff,top_and_margin
    from train_entry import engine,use_null
    from types import SimpleNamespace
    from peft import set_peft_model_state_dict
    from transformers import AutoModelForSequenceClassification,AutoTokenizer
    import torch

    cases,catalogue,pin = load_panel(args.panel)
    engine.use_null = use_null
    torch.set_num_threads(4)
    tok = AutoTokenizer.from_pretrained(args.base,local_files_only=True)
    base = engine.metadata(args.base)
    if base!=read(WORK/'v151-maturity/bge.json')['files']:
        raise ValueError('Expected pinned BGE base')
    calibration = args.data/'dev.jsonl'
    data_receipt = read(args.data/'receipt.json')
    for name in ('dev.jsonl','cards.json','descriptions.json'):
        if digest(args.data/name)!=data_receipt['files'][name]:
            raise ValueError('Calibration input changed')
    dev_cards = engine.catalogue(args.data)
    dev = [row for row in engine.prepare(calibration,dev_cards) if row[3]=='v160_scope_proof']
    if not dev:
        raise ValueError('Empty calibration panel')
    cards,rows,groups = requested(cases,catalogue,engine.render,masked,AXES)
    options = SimpleNamespace(device=args.device,length=256,eval_batch=4)
    output = {}
    for name,checkpoint in zip(ARMS,(None,args.incumbent,args.candidate),strict=True):
        adapter_pin = None
        if checkpoint is None:
            model = AutoModelForSequenceClassification.from_pretrained(args.base,local_files_only=True,num_labels=1).to(args.device)
        else:
            adapter_pin = digest(checkpoint)
            receipt = read(checkpoint.with_name('training.json'))
            weights = torch.load(checkpoint,map_location='cpu',weights_only=True)
            if (weights['config']['base']!=base or weights['config']['rank']!=32 or
                    receipt['weights_sha256']!=adapter_pin or receipt['selected_step']!=weights['step']):
                raise ValueError('Expected a verified selected adapter for the pinned base')
            if name=='incumbent' and weights['config']['files']!=read(WORK/'v151-maturity/dataset/receipt.json')['hashes']:
                raise ValueError('Incumbent was not trained on the pinned v151 release')
            if name=='candidate' and weights['config']['files']!=data_receipt['files']:
                raise ValueError('Candidate was not trained on the frozen v161 release')
            model = engine.model_for(args.base,32,args.device)
            installed = set_peft_model_state_dict(model,weights['model'])
            if installed.unexpected_keys:
                raise ValueError('Unexpected adapter parameters')
        threshold = cutoff(engine.predict(model,dev,dev_cards,tok,options))
        result = decisions(groups,engine.predict(model,rows,cards,tok,options),threshold,top_and_margin)
        output[name] = dict(checkpoint_sha256=adapter_pin,threshold=threshold,rows=result)
        del model
        print(f'{name}: {len(result)} predictions',flush=True)
    write(args.out,dict(public_pins=pin,code_sha256=digest(Path(__file__)),data=data_receipt['files'],
                        calibration_rows=len(dev),arms=output))


def paired_bootstrap(baseline,candidate):
    families = defaultdict(list)
    for key in sorted(baseline):
        families[key[0]].append(int(candidate[key])-int(baseline[key]))
    effects = [sum(v)/len(v) for v in families.values()]
    rng = random.Random(161)
    means = sorted(sum(rng.choices(effects,k=len(effects)))/len(effects) for _ in range(10000))
    return {'families':len(effects),'mean_gain':sum(effects)/len(effects),'lower_95_one_sided':means[499]}


def assess(cases, labels, arms):
    ids = {r['id'] for r in cases}
    if ids!=labels.keys() or set(arms)!=set(ARMS):
        raise ValueError('Prediction or label row set differs')
    identity = {}
    for case in cases:
        label = labels[case['id']]
        pair = (case['family'],label['pair_id'])
        fixed = (case['category'],case['turns'],case['fields'],label['target_field'])
        if identity.setdefault(pair,fixed)!=fixed:
            raise ValueError('Evidence arms changed the customer intent or catalogue')
    results,passed = {},{}
    for name, arm in arms.items():
        if ids!=arm['rows'].keys() or not math.isfinite(arm['threshold']):
            raise ValueError('Missing predictions or invalid calibration threshold')
        metrics = defaultdict(Counter)
        pairs = defaultdict(list)
        for case in cases:
            key = case['id']
            label, outcome = labels[key], arm['rows'][key]
            gold, field = set(label['supporting_card_ids']),label['target_field']
            picked, replies = outcome['field'],outcome['evidence_by_field']
            if (field not in case['fields'] or picked not in case['fields'] or not gold<=case['menu'].keys()
                    or replies.keys()!=case['fields'].keys() or any(v is not None and v not in case['menu'] for v in replies.values())):
                raise ValueError(f'Unknown field or card in {name}: {key}')
            proof = replies[field]
            right = proof in gold if gold else proof is None
            joint = picked==field and right
            pairs[(case['family'],label['pair_id'])].append((bool(gold),joint))
            for bucket in ('overall','category/'+case['category']):
                count = metrics[bucket]
                count.update({'rows':1,'field_correct':picked==field,'grounded_joint':joint,
                              'supported':bool(gold),'missing':not gold,
                              'clicked_proof_correct':bool(gold) and right,'clicked_proof_rejected':not gold and right,
                              'clicked_wrong_accept':proof is not None and proof not in gold,
                              'autonomous_wrong_accept':replies[picked] is not None and (picked!=field or replies[picked] not in gold)})
        if any(sorted(s for s,_ in pair)!=[False,True] for pair in pairs.values()):
            raise ValueError('Expected exactly one supported and one missing case per family intent')
        passed[name] = {k:all(ok for _,ok in v) for k,v in pairs.items()}
        results[name] = {'metrics':metrics,'joint_pairs':sum(passed[name].values()),'pairs':len(pairs)}
    gains = {name:paired_bootstrap(passed[name],passed['candidate']) for name in ARMS[:-1]}
    after = results['candidate']['metrics']['overall']
    before = results['incumbent']['metrics']['overall']
    quality = (gains['incumbent']['lower_95_one_sided']>0 and after['field_correct']>=before['field_correct']
               and after['clicked_wrong_accept']==0 and after['autonomous_wrong_accept']==0)
    return {'arms':results,'joint_pair_gain':gains,'shadow_quality_passed':quality,'public_activation':False}


def grade(args):
    cases,_,pins = load_panel(args.panel,labels=True)
    record = read(args.predictions)
    if record['public_pins']!={name:pins[name] for name in FILES[:2]} or record['code_sha256']!=digest(Path(__file__)):
        raise ValueError('Predictions belong to different public inputs or evaluation code')
    raw = lines(args.panel/'labels.jsonl')
    labels = {r['id']:r for r in raw}
    if len(labels)!=len(raw):
        raise ValueError('Duplicate evaluation label')
    result = assess(cases,labels,record['arms'])
    write(args.out,dict(result,predictions_sha256=digest(args.predictions),labels_sha256=pins['labels.jsonl']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    pred,score = sub.add_parser('predict'),sub.add_parser('grade')
    for command,keys in ((pred,('base','data','panel','incumbent','candidate','out')),
                         (score,('panel','predictions','out'))):
        for key in keys:
            command.add_argument('--'+key,type=Path,required=True)
    pred.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    args = parser.parse_args()
    {'predict':predict,'grade':grade}[args.command](args)
