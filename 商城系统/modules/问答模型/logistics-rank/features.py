"""Cache the exact official BGE cross-encoder logits and classifier embeddings."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'v142-state-training'))
try:
    from state_net import render
finally:
    sys.path.pop(0)

MODEL_SHA='d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286'


def digest(path):
    sha=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b''):
            sha.update(block)
    return sha.hexdigest()


def rows(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def pair(turns,focus,candidate):
    query,document,_=render(dict(turns=turns,focus=focus,card=candidate['text'],history=True))
    identity=hashlib.sha256(json.dumps([query,document],ensure_ascii=False,separators=(',', ':')).encode()).hexdigest()
    return identity,query,document


def model_files(path):
    inventory={f.name:digest(f) for f in path.iterdir() if f.is_file() and f.suffix in {'.json','.model','.safetensors'}}
    if inventory.get('model.safetensors')!=MODEL_SHA:
        raise ValueError('The official local v2-m3 checkpoint differs')
    return inventory


def encoder(path,device,length):
    args=dict(local_files_only=True,trust_remote_code=False)
    token=AutoTokenizer.from_pretrained(path,**args)
    token.truncation_side='left'
    dtype=torch.bfloat16 if device.type=='cuda' else torch.float32
    network=AutoModelForSequenceClassification.from_pretrained(path,torch_dtype=dtype,use_safetensors=True,**args).to(device).eval()

    def encode(items):
        packed=token([x[1] for x in items],[x[2] for x in items],padding=True,truncation='longest_first',
                     max_length=length,return_token_type_ids=False,return_tensors='pt').to(device)
        with torch.inference_mode():
            raw=network.roberta(**packed).last_hidden_state[:,0]
            representation=network.classifier.dense(raw).tanh()
            logit=network.classifier.out_proj(representation).flatten()
        return [(score,vec) for score,vec in zip(logit.float().cpu().tolist(),representation.float().cpu(),strict=True)]
    return encode


def atomic(state,dest):
    tmp=dest.with_suffix(dest.suffix+'.partial')
    with tmp.open('wb') as stream:
        torch.save(state,stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp,dest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',type=Path,required=True)
    p.add_argument('--files',type=Path,nargs='+',required=True)
    p.add_argument('--cache',type=Path,required=True)
    p.add_argument('--device',choices=('cpu','cuda'),default='cpu')
    p.add_argument('--batch',type=int,default=12)
    p.add_argument('--threads',type=int,default=6)
    p.add_argument('--length',type=int,default=256)
    args=p.parse_args()
    torch.set_num_threads(args.threads)
    device=torch.device(args.device)
    if device.type=='cuda' and (not torch.cuda.is_available() or not torch.cuda.is_bf16_supported()):
        p.error('CUDA BF16 is required')
    model=model_files(args.base)
    config=dict(model=model,length=args.length,device=args.device,format=1)
    state=torch.load(args.cache,map_location='cpu',weights_only=True) if args.cache.exists() else dict(config=config,values={})
    if state['config']!=config:
        raise ValueError('Cache configuration changed; use a new cache')
    pending={}
    for path in args.files:
        for row in rows(path):
            for candidate in row['candidates']:
                if not candidate.get('supervised',True):
                    continue
                item=pair(row['turns'],row.get('focus'),candidate)
                if item[0] not in state['values']:
                    pending[item[0]]=item
    missing=sorted(pending.values(),key=lambda item:len(item[1])+len(item[2]))
    print(json.dumps(dict(cached=len(state['values']),pending=len(missing),device=args.device)),flush=True)
    if not missing:
        return
    encode=encoder(args.base,device,args.length)
    for start in range(0,len(missing),args.batch):
        items=missing[start:start+args.batch]
        for (key,_,_),(score,vector) in zip(items,encode(items),strict=True):
            state['values'][key]=(score,vector)
        if start//args.batch%6==5:
            atomic(state,args.cache)
            print(f'{start+len(items)}/{len(missing)}',flush=True)
    atomic(state,args.cache)
    print(json.dumps(dict(total=len(state['values']),sha256=digest(args.cache))),flush=True)

if __name__=='__main__':
    main()

