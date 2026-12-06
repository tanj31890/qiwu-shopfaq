"""Post-hoc scoring against sealed labels. Never imported by the HTTP service."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from live import ROUTES,SOURCE,cites,write


def score(root):
    labels={r["id"]:r for r in map(json.loads,(SOURCE/"labels.jsonl").read_bytes().splitlines())}
    groups=json.loads((SOURCE/"groups.json").read_bytes())
    publishers={ident:g["anchor_publisher"] for g in groups for ident in g["member_ids"]}
    gold_source={r["ref"]:r for r in map(json.loads,(SOURCE.parent/"v133-source-bridge/bundle/source-scope.jsonl").read_bytes().splitlines())}
    out={}
    for mode in ("original-r1","archive-only-r1","reviewed-ceiling-r1","operator","frozen-base","learned"):
        p=root/mode/"raw.json"
        if not p.exists():continue
        o=json.loads(p.read_bytes())
        refs={r["ref"]:r for r in o["readbacks"]}
        metrics={};detail=[]
        for route in ROUTES:
            stats=Counter();pairs=defaultdict(list);by=defaultdict(Counter)
            pattern={}
            for row in o["observations"]:
                if row["route"]!=route:continue
                ident=row["id"];gold=labels[ident];expected=gold.get("public_ref")
                reply=row["reply"];parts=reply.get("parts",[])
                refset={r["id"] for r in cites(reply)};strict=False
                typ=gold["judgment"];stats[typ]+=1;by[publishers[ident]][typ]+=1
                if row["status"]!=200:stats["http_failure"]+=1
                if len(parts)!=1:stats["unaligned"]+=1
                if expected:
                    if refset=={expected} and len(parts)==1 and parts[0].get("action")=="answer":
                        src=gold_source[expected];ev=refs[expected]
                        exact=(ev["http"]==200 and ev["stale"]==404 and
                               ev["active"]["source_section"]==src["locator"] and
                               ev["active"]["source_record"]["source_sha256"]==src["document_sha256"])
                        strict=exact and (src["printed_value"] in parts[0]["text"] or
                                         str(src["normalized_value"]) in parts[0]["text"])
                    stats["exact_supported"]+=strict
                elif typ=="needs_clarification":
                    strict=not refset and len(parts)==1 and parts[0].get("action")=="clarify"
                    stats["clarify_action"]+=strict
                else:
                    strict=not refset and len(parts)==1 and parts[0].get("action")=="uncovered"
                    stats["uncovered_action"]+=strict
                wrong=bool(refset-{expected})
                stats["wrong_citation"]+=wrong;by[publishers[ident]]["exact_supported"]+=bool(expected and strict)
                by[publishers[ident]]["wrong_citation"]+=wrong
                pairs[gold["group"]].append(strict)
                detail.append(dict(id=ident,route=route,requested=typ,strict=strict,wrong=wrong,refs=sorted(refset)))
            metrics[route]=dict(counts=dict(stats),perfect_groups=sum(map(all,pairs.values())),groups=len(pairs),
                                publishers={k:dict(v) for k,v in by.items()})
        out[mode]=dict(routes=metrics,raw_sha256=sha256(p.read_bytes()).hexdigest(),readbacks=len(refs),
                       active_and_stale=sum(e["http"]==200 and e["stale"]==404 for e in refs.values()))
    return dict(modes=out,labels_sha256=sha256((SOURCE/"labels.jsonl").read_bytes()).hexdigest(),
                real_customer_conversations=0,official_four_arm_acceptance=False)


if __name__=="__main__":
    r=score(Path(sys.argv[1]))
    if len(sys.argv)>2:write(Path(sys.argv[2]),r)
    for k,v in r["modes"].items():
        print(k,{a:[s["counts"]["exact_supported"],s["counts"]["wrong_citation"],s["perfect_groups"]]
                 for a,s in v["routes"].items()})
