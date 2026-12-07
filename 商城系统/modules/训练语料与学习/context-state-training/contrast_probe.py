"""Measure ranked support on the existing two-candidate development controls."""
from collections import defaultdict
import json
from pathlib import Path
import sys

import torch

from examples import audited_product
from state_net import batch,initialize


def run(base, dev, checkpoints):
    torch.set_num_threads(2)
    device=torch.device('cpu')
    rows=audited_product(dev)
    result={}
    for source in checkpoints:
        checkpoint=torch.load(source,map_location='cpu',weights_only=True)
        model,tokenizer=initialize(base,0,device)
        model.load_state_dict(checkpoint['model'])
        model.eval()
        groups=defaultdict(dict)
        with torch.inference_mode():
            for start in range(0,len(rows),16):
                sample=rows[start:start+16]
                tokens,mask,_=batch(tokenizer,sample,checkpoint['length'],device)
                output,_=model(tokens,mask,'evidence')
                for row,scores in zip(sample,output.softmax(-1).tolist(),strict=True):
                    key=row['id'].partition('/PUBLIC/')[0]
                    if row['label'] in groups[key]:
                        raise ValueError('This comparison needs one example per label and query')
                    groups[key][row['label']]=scores[0]
        margins=[g['support']-g['conflict'] for g in groups.values() if set(g)=={'support','conflict'}]
        result[Path(source).parent.name]=dict(pairs=len(margins),support_above_conflict=sum(m>0 for m in margins),
                                             ties=sum(m==0 for m in margins))
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    run(sys.argv[1],sys.argv[2],sys.argv[3:])
