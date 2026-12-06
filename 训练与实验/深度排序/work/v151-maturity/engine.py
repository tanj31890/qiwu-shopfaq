"""Offline listwise LoRA training for public catalogue menu ranking."""
import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import pickle
import random
import signal
import tempfile
import time

import torch
import transformers
import peft
from torch import nn
from peft import LoraConfig, get_peft_model, get_peft_model_state_dict, set_peft_model_state_dict
from transformers import AutoModelForSequenceClassification, AutoTokenizer


NULL='无可匹配的厂商条目；需要进一步核实型号、适用条件、本人订单或收到的实物。'


def task(scenario):
    if scenario.startswith('external_esci'):
        return 'search'
    if scenario.startswith('external_t2ranking'):
        return 'passage'
    if scenario.startswith('external_hetpqa'):
        return 'relevance'
    if scenario.startswith('external_semipqa'):
        return 'attribute'
    return 'answer'


def use_null(scenario):
    return task(scenario) not in {'search','passage'}


def weight(scenario):
    return {'search':.05,'passage':.10,'relevance':.50,'attribute':.50}.get(
        task(scenario),1. if scenario.startswith('external_') else 4.)


def digest(path):
    result=sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            result.update(b)
    return result.hexdigest()


def render(turns,focus):
    history='；'.join(t[-90:] for t in turns[-4:-1])
    return '当前子问：'+focus[-160:]+('。前文：'+history if history else '')


def metadata(base):
    files=[p for p in base.iterdir() if p.is_file() and
           (p.suffix in {'.json','.txt','.safetensors','.model'} or p.name=='pytorch_model.bin')]
    if not any(p.suffix=='.safetensors' or p.name=='pytorch_model.bin' for p in files):
        raise ValueError('Missing local model weights')
    return {p.name:digest(p) for p in sorted(files)}


def prepare(path, catalogue):
    rows=[]
    for raw in path.read_bytes().splitlines():
        r=json.loads(raw)
        ids=[i.removeprefix('PUBLIC/') for i in r['ids']]
        raw_gold=r.get('gold')
        values=[raw_gold] if isinstance(raw_gold,str) else raw_gold or []
        gold=frozenset(i.removeprefix('PUBLIC/') for i in values)
        if (not ids or len(ids)!=len(set(ids)) or not all(i in catalogue for i in ids)
                or len(gold)!=len(values) or not gold.issubset(ids) or not r['turns'] or not r['focus']):
            raise ValueError(f'Invalid row {len(rows)+1} in {path.name}')
        question=render(r['turns'],r['focus'])
        action={'search':'Find the exact matching product: ','passage':'检索与问题相关的网页段落：',
                'relevance':'Find product evidence relevant to this question: ',
                'attribute':'Select the product attribute relevant to this question: '}.get(task(r['scenario']))
        if action:
            question=action+r['focus']
        if not gold and not use_null(r['scenario']):
            raise ValueError(f'Retrieval menu has no judged positive: {path}, row {len(rows)+1}')
        rows.append((question,ids,gold,r['scenario']))
    if not rows:
        raise ValueError(f'Empty data: {path}')
    return rows


def catalogue(root):
    cards=json.loads((root/'cards.json').read_bytes())
    descriptions=json.loads((root/'descriptions.json').read_bytes())
    return {i:(descriptions[i]+'\n'+v if descriptions.get(i) else v) for i,v in cards.items()}


def pairs(rows,cards,args,rng,empty):
    left,right,winners,sizes=[],[],[],[]
    for question,ids,gold,tag in rows:
        if rng is not None and args.negatives and len(ids)-len(gold)>args.negatives:
            bad=[i for i in ids if i not in gold]
            # Always include the most similar lexical distractors plus a rotating subset.
            keys=set(question)
            bad.sort(key=lambda i:(-len(keys&set(cards[i])),i))
            hard=args.negatives//2
            chosen=bad[:hard]+rng.sample(bad[hard:],args.negatives-hard)
            ids=[i for i in ids if i in gold]+chosen
            rng.shuffle(ids)
        allow_null=use_null(tag)
        left.extend([question]*(len(ids)+allow_null))
        right.extend(cards[i] for i in ids)
        if allow_null:
            right.append({'relevance':'None of the offered evidence is relevant to the product question.',
                          'attribute':'None of the offered product attributes is relevant.'}.get(task(tag),empty))
        winners.append(tuple(i for i,key in enumerate(ids) if key in gold) or (len(ids),))
        sizes.append(len(ids)+allow_null)
    return left,right,winners,sizes


