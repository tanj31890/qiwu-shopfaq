"""Fit a bounded listwise residual on the published BGE relevance scores."""
import argparse
from collections import Counter
import json
from pathlib import Path
import signal

import torch
from torch import nn
from torch.nn import functional as F

from features import atomic,digest,pair,rows


class Ranker(nn.Module):
    def __init__(self,width):
        super().__init__()
        self.residual=nn.Linear(width,1,bias=False)
        nn.init.zeros_(self.residual.weight)
        self.log_scale=nn.Parameter(torch.zeros(()))
        self.bias=nn.Parameter(torch.zeros(()))

    def forward(self,raw,features):
        correction=2*torch.tanh(self.residual(F.normalize(features,dim=-1)).squeeze(-1))
        score=raw+correction
        confidence=torch.sigmoid(score*self.log_scale.clamp(-5,3).exp()+self.bias)
        return score,confidence,correction


def data(path,cached):
    records=list(rows(path))
    if not records or len({r['id'] for r in records})!=len(records):
        raise ValueError(f'Missing or repeated queries in {path}')
    raw,features,labels,weights,groups=[],[],[],[],[]
    for r in records:
        truth=r['ranking']
        known={}
        judged=[c for c in r['candidates'] if c.get('supervised',True)]
        per_query=(.4 if r.get('provenance')=='synthetic_reviewed_train_only' else 1.)/max(1,len(judged))
        for c in judged:
            index=len(raw)
            expected=pair(r['turns'],r.get('focus'),c)[0]
            value,vector=cached[expected]
            raw.append(value)
            features.append(vector)
            labels.append({'support':1,'conflict':0,'no_evidence':0,'unknown':-1}[c['label']])
            weights.append(per_query)
            known[c['id']]=(index,c['label'])
        annotated=[(known[ref][0],known[ref][1]) for ref in truth['positives']+truth['negatives']] if truth['eligible'] else []
        if annotated:
            pos=[i for i,label in annotated if label=='support']
            neg=[i for i,label in annotated if label=='conflict']
            if not pos or not neg or len(annotated)!=len(pos)+len(neg) or len(set(pos+neg))!=len(pos)+len(neg):
                raise ValueError(f'Invalid supervised ranking set: {r["id"]}')
            groups.append((pos,neg,.4 if r.get('provenance')=='synthetic_reviewed_train_only' else 1.))
    meta={field:{v for r in records for v in (r[field] if isinstance(r[field],list) else [r[field]])}
          for field in ('id','group','families','publishers','original_documents')}
    return (torch.tensor(raw),torch.stack(features),torch.tensor(labels),torch.tensor(weights),groups,meta)


def report(model,item):
    raw,features,labels,_,groups,_=item
    with torch.inference_mode():
        scores,confidence,delta=model(raw,features)
        count=Counter()
        base=Counter()
        for pos,neg,_ in groups:
            if scores[pos].max()>scores[neg].max():count['right']+=1
            elif scores[pos].max()==scores[neg].max():count['tied']+=1
            if raw[pos].max()>raw[neg].max():base['right']+=1
            elif raw[pos].max()==raw[neg].max():base['tied']+=1
        known=labels>=0
        probabilities=confidence[known].clamp(1e-6,1-1e-6)
        loss=F.binary_cross_entropy(probabilities,labels[known].float()).item()
        safe_mask=(labels==0)
        positives=(labels==1)
        mistaken=int((safe_mask & (confidence>=.8)).sum())
        correct=int((positives & (confidence>=.8)).sum())
        return dict(groups=len(groups),rank_exact=count['right'],rank_tied=count['tied'],frozen_bge_rank_exact=base['right'],
                    supported_candidates=int(positives.sum()),explicit_negative_candidates=int(safe_mask.sum()),
                    support_at_point8=correct,false_support_at_point8=mistaken,calibration_nll=loss,
                    max_absolute_correction=delta.abs().max().item())


