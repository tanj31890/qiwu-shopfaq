"""Train state operations or public product evidence and pointers."""
import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import random
import signal
import sys

import torch
from torch.nn import functional as F

from examples import assert_disjoint, audited_product, crosswoz
from state_net import LABELS, ROLES, batch, initialize, locate, pointer


def hash_file(path):
    sha = sha256()
    with Path(path).open('rb') as stream:
        for data in iter(lambda:stream.read(4*1024*1024),b''):
            sha.update(data)
    return sha.hexdigest()


def atomic(state,target):
    temporary=target.with_suffix('.tmp')
    with temporary.open('wb') as stream:
        torch.save(state,stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary,target)


def objectives(rows, spans, allowed):
    targets = {}
    for role in allowed:
        matches = [(i,locate(mapping,row['spans'].get(role))) for i,(row,mapping) in enumerate(zip(rows,spans,strict=True))]
        targets[role] = [(i,anchor) for i,anchor in matches if anchor]
    return targets


def training_loss(net, tokenizer, data, args, device, class_weights):
    features, mask, offsets = batch(tokenizer,data,args.length,device)
    targets = torch.tensor([LABELS[args.task].index(row['label']) for row in data],device=device)
    with torch.autocast('cuda', dtype=torch.bfloat16) if device.type == 'cuda' else nullcontext():
        scores, spans = net(features,mask,args.task)
        weights=torch.tensor([row.get('weight',1.) for row in data],device=device)
        meter=F.cross_entropy(scores.float(),targets,weight=class_weights,reduction='none')
        loss=(weights*meter).sum()/(weights*class_weights[targets]).sum()
        terms = []
        for role, anchors in objectives(data,offsets,ROLES).items():
            if anchors:
                ix = [a[0] for a in anchors]
                labels = torch.tensor([a[1] for a in anchors],device=device)
                start_loss=F.cross_entropy(spans[role][ix,0].float(),labels[:,0],reduction='none')
                end_loss=F.cross_entropy(spans[role][ix,1].float(),labels[:,1],reduction='none')
                terms.append((weights[ix]*(start_loss+end_loss)).sum()/(2*weights[ix].sum()))
        if terms:
            loss = loss + .5 * torch.stack(terms).mean()
        if args.paired:
            groups=defaultdict(lambda:[[],[]])
            for i,row in enumerate(data):
                if row['label'] in {'support','conflict'}:
                    groups[row['query']][row['label']=='conflict'].append(i)
            comparisons=[(a,b) for positives,negatives in groups.values() for a in positives for b in negatives]
            if comparisons:
                logodds=scores[:,0].float()-scores[:,1:].float().logsumexp(-1)
                pos,neg=map(list,zip(*comparisons,strict=True))
                groupscale=weights[pos]+weights[neg]
                ranking=F.softplus(logodds[neg]-logodds[pos])
                loss=loss+.8*(groupscale*ranking).sum()/groupscale.sum()
    return loss


def measure(net, tokenizer, rows, args, device, *, history=True):
    labels = LABELS[args.task]
    confusion = [[0]*len(labels) for _ in labels]
    pointers = Counter()
    net.eval()
    with torch.inference_mode():
        for start in range(0,len(rows),args.batch):
            data = rows[start:start+args.batch]
            if not history:
                data = [dict(row,history=False) for row in data]
            features, mask, offsets = batch(tokenizer,data,args.length,device)
            scores, spans = net(features,mask,args.task)
            for row, predicted in zip(data,scores.argmax(-1).tolist(),strict=True):
                confusion[labels.index(row['label'])][predicted] += 1
            for role,matches in objectives(data,offsets,ROLES).items():
                selected = spans[role].float().cpu()
                pointers[f'{role}_gold'] += sum(role in row['spans'] for row in data)
                pointers[f'{role}_visible'] += len(matches)
                for i,(a,b) in matches:
                    anchored = [offsets[i][a][0],offsets[i][a][1],offsets[i][b][2]]
                    predicted = pointer(selected[i],offsets[i])
                    pointers[f'{role}_exact_supported_token_span'] += predicted == anchored
    f1s = [2*r[i]/(sum(r)+sum(row[i] for row in confusion)) for i,r in enumerate(confusion) if sum(r)>0]
    return dict(rows=len(rows), labels=labels, confusion=confusion, macro_f1=sum(f1s)/len(f1s), pointers=dict(pointers), history=history)