def stack(rows,cards,tokenizer,args,rng=None):
    left,right,winners,sizes=pairs(rows,cards,args,rng,NULL)
    inputs=tokenizer(left,right,padding=True,truncation='longest_first',max_length=args.length,
                     pad_to_multiple_of=8,return_tensors='pt').to(args.device)
    return inputs,winners,sizes


def model_for(base,rank,device):
    backbone=AutoModelForSequenceClassification.from_pretrained(
        base,local_files_only=True,num_labels=1)
    config=LoraConfig(r=rank,lora_alpha=rank*2,lora_dropout=.05,
                      target_modules=['query','value'],modules_to_save=['classifier'])
    model=get_peft_model(backbone,config).to(device)
    if not any('lora_' in n and p.requires_grad for n,p in model.named_parameters()):
        raise ValueError('No LoRA layers matched this backbone')
    return model


def precision(args):
    return torch.autocast('cuda',dtype=torch.bfloat16) if args.device=='cuda' else nullcontext()


def logits(model,packet,args):
    with precision(args):
        return model(**packet).logits.float().reshape(-1)


def group_loss(logits_by_group,positive,weights=None):
    padded=nn.utils.rnn.pad_sequence(logits_by_group,batch_first=True,padding_value=-torch.inf)
    mask=torch.zeros_like(padded,dtype=torch.bool)
    for i,positions in enumerate(positive):
        mask[i,list(positions)]=True
    loss=(torch.logsumexp(padded,dim=1)
          -torch.logsumexp(padded.masked_fill(~mask,-torch.inf),dim=1))
    return (loss*weights).sum()/weights.sum() if weights is not None else loss.mean()


@torch.inference_mode()
def predict(model,rows,cards,tokenizer,args):
    model.eval()
    values=[]
    for start in range(0,len(rows),args.eval_batch):
        block=rows[start:start+args.eval_batch]
        packet,targets,sizes=stack(block,cards,tokenizer,args)
        chunks=[]
        for offset in range(0,sum(sizes),16):
            tokens={key:tensor[offset:offset+16] for key,tensor in packet.items()}
            chunks.append(logits(model,tokens,args).cpu())
        result=torch.cat(chunks).split(sizes)
        values.extend((x,y,tag) for x,y,(_,_,_,tag) in zip(result,targets,block,strict=True))
    return values


def score(values,margin=0.):
    total=dict(groups=len(values),eligible=0,top1=0,top3=0,top5=0,mrr=0.,mean_choice_position=0.,
               null=0,null_correct=0,accepted=0,accepted_correct=0)
    total['ndcg10']=0.
    for scores,target,tag in values:
        allow_null=use_null(tag)
        public=scores[:-1] if allow_null else scores
        order=public.argsort(descending=True).tolist()
        picked=order[0]
        accept=allow_null and float(public[picked]-scores[-1])>=margin
        total['accepted']+=accept
        total['accepted_correct']+=accept and picked in target
        if len(public) in target:
            total['null']+=1
            total['null_correct']+=not accept
        else:
            total['eligible']+=1
            rank=next(i+1 for i,key in enumerate(order) if key in target)
            total['top1']+=rank==1
            total['top3']+=rank<=3
            total['top5']+=rank<=5
            total['mrr']+=1./rank
            actual=sum(1/math.log2(i+2) for i,p in enumerate(order[:10]) if p in target)
            ideal=sum(1/math.log2(i+2) for i in range(min(10,len(target))))
            total['ndcg10']+=actual/ideal
            total['mean_choice_position']+=rank
    total['mrr']/=max(1,total['eligible'])
    total['ndcg10']/=max(1,total['eligible'])
    total['mean_choice_position']/=max(1,total['eligible'])
    return total


def calibrate(values):
    best=(-1,-1)
    breakpoints={float(scores[:-1].max()-scores[-1]) for scores,_,_ in values}
    if not breakpoints or not all(math.isfinite(x) for x in breakpoints):
        raise ValueError('Missing or nonfinite calibration scores')
    margin=math.nextafter(max(breakpoints),math.inf)
    for option in sorted(breakpoints)+[margin]:
        r=score(values,option)
        accepted_wrong=r['accepted']-r['accepted_correct']
        objective=(r['accepted_correct']+r['null_correct']-2*accepted_wrong,-accepted_wrong)
        if objective>best:
            best=objective
            margin=option
    return margin


def adapter(model):
    return {k:v.detach().cpu().clone() for k,v in get_peft_model_state_dict(model).items()}


