"""Apply the same-adapter promotion gate to the frozen catalogue-alias experiment."""

import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from collect_cpu import expand
from compare_models import grade, predict, read, write

BASE="7982385b480172bb28af80e0f7360c0f876321f23c44aeca2d6ceae50e8bb662"
ARMS=("continuation","targeted")
RANK=("field_top1","field_top2","correct")


def assessment(folder,source):
    seal=read(folder/"seal.json")
    for name,pin in seal.items():
        assert sha256((folder/name).read_bytes()).hexdigest()==pin
    receipt=read(source)
    assert receipt["public_sha256"]==seal["public.json"]
    assert receipt["proof_mode"]=="top_without_threshold"
    assert set(receipt["arms"])==set(ARMS) and receipt["arms"]["continuation"]["checkpoint_sha256"]==BASE
    cases=read(folder/"public.json")
    labels=read(folder/"labels.json")
    selections=predict(cases,{}, {},expand(cases,receipt))
    split=defaultdict(list)
    for row in cases:
        key=row["id"]
        if key.startswith("ind-"):
            title="independent_"+labels[key]["scenario"]
        else:
            title="regression_followup" if key.endswith("-memory") else "regression_direct"
        split[title].append(row)
    result={}
    for name,rows in split.items():
        keys=[row["id"] for row in rows]
        metrics,_=grade(rows,{key:selections[key] for key in keys},{key:labels[key] for key in keys})
        result[name]={}
        for arm in ARMS:
            result[name][arm]={"raw":dict(metrics[arm]),"scoped":dict(metrics[arm+"_scoped"])}
    stable=all(m["targeted"]["raw"].get(key,0)>=m["continuation"]["raw"].get(key,0)
               for m in result.values() for key in RANK)
    gains=result["independent_followup"]
    gain=gains["targeted"]["raw"]["field_top1"]>gains["continuation"]["raw"]["field_top1"]
    proofs=all(m["targeted"]["scoped"]["wrong"]==0 and
               all(m["targeted"]["scoped"].get(key,0)>=m["continuation"]["scoped"].get(key,0)
                   for key in ("correct","missing_rejected","field_top1","field_top2")) and
               m["targeted"]["scoped"].get("explicit_override_on_ambiguous",0)==0 for m in result.values())
    return dict(seal=seal,arms={x:y["checkpoint_sha256"] for x,y in receipt["arms"].items()},
                selected_weight="targeted" if stable and gain and proofs else "continuation",
                training=dict(steps=280,train_groups=2226,validation_groups=432,warm_start=BASE),
                validation=dict(raw_nonregression=stable,independent_followup_top1_gain=gain,scoped_nonregression=proofs),
                sections=result,logits_sha256=receipt["logits_sha256"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("panel","decisions","out"):
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    write(args.out,assessment(args.panel,args.decisions))
