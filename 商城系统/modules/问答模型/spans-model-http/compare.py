"""Join an off-mode receipt to a model-mode replay of precisely the same raw turns."""
import argparse
from collections import Counter
import json
from pathlib import Path

from rank_client import fingerprint
from replay import sources


def read(root):
    summary=json.loads((root/"summary.json").read_bytes())
    rows={}
    for row in map(json.loads,(root/"responses.jsonl").read_bytes().splitlines()):
        key=(row["route"],row["key"])
        if key in rows:
            raise ValueError("Duplicate observation")
        rows[key]=row
    return summary,rows


def correct_part(r,i,ref,expected):
    if i>=len(r["parts"]) or not ref or r["http"]!=200:
        return False
    part=r["parts"][i]
    evidence=r["evidence"].get(ref,{})
    frozen=expected.get("frozen")
    return bool(part["action"]=="answer" and set(part["refs"])=={ref} and evidence.get("verified")
            and (not frozen or (evidence["sha"],evidence["locator"])==(frozen["source_sha256"],frozen["source_section"])))


def compare(off,on):
    a,old=read(off)
    b,new=read(on)
    if a["mode"]!="off" or a["suite"]!=b["suite"] or set(old)!=set(new):
        raise ValueError("Need matched observations and an off-mode baseline")
    truth={key:(fingerprint(ts),expects) for key,ts,expects in sources(a["suite"])}
    counts={}
    changes=[]
    for key,r in old.items():
        route,case=key
        s=new[key]
        sha,expects=truth[case]
        if sha!=r["turns_sha256"] or sha!=s["turns_sha256"]:
            raise ValueError("Original dialogues differ")
        c=counts.setdefault(route,Counter())
        c["requests"]+=1
        c["http_200_both"]+=r["http"]==s["http"]==200
        c["same_response_actions_text_citations"]+=s["parts"]==r["parts"]
        c["same_offered_option_sets"]+=sorted(s["choices"])==sorted(r["choices"])
        c["same_evidence_readbacks"]+=s["evidence"]==r["evidence"]
        c["option_order_changes"]+=s["choices"]!=r["choices"] and sorted(s["choices"])==sorted(r["choices"])
        for i,expect in enumerate(expects):
            ref=expect.get("ref")
            if not ref:continue
            was=correct_part(r,i,ref,expect)
            now=correct_part(s,i,ref,expect)
            c["supportable"]+=1
            c["direct_before"]+=was
            c["direct_after"]+=now
            c["new_direct"]+=now and not was
            c["lost_direct"]+=was and not now
            if now!=was:
                changes.append(dict(route=route,case=case,ask=i,ref=ref,old=was,new=now))
    for route,c in counts.items():
        if c["requests"]!=len(truth):
            raise ValueError("Incomplete suite")
        c["wrong_public_citations_before"]=a["routes"][route]["wrong_public_citations"]
        c["wrong_public_citations_after"]=b["routes"][route]["wrong_public_citations"]
    return dict(suite=a["suite"],mode=b["mode"],routes=counts,changes=changes,
                model_status=b["model_status"],model_records=b["model_records"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("off",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    report=compare(args.off,args.candidate)
    data=json.dumps(report,ensure_ascii=False,indent=2)
    with args.out.open("x",encoding="utf8") as f:
        f.write(data+"\n")
    print(data)