def write_report(path, payload):
    draft = path.with_name(path.name+'.pending')
    with draft.open('w',encoding='utf8') as handle:
        json.dump(payload,handle,indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    draft.replace(path)


def persist(folder,state):
    target=folder/'latest.pt'
    partial=folder/'latest.partial'
    with partial.open('wb') as f:
        torch.save(state,f)
        f.flush()
        os.fsync(f.fileno())
    if target.exists():
        target.replace(folder/'previous.pt')
    partial.replace(target)
    if os.name!='nt':
        descriptor=os.open(folder,os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def restore(folder):
    errors=[]
    for file in ('latest.pt','previous.pt'):
        p=folder/file
        if p.exists():
            try:
                return torch.load(p,map_location='cpu',weights_only=True)
            except (RuntimeError,EOFError,ValueError,OSError,pickle.UnpicklingError) as exc:
                errors.append(f'{file}: {exc}')
                if file=='latest.pt':
                    p.replace(folder/f'latest.corrupt-{time.time_ns()}.pt')
    raise ValueError('No readable checkpoint. '+'; '.join(errors))


def preflight(args):
    if not args.out.is_absolute() and args.device=='cuda':
        raise ValueError('--out must be an absolute path on the persistent volume')
    args.out.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=args.out,prefix='.storage-check-') as f:
        f.write(b'shopfaq')
        f.flush()
        os.fsync(f.fileno())
    if args.device=='cuda':
        if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
            raise RuntimeError('CUDA with BF16 support is required')
        v=torch.ones((32,32),device='cuda')
        with precision(args):
            if (v@v).dtype!=torch.bfloat16:
                raise RuntimeError('BF16 arithmetic probe failed')
        torch.cuda.synchronize()
    info=dict(device=torch.cuda.get_device_name() if args.device=='cuda' else 'cpu',
              torch=str(torch.__version__),cuda=torch.version.cuda,
              memory_bytes=torch.cuda.get_device_properties(0).total_memory if args.device=='cuda' else None)
    print(json.dumps(info),flush=True)
    return info


def train(args):
    hw=preflight(args)
    cards=catalogue(args.data)
    train_rows=prepare(args.data/'train.jsonl',cards)
    valid_rows=prepare(args.data/'dev.jsonl',cards)
    if args.limit:
        train_rows=train_rows[:args.limit]
    config=dict(base=metadata(args.base),files={name:digest(args.data/name) for name in
                ('cards.json','descriptions.json','train.jsonl','dev.jsonl')},
                trainer=digest(Path(__file__)),entrypoint=digest(Path(stack.__code__.co_filename)),
                torch=str(torch.__version__),device=args.device,
                transformers=transformers.__version__,peft=peft.__version__,
                rank=args.rank,length=args.length,batch=args.batch,microbatch=args.microbatch,epochs=args.epochs,seed=args.seed,
                rate=args.lr,negatives=args.negatives,limit=args.limit,eval_batch=args.eval_batch,
                max_updates=args.max_updates,eval_every=args.eval_every,
                initialization=digest(args.init) if args.init else None)
    tokenizer=AutoTokenizer.from_pretrained(args.base,local_files_only=True)
    model=model_for(args.base,args.rank,args.device)
    optimizer=torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=args.lr)
    epoch=cursor=step=0
    best=None
    if args.resume:
        saved=restore(args.out)
        if saved['config']!=config:
            raise ValueError('Training configuration, dependencies or data changed')
        set_peft_model_state_dict(model,saved['model'])
        optimizer.load_state_dict(saved['optimizer'])
        torch.set_rng_state(saved['rng'])
        if args.device=='cuda':
            torch.cuda.set_rng_state(saved['cuda_rng'])
        epoch,cursor,step,best=saved['epoch'],saved['cursor'],saved['step'],saved['best']
    elif (args.out/'latest.pt').exists() or (args.out/'previous.pt').exists():
        raise ValueError('Run already has checkpoints. Use --resume or a new directory.')
    elif args.init:
        initialization=torch.load(args.init,map_location='cpu',weights_only=True)
        if initialization['config']['base']!=config['base'] or initialization['config']['rank']!=args.rank:
            raise ValueError('Warm-start adapter and base model do not match')
        installed=set_peft_model_state_dict(model,initialization['model'])
        if installed.unexpected_keys:
            raise ValueError(f'Unexpected warm-start keys: {installed.unexpected_keys}')
        print(json.dumps(dict(warm_start=config['initialization'],source_step=initialization['step'])),flush=True)
    requested_stop=False

    def stop(*_):
        nonlocal requested_stop
        requested_stop=True

    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)

    def save():
        persist(args.out,dict(config=config,model=adapter(model),optimizer=optimizer.state_dict(),
                              rng=torch.get_rng_state(),cuda_rng=torch.cuda.get_rng_state() if args.device=='cuda' else None,
                              epoch=epoch,cursor=cursor,step=step,best=best))

    def validate():
        nonlocal best
        values=predict(model,valid_rows,cards,tokenizer,args)
        native=[v for v in values if v[2]!='external_epqa_dev_en']
        auxiliary=[v for v in values if v[2]=='external_epqa_dev_en']
        margin=calibrate(native)
        report=score(native,margin)
        false_accept=report['accepted']-report['accepted_correct']
        key=(report['accepted_correct']+report['null_correct']-2*false_accept,report['mrr'],report['top3'])
        if best is None or key>tuple(best['key']):
            best=dict(key=key,step=step,model=adapter(model),margin=margin,dev=report,
                      auxiliary_dev=score(auxiliary,margin) if auxiliary else None)
        print(json.dumps(dict(epoch=epoch,step=step,dev=report,
                              auxiliary_dev=score(auxiliary,margin) if auxiliary else None)),flush=True)

    elapsed=time.monotonic()
    tokens_seen=0
    following=step
    if args.device=='cuda':
        torch.cuda.reset_peak_memory_stats()
    total_steps=math.ceil(len(train_rows)/args.batch)*args.epochs
    if args.max_updates:
        total_steps=min(total_steps,args.max_updates)
    warmup=max(1,total_steps//20)
    while epoch<args.epochs and (step<total_steps or cursor):
        order=list(range(len(train_rows)))
        random.Random(args.seed+epoch).shuffle(order)
        model.train()
        while cursor<len(order) and step<total_steps:
            idx=order[cursor:cursor+args.batch]
            batch_rows=[train_rows[i] for i in idx]
            denominator=sum(weight(row[3]) for row in batch_rows)
            step_rng=random.Random(args.seed+step)
            step_lr=args.lr*min(1.,(step+1)/warmup)*(.2+.8*(1.-step/total_steps))
            for group in optimizer.param_groups:
                group['lr']=step_lr
            optimizer.zero_grad(set_to_none=True)
            loss=torch.zeros((),device=args.device)
            for start in range(0,len(batch_rows),args.microbatch):
                block=batch_rows[start:start+args.microbatch]
                packet,target,sizes=stack(block,cards,tokenizer,args,step_rng)
                tokens_seen+=int(packet['attention_mask'].sum().item())
                predictions=logits(model,packet,args).split(sizes)
                group_weights=[weight(row[3]) for row in block]
                weights=torch.tensor(group_weights,device=args.device)
                piece=group_loss(predictions,target,weights)*(sum(group_weights)/denominator)
                if not torch.isfinite(piece):
                    raise RuntimeError('Nonfinite training loss')
                piece.backward()
                loss+=piece.detach()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.)
            optimizer.step()
            cursor+=len(idx)
            step+=1
            evaluated=args.eval_every and (step%args.eval_every==0 or step==total_steps)
            if evaluated:
                validate()
                model.train()
            if evaluated or step%args.checkpoint_every==0 or args.stop_step==step or requested_stop:
                save()
                print(json.dumps(dict(step=step,epoch=epoch,loss=float(loss.detach()))),flush=True)
            if args.stop_step==step or requested_stop:
                return
        if not args.eval_every:
            validate()
        epoch+=1
        cursor=0
        save()
        if requested_stop:
            return
    export=args.out/'selected.pt'
    tmp=export.with_suffix('.partial')
    torch.save(dict(config=config,**best),tmp)
    tmp.replace(export)
    info=dict(**hw,optimizer_steps=step,session_steps=step-following,selected_step=best['step'],
              trainable_params=sum(p.numel() for p in model.parameters() if p.requires_grad),
              dev=best['dev'],auxiliary_dev=best['auxiliary_dev'],weights_sha256=digest(export),train_groups=len(train_rows),
              tokens_per_second=tokens_seen/max(.001,time.monotonic()-elapsed),
              peak_allocated=torch.cuda.max_memory_allocated() if args.device=='cuda' else None,
              peak_reserved=torch.cuda.max_memory_reserved() if args.device=='cuda' else None)
    write_report(args.out/'training.json',info)
    print(json.dumps(info),flush=True)


