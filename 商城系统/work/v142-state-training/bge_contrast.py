"""Measure the official larger BGE cross-encoder on the exact same dev contrasts."""
from collections import defaultdict
import json
from pathlib import Path
import sys

import torch
from transformers import AutoModelForSequenceClassification,AutoTokenizer

from examples import audited_product
from state_net import render


def main(base,dev):
    torch.set_num_threads(3)
    options=dict(local_files_only=True,trust_remote_code=False)
    tokenizer=AutoTokenizer.from_pretrained(base,**options)
    model=AutoModelForSequenceClassification.from_pretrained(base,use_safetensors=True,**options).eval()
    rows=audited_product(dev)
    bins=defaultdict(dict)
    with torch.inference_mode():
        for start in range(0,len(rows),8):
            group=rows[start:start+8]
            features=[render(x) for x in group]
            inputs=tokenizer([x[0] for x in features],[x[1] for x in features],padding=True,truncation=True,max_length=256,
                             return_token_type_ids=False,return_tensors='pt')
            scores=model(**inputs).logits[:,0].tolist()
            for row,score in zip(group,scores,strict=True):
                bins[row['query']][row['label']]=score
    differences=[g['support']-g['conflict'] for g in bins.values() if set(g)=={'support','conflict'}]
    print(json.dumps(dict(parameters=sum(p.numel() for p in model.parameters()),paired=len(differences),
                          support_above_conflict=sum(d>0 for d in differences),ties=sum(d==0 for d in differences)),indent=2))

if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]))