def load_data(path, spans, args, limit):
    return crosswoz(path,limit,args.seed) if args.task=='operation' else audited_product(path,spans,limit)


def training_batches(rows,size,seed,paired):
    rng=random.Random(seed)
    if not paired:
        ix=list(range(len(rows)))
        rng.shuffle(ix)
        return [ix[start:start+size] for start in range(0,len(ix),size)]
    queries=defaultdict(list)
    for i,r in enumerate(rows):
        queries[r['query']].append(i)
    groups=list(queries.values())
    rng.shuffle(groups)
    batches,current=[],[]
    for group in groups:
        if current and len(current)+len(group)>size:
            batches.append(current)
            current=[]
        current.extend(group)
    if current:
        batches.append(current)
    return batches


def run(args):
    args.out.mkdir(parents=True,exist_ok=True)
    device=torch.device(args.device)
    if device.type=='cuda' and (not torch.cuda.is_available() or not torch.cuda.is_bf16_supported()):
        raise ValueError('CUDA BF16 is required')
    torch.set_num_threads(args.threads)
    torch.manual_seed(args.seed)
    random.seed(args.seed)
    files=[args.train,args.dev,args.test,args.train_spans,args.dev_spans,args.test_spans,args.augment_train,args.augment_spans,args.init_from]
    verified_manifest=json.loads((args.base/'model-manifest.json').read_bytes())
    for name,digest in verified_manifest['files'].items():
        if Path(name).name!=name or hash_file(args.base/name)!=digest:
            raise ValueError(f'Model hash differs: {name}')
    run_config={key:val for key,val in vars(args).items() if not isinstance(val,Path) and key not in {'resume','device','threads','stop_after'} }
    run_config.update(base=verified_manifest, inputs=[hash_file(x) if x else None for x in files], torch=str(torch.__version__),
                      python=sys.version_info[:2], device_type=device.type,
                      code={name:hash_file(Path(__file__).with_name(name)) for name in ('fit.py','examples.py','state_net.py')})
    run_config=json.loads(json.dumps(run_config))
    receipt=args.out/'settings.json'
    if args.resume:
        if json.loads(receipt.read_bytes())!=run_config:
            raise ValueError('Resume parameters or input provenance differ')
    else:
        with receipt.open('x',encoding='utf-8') as stream:
            json.dump(run_config,stream,indent=2)
    train,dev,test=(load_data(path, spans,args,limit) for path,spans,limit in zip(files[:3],files[3:6],(args.train_limit,args.dev_limit,args.test_limit),strict=True))
    if args.augment_train:
        if args.task!='evidence':
            raise ValueError('Only product evidence has an auxiliary training file')
        train.extend(audited_product(args.augment_train,args.augment_spans))
    assert_disjoint(train,dev,test)
    data_labels=Counter(r['label'] for r in train)
    print(json.dumps(dict(train=len(train),dev=len(dev),test=len(test),train_labels=data_labels),ensure_ascii=False),flush=True)
    weights=torch.tensor([min(5, math.sqrt(max(data_labels.values())/max(1,data_labels.get(l,0)))) for l in LABELS[args.task]],device=device)
    model,tokenizer=initialize(args.base,args.layers,device)
    if args.init_from:
        transfer=torch.load(args.init_from,map_location='cpu',weights_only=True)
        if transfer['base']!=verified_manifest:
            raise ValueError('Transfer encoder base differs')
        model.load_state_dict(transfer['model'])
    parameters=list(p for p in model.parameters() if p.requires_grad)
    optimizer=torch.optim.AdamW(parameters,lr=args.lr)
    epoch,offset,step,best=0,0,0,-1.0
    if args.resume:
        saved=torch.load(args.out/'latest.pt',map_location='cpu',weights_only=True)
        model.load_state_dict(saved['model'])
        optimizer.load_state_dict(saved['optimizer'])
        torch.set_rng_state(saved['rng'])
        if device.type=='cuda':
            torch.cuda.set_rng_state_all(saved['cuda_rng'])
        epoch,offset,step,best=(saved[k] for k in ('epoch','offset','step','best'))

    def state():
        return dict(model=model.state_dict(),base=verified_manifest,step=step,task=args.task,length=args.length)

    def latest():
        atomic(dict(**state(),optimizer=optimizer.state_dict(),rng=torch.get_rng_state(),
                    cuda_rng=torch.cuda.get_rng_state_all() if device.type=='cuda' else None,
                    epoch=epoch,offset=offset,best=best),args.out/'latest.pt')

    def report(split,metrics):
        output = dict(split=split,epoch=epoch,step=step,**metrics)
        with (args.out/'metrics.jsonl').open('a',encoding='utf8') as stream:
            stream.write(json.dumps(output,ensure_ascii=False)+'\n')
        print(json.dumps(output,ensure_ascii=False),flush=True)

    stop=False
    def interrupted(*_):
        nonlocal stop
        stop=True
    signal.signal(signal.SIGINT,interrupted)
    signal.signal(signal.SIGTERM,interrupted)
    while epoch<args.epochs:
        schedule=training_batches(train,args.batch,args.seed+epoch,args.paired)
        model.train()
        if args.layers==0:
            model.encoder.eval()
        for start in range(offset,len(schedule)):
            data=[train[j] for j in schedule[start]]
            optimizer.zero_grad(set_to_none=True)
            loss=training_loss(model,tokenizer,data,args,device,weights)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(parameters,1.0,error_if_nonfinite=True)
            optimizer.step()
            step+=1
            offset=start+1
            if step%10==0:
                print(f'step={step} loss={loss.item():.5f}',flush=True)
            if stop or args.stop_after and step>=args.stop_after:
                latest()
                return
        evaluation=measure(model,tokenizer,dev,args,device)
        report('dev',evaluation)
        if evaluation['macro_f1']>best:
            best=evaluation['macro_f1']
            atomic(state(),args.out/'best.pt')
        epoch,offset=epoch+1,0
        latest()
    model.load_state_dict(torch.load(args.out/'best.pt',map_location='cpu',weights_only=True)['model'])
    report('heldout',measure(model,tokenizer,test,args,device))
    if args.task=='operation':
        report('heldout_last_only',measure(model,tokenizer,test,args,device,history=False))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('base','train','dev','test','out'):
        p.add_argument('--'+name,type=Path,required=True)
    for name in ('train-spans','dev-spans','test-spans','augment-train','augment-spans','init-from'):
        p.add_argument('--'+name,type=Path)
    for name,default in [('train-limit',0),('dev-limit',0),('test-limit',0),('layers',1),('batch',16),('epochs',2),('length',224),('threads',4),('seed',401),('stop-after',0)]:
        p.add_argument('--'+name,type=int,default=default)
    p.add_argument('--task',choices=LABELS,default='operation')
    p.add_argument('--device',choices=['cpu','cuda'],default='cpu')
    p.add_argument('--lr',type=float,default=6e-5)
    p.add_argument('--paired',action='store_true')
    p.add_argument('--resume',action='store_true')
    args=p.parse_args()
    if min(args.batch,args.epochs,args.threads)<1 or not 64<=args.length<=512 or not 0<=args.layers<=3:
        p.error('Invalid batch, epoch, thread, layer, or context length')
    if args.paired and args.task!='evidence':
        p.error('Pairwise loss is defined for public product evidence')
    run(args)

if __name__=='__main__':
    main()