def evaluate(args):
    checkpoint_path=args.init or args.out/'selected.pt'
    checkpoint=torch.load(checkpoint_path,map_location='cpu',weights_only=True)
    cfg=checkpoint['config']
    if cfg['base']!=metadata(args.base) or any(cfg['files'][f]!=digest(args.data/f) for f in ('cards.json','descriptions.json')):
        raise ValueError('Checkpoint and evaluation inputs differ')
    args.length=cfg['length']
    tokenizer=AutoTokenizer.from_pretrained(args.base,local_files_only=True)
    model=model_for(args.base,cfg['rank'],args.device)
    set_peft_model_state_dict(model,checkpoint['model'])
    cards=catalogue(args.data)
    if args.extra_cards:
        for key,value in json.loads(args.extra_cards.read_bytes()).items():
            if cards.setdefault(key,value)!=value:
                raise ValueError(f'Evaluation card conflicts with trained catalogue: {key}')
    data=prepare(args.holdout,cards)
    values=predict(model,data,cards,tokenizer,args)
    report=dict(overall=score(values,checkpoint['margin']),holdout_sha256=digest(args.holdout),
                checkpoint_sha256=digest(checkpoint_path),margin=checkpoint['margin'])
    report['by_scenario']={tag:score([x for x in values if x[2]==tag],checkpoint['margin'])
                           for tag in sorted({x[2] for x in values})}
    report['paired_cases']=[dict(index=i,scenario=x[2],**score([x],checkpoint['margin'])) for i,x in enumerate(values)]
    write_report(args.report,report)
    print(json.dumps(report,ensure_ascii=False),flush=True)


