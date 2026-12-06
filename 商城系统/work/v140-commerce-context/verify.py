"""Replay natural requests, explicit public product choices and the legacy leaf proof."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
PRIOR=WORK/"v139-catalogue-selection"
spec=importlib.util.spec_from_file_location("v139_audit",PRIOR/"audit.py")
before=importlib.util.module_from_spec(spec)
spec.loader.exec_module(before)
before.base.HERE=HERE
live=before.live
body=before.body
service=before.service
PICK="请选择要查厂商资料的商品。"
NEW="new_public_inquiry"


def fresh_actions(reply):
    return [a for a in reply.get("next_actions",[]) if a.get("kind")==NEW]


def product_actions(reply):
    if not reply.get("facts",{}).get("manufacturer_product_picker"):
        return []
    return [a for a in reply.get("next_actions",[]) if a["kind"]=="reply"]


def run(mode,out):
    out.mkdir(parents=True,exist_ok=False)
    groups=json.loads((WORK/"v133-independent-certified/cases.json").read_bytes())
    fields=before.fields()
    expected={g["id"]+"/"+str(i):case for g in groups for i,case in enumerate(g["pair"])}
    reports=[]
    archives={}
    with service(out) as url:
        for route in live.ROUTES:
            cache={}
            _,person=live.call(url,route,body(route,[PICK]))
            products=product_actions(person)
            if not products:
                raise ValueError("Fresh anonymous picker unavailable")
            if mode=="full":
                receipts=[]
                for p in products:
                    ts=[PICK,p["text"]]
                    code,doc=live.call(url,route,body(route,ts))
                    leaves=before.explore(url,route,ts,before.options(doc),fields,cache)
                    receipts.append(dict(product=p["label"],status=code,leaves=leaves))
                archives[route]=receipts
            for key,case in expected.items():
                turns=case["turns"]
                code,r=live.call(url,route,body(route,turns))
                fresh=fresh_actions(r)
                allowed=before.options(r)
                offered=before.explore(url,route,turns,allowed,fields,cache) if mode=="full" else []
                reset=False
                if fresh:
                    if fresh!=[dict(kind=NEW,label="另开厂商资料，选择商品",text=PICK)]:
                        raise ValueError("Fresh inquiry contains old context")
                    opened,pr=live.call(url,route,body(route,[fresh[0]["text"]]))
                    reset=opened==200 and not list(live.cites(pr)) and product_actions(pr)==products
                reports.append(dict(id=key,route=route,status=code,parts=before.summarize(r,url,cache,fields),
                                    old_option_count=len(allowed),new_entry=bool(fresh),reset_verified=reset,existing_leaves=offered))
    live.write(out/"observations.json",reports)
    if mode=="full":
        live.write(out/"catalogue.json",archives)
    score(out)


def score(out):
    rows=json.loads((out/"observations.json").read_bytes())
    full=(out/"catalogue.json").exists()
    archives=json.loads((out/"catalogue.json").read_bytes()) if full else {}
    groups=json.loads((WORK/"v133-independent-certified/cases.json").read_bytes())
    expected={g["id"]+"/"+str(i):case["asks"] for g in groups for i,case in enumerate(g["pair"])}
    prev={ (r["route"],r["key"]):r for r in map(json.loads,(PRIOR/"final-independent/raw.jsonl").read_bytes().splitlines()) }
    results={}
    needed=[]
    for route in live.ROUTES:
        count=Counter()
        reachable={x["refs"][0] for p in archives.get(route,[]) for x in p["leaves"] if x["verified"]}
        for r in rows:
            if r["route"]!=route:continue
            count["requests"]+=1
            count["http_200"]+=r["status"]==200
            count["new_entry"]+=r["new_entry"]
            count["reset_verified"]+=r["reset_verified"]
            old=prev[route,r["id"]]
            after={x["refs"][0] for x in (r["existing_leaves"] if full else old["leaves"]) if x["verified"]}
            for i,a in enumerate(expected[r["id"]]):
                first=r["parts"][i] if i<len(r["parts"]) else {}
                ref=a.get("ref")
                count["wrong_first_citations"]+=len(set(first.get("refs",()))-{ref})
                if not ref:continue
                count["supportable"]+=1
                direct=first.get("action")=="answer" and first.get("refs")==[ref] and first.get("verified_refs")==[ref]
                known=direct or ref in after
                available=r["reset_verified"] and (ref in reachable or not full)
                count["direct_exact"]+=direct
                count["direct_or_original_guidance"]+=known
                count["further_possible_after_new_selection"]+=not known and available
                count["any_user_selected_path"]+=known or available
                if not known:
                    needed.append(dict(route=route,id=r["id"],index=i,expected=ref,has_picker=r["reset_verified"],new_path_available=available))
        count["distinct_rows_in_explicit_catalogue"]=len(reachable)
        count["catalogue_leaves_checked"]=sum(x["verified"] for p in archives.get(route,[]) for x in p["leaves"])
        count["catalogue_leaf_requests"]=sum(len(p["leaves"]) for p in archives.get(route,[]))
        results[route]=dict(count)
    live.write(out/"score.json",dict(real_catalogue_exhausted=full,routes=results,previously_unreachable=needed))
    print(json.dumps(results),flush=True)


if __name__=="__main__":
    run(sys.argv[1],Path(sys.argv[2]).resolve())
