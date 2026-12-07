"""Compare prior and memory adapters on held-out direct and callback dialogues."""

import argparse
from hashlib import sha256
from pathlib import Path

from collect_cpu import expand
from compare_models import grade,predict,read,write


def report(panel,decisions):
    seal=read(panel/"seal.json")
    for name,value in seal.items():
        if sha256((panel/name).read_bytes()).hexdigest()!=value:
            raise ValueError(f"Changed panel: {name}")
    record=read(decisions)
    if (record["public_sha256"]!=seal["public.json"] or record["proof_mode"]!="top_without_threshold"
            or set(record["arms"])!={"continuation","memory"}):
        raise ValueError("Unexpected memory readout")
    if record["arms"]["continuation"]["checkpoint_sha256"]!="7982385b480172bb28af80e0f7360c0f876321f23c44aeca2d6ceae50e8bb662":
        raise ValueError("Unexpected continuation baseline")
    cases=read(panel/"public.json")
    outputs=predict(cases,{}, {},expand(cases,record))
    labels=read(panel/"labels.json")
    sections={}
    for title,is_memory in (("direct",False),("long_followup",True)):
        rows=[row for row in cases if row["id"].endswith("-memory")==is_memory]
        keys={row["id"] for row in rows}
        values,_=grade(rows,{k:outputs[k] for k in keys},{k:labels[k] for k in keys})
        raw={}
        assistant={}
        for name in ("continuation","memory"):
            inference=values[name]
            raw[name]={k:v for k,v in inference.items() if k.startswith("field_")}
            raw[name].update(supported_raw_evidence_top1=inference["correct"],supported=inference["supported"])
            assistant[name]=dict(values[name+"_scoped"])
        sections[title]=dict(raw=raw,scoped=assistant)
    # Use the new weight only if recall improves and the direct-query model does not regress.
    direct=sections["direct"]["raw"]
    memory=sections["long_followup"]["raw"]
    stable=all(direct["memory"][metric]>=direct["continuation"][metric] for metric in
               ("field_top1","field_top2","supported_raw_evidence_top1"))
    improved=memory["memory"]["field_top1"]>memory["continuation"]["field_top1"]
    no_errors=all(sect["scoped"]["memory"]["wrong"]==0 for sect in sections.values())
    selected="memory" if stable and improved and no_errors else "continuation"
    return dict(seal=seal,logits_sha256=record["logits_sha256"],arms={k:v["checkpoint_sha256"] for k,v in record["arms"].items()},
                sections=sections,selected_weight=selected,direct_ranking_not_regressed=stable,
                long_followup_raw_top1_improved=improved,public_activation=False)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for field in ("panel","decisions","out"):
        p.add_argument("--"+field,type=Path,required=True)
    a=p.parse_args()
    write(a.out,report(a.panel,a.decisions))