def probe(args):
    info=preflight(args)
    cards=catalogue(args.data)
    rows=prepare(args.data/'train.jsonl',cards)
    rows.sort(key=lambda r:(min(len(r[1]),args.negatives+len(r[2])) if args.negatives else len(r[1]),len(r[0])),reverse=True)
    rows=rows[:args.batch]
    tokenizer=AutoTokenizer.from_pretrained(args.base,local_files_only=True)
    model=model_for(args.base,args.rank,args.device)
    optimizer=torch.optim.AdamW((p for p in model.parameters() if p.requires_grad),lr=args.lr)
    packet,target,sizes=stack(rows,cards,tokenizer,args,random.Random(args.seed))
    model.train()
    if args.device=='cuda':
        torch.cuda.reset_peak_memory_stats()
    elapsed=[]
    for _ in range(3):
        begin=time.monotonic()
        optimizer.zero_grad(set_to_none=True)
        loss=group_loss(logits(model,packet,args).split(sizes),target)
        loss.backward()
        optimizer.step()
        if args.device=='cuda':
            torch.cuda.synchronize()
        elapsed.append(time.monotonic()-begin)
    report=dict(**info,batch=len(rows),pairs=sum(sizes),loss=float(loss.detach()),
                pairs_per_second=sum(sizes)*2/sum(elapsed[1:]),
                peak_allocated=torch.cuda.max_memory_allocated() if args.device=='cuda' else None,
                peak_reserved=torch.cuda.max_memory_reserved() if args.device=='cuda' else None)
    if args.report:
        write_report(args.report, report)
    print(json.dumps(report),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=('preflight','probe','train','evaluate'))
    for name in ('base','data','out','holdout','report','init','extra-cards'):
        p.add_argument('--'+name,type=Path,required=name=='out')
    for name,default in (('epochs',4),('length',192),('rank',16),('batch',8),('eval-batch',4),('seed',148),
                         ('negatives',8),('checkpoint-every',25),('stop-step',0),('limit',0),('threads',4),('microbatch',0),
                         ('max-updates',0),('eval-every',0)):
        p.add_argument('--'+name,type=int,default=default)
    p.add_argument('--lr',default=2e-4,type=float)
    p.add_argument('--device',choices=('cpu','cuda'),default='cuda')
    p.add_argument('--resume',action='store_true')
    a=p.parse_args()
    a.microbatch=a.microbatch or a.batch
    if a.length not in range(48,513,8) or min(a.batch,a.eval_batch,a.rank,a.epochs,a.checkpoint_every)<=0:
        p.error('Use positive sizes and a length divisible by eight between 48 and 512')
    if not 0<a.microbatch<=a.batch:
        p.error('Microbatch must be within the effective batch size')
    if min(a.max_updates,a.eval_every,a.negatives,a.limit)<0:
        p.error('Limits must be nonnegative')
    if a.command!='preflight' and (not a.base or not a.data):
        p.error('Specify --base and --data')
    if a.command=='evaluate' and (not a.holdout or not a.report):
        p.error('Specify --holdout and --report')
    torch.set_num_threads(a.threads)
    torch.manual_seed(a.seed)
    {'preflight':preflight,'probe':probe,'train':train,'evaluate':evaluate}[a.command](a)


if __name__=='__main__':
    main()