def train(args):
    args.out.mkdir(parents=True,exist_ok=True)
    torch.set_num_threads(2)
    cache=torch.load(args.cache,map_location='cpu',weights_only=True)
    splits=[data(path,cache['values']) for path in (args.train,args.dev,args.test)]
    seen={field:set() for field in splits[0][-1]}
    for _,_,_,_,_,meta in splits:
        for key,its in meta.items():
            if seen[key]&its:
                raise ValueError(f'Cross-split leak: {key}')
            seen[key].update(its)
    raw,features,labels,weights,groups,_=splits[0]
    if not groups or len(set(labels.tolist())&{0,1})!=2:
        raise ValueError('Missing explicit reviewed competitors')
    known=labels>=0
    group_weights=torch.tensor([g[2] for g in groups])
    config=dict(cache=digest(args.cache), train=digest(args.train),dev=digest(args.dev),test=digest(args.test),
                code={p:digest(Path(__file__).with_name(p)) for p in ('fit.py','features.py')},
                model=cache['config'],steps=args.steps,learning_rate=args.lr,torch=str(torch.__version__))
    model=Ranker(features.shape[1])
    optimizer=torch.optim.AdamW(model.parameters(),lr=args.lr,weight_decay=.05)
    state_file=args.out/'latest.pt'
    step=0
    best_key=None
    if args.resume:
        state=torch.load(state_file,map_location='cpu',weights_only=True)
        if state['config']!=config:
            raise ValueError('Resume inputs or settings differ')
        model.load_state_dict(state['head'])
        optimizer.load_state_dict(state['optimizer'])
        step,best_key=state['step'],state['best']
    elif state_file.exists() or (args.out/'best.pt').exists():
        raise ValueError('Use --resume or choose a new run folder')

    def save_dev():
        nonlocal best_key
        metrics=report(model,splits[1])
        key=(metrics['rank_exact'],-metrics['false_support_at_point8'],-metrics['calibration_nll'])
        artifact=dict(head=model.state_dict(),config=config,step=step,best=key)
        if best_key is None or key>best_key:
            best_key=key
            atomic(artifact,args.out/'best.pt')
        record=dict(split='dev',step=step,**metrics)
        with (args.out/'metrics.jsonl').open('a',encoding='utf8') as stream:
            stream.write(json.dumps(record)+'\n')
        print(json.dumps(record),flush=True)

    def checkpoint():
        atomic(dict(head=model.state_dict(),config=config,step=step,best=best_key,optimizer=optimizer.state_dict()),state_file)

    stop=False
    def interrupt(*_):
        nonlocal stop
        stop=True
    for sig in (signal.SIGINT,signal.SIGTERM):
        signal.signal(sig,interrupt)
    if not args.resume:
        save_dev()
        checkpoint()
    for i in range(step,args.steps):
        optimizer.zero_grad(set_to_none=True)
        scores,_,delta=model(raw,features)
        ranking=torch.stack([scores[pos+neg].logsumexp(0)-scores[pos].logsumexp(0) for pos,neg,_ in groups])
        probabilities=scores.detach()[known]*model.log_scale.clamp(-5,3).exp()+model.bias
        calibration=F.binary_cross_entropy_with_logits(probabilities,labels[known].float(),reduction='none')
        loss=(ranking*group_weights).sum()/group_weights.sum()+.2*(calibration*weights[known]).sum()/weights[known].sum()+.1*delta.square().mean()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
        optimizer.step()
        step=i+1
        if step%5==0 or step==args.steps:
            save_dev()
        if step%5==0 or step==args.steps or stop or step==args.stop_after:
            checkpoint()
        if stop or step==args.stop_after:
            return
    selected=torch.load(args.out/'best.pt',weights_only=True,map_location='cpu')
    model.load_state_dict(selected['head'])
    result={'best_step':selected['step'],'train':report(model,splits[0]),'dev':report(model,splits[1]),'heldout':report(model,splits[2])}
    (args.out/'result.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(json.dumps(result),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('cache','train','dev','test','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--steps',type=int,default=40)
    p.add_argument('--lr',type=float,default=.015)
    p.add_argument('--stop-after',type=int,default=0)
    p.add_argument('--resume',action='store_true')
    args=p.parse_args()
    if args.steps<1 or args.lr<=0 or not 0<=args.stop_after<=args.steps:
        p.error('Invalid optimization schedule')
    train(args)

if __name__=='__main__':
    main()
