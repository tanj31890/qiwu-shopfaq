"""Freeze a development-only confidence cutoff and report support coverage."""
import argparse
import json
import math
from pathlib import Path

import torch

from features import digest
from fit import data,Ranker


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('dev','cache','checkpoint','out'):
        p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args()
    torch.set_num_threads(2)
    state=torch.load(args.checkpoint,map_location='cpu',weights_only=True)
    if state['config']['dev']!=digest(args.dev) or state['config']['cache']!=digest(args.cache):
        raise ValueError('Calibration must use the locked development split')
    source=torch.load(args.cache,map_location='cpu',weights_only=True)
    raw,feats,labels,_,_,_=data(args.dev,source['values'])
    rank=Ranker(feats.shape[1])
    rank.load_state_dict(state['head'])
    with torch.inference_mode():
        _,probs,_=rank(raw,feats)
    labeled_false=probs[labels==0]
    if not len(labeled_false):
        raise ValueError('Calibration needs reviewed negatives')
    # Compare Python double precision on stored FP32 outputs; a strict cutoff
    # cannot accidentally include a false candidate due to tensor rounding.
    cutoff=max(.8,math.nextafter(float(labeled_false.max()),math.inf))
    judged=[(int(label),p) for label,p in zip(labels.tolist(),probs.tolist(),strict=True) if label>=0]
    receipt=dict(checkpoint=digest(args.checkpoint),dev=digest(args.dev),dev_only=True,
                 cutoff=cutoff,known_support=int((labels==1).sum()),known_negative=len(labeled_false),
                 accepted_support=sum(label==1 and score>=cutoff for label,score in judged),
                 accepted_negative=sum(label==0 and score>=cutoff for label,score in judged),
                 launch_mode='shadow',state_authority='existing independent verification')
    with args.out.open('x',encoding='utf8') as stream:
        json.dump(receipt,stream,indent=2)
    print(json.dumps(receipt),flush=True)

if __name__=='__main__':
    main()
