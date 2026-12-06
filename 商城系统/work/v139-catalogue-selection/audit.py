"""Replay public requests and every offered navigation path without label-driven selection."""
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from urllib.parse import urlencode

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
PRIOR=WORK/"v138-grounded-generalization"
spec=importlib.util.spec_from_file_location("v138_verify",PRIOR/"verify.py")
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
live=base.live
site=base.suite.previous.SITE
base.HERE=HERE
service=base.service
body=base.body
PREFIX="选择厂商资料〔"


def fields():
    profile=json.loads((site/"native-catalogue-profile.json").read_bytes())
    rows={}
    for layer in profile["catalogues"]:
        if not layer.get("contracts") or not layer.get("inventory"):
            continue
        records=json.loads((site/layer["records"]["path"]).read_bytes())["documents"]
        for r in map(json.loads,(site/layer["facts"]["path"]).read_bytes().splitlines()):
            r["sha"]=records[r["source_record"]]["source_sha256"]
            rows["PUBLIC/"+r["id"]]=r
    return rows


def options(reply):
    return [a for a in reply.get("next_actions",[]) if a.get("kind")=="reply" and a["text"].startswith(PREFIX)]


def summarize(reply, url=None, cache=None, rows=None):
    result=[]
    for p in reply.get("parts") or [reply]:
        checked=[]
        for c in p.get("citations",[]):
            ref=c["id"]
            if url and ref in rows:
                if ref not in cache:
                    ok,e=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=c["version"])))
                    stale,_=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=c["version"]+"-stale")))
                    cache[ref]=dict(ok=ok,stale=stale,locator=e.get("source_section"),sha=e.get("source_record",{}).get("source_sha256"))
                r=rows[ref]
                if cache[ref]==dict(ok=200,stale=404,locator=r["source_section"],sha=r["sha"]):
                    checked.append(ref)
        result.append({"action":p.get("action"),"refs":[c["id"] for c in p.get("citations",[])],"verified_refs":checked,
                      "text":p.get("text"),"sku":p.get("facts",{}).get("public_product_id")})
    return result


def explore(url,route,turns,buttons,rows,cache,depth=0):
    if depth>3:
        raise ValueError("Navigation cycle")
    leaves=[]
    for action in buttons:
        new_turns=[*turns,action["text"]]
        code,reply=live.call(url,route,body(route,new_turns))
        ids={c["id"]:c for c in live.cites(reply)}
        more=options(reply)
        if more:
            assert code==200 and not ids
            leaves.extend(explore(url,route,new_turns,more,rows,cache,depth+1))
            continue
        check={}
        semantic=False
        sealed=reply.get("facts",{}).get("selected_manufacturer_entry") or {}
        if len(ids)==1:
            ref,c=next(iter(ids.items()))
            if ref not in cache:
                ok,e=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=c["version"])))
                stale,_=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=c["version"]+"-stale")))
                cache[ref]=dict(ok=ok,stale=stale,locator=e.get("source_section"),sha=e.get("source_record",{}).get("source_sha256"))
            check=cache[ref]
            r=rows.get(ref)
            semantic=bool(r and r["label"] in action["label"] and r["source_section"] in action["label"] and r["source_record"] in action["label"]
                and sealed.get("explicit_selection") and sealed.get("ref")==ref and c.get("source_section")==r["source_section"]
                and check==dict(ok=200,stale=404,locator=r["source_section"],sha=r["sha"])
                and reply.get("facts",{}).get("public_fields",{}).get(r["field"])=={"value":r["value"],"unit":r["unit"]}
                and r["value"] in reply.get("text",""))
        leaves.append(dict(label=action["label"],status=code,refs=list(ids),depth=depth+1,verified=semantic,readback=check))
    return leaves


def crawl(mode,out):
    out.mkdir(parents=True,exist_ok=False)
    rows=fields()
    if mode=="all":
        products={r["product_id"]:r["product_name"] for r in rows.values()}
        cases=[(s,["请浏览「"+name+"」的厂商资料目录。"]) for s,name in sorted(products.items())]
    elif mode=="independent":
        installed=WORK/"v133-independent-certified"
        pair_blob=(installed/"cases.json").read_bytes()
        if hashlib.sha256(pair_blob).hexdigest()!=json.loads((installed/"freeze.json").read_bytes())["cases_sha256"]:
            raise ValueError("Fixture differs from its freeze")
        cases=[(group["id"]+"/"+str(i),c["turns"]) for group in json.loads(pair_blob) for i,c in enumerate(group["pair"])]
    else:
        raise ValueError("Expected all or independent")
    with service(out) as url,(out/"raw.jsonl").open("x",encoding="utf8") as stream:
        for route in live.ROUTES:
            cache={}
            for key,turns in cases:
                code,reply=live.call(url,route,body(route,turns))
                buttons=options(reply)
                reached=explore(url,route,turns,buttons,rows,cache)
                stream.write(json.dumps(dict(key=key,route=route,status=code,first=summarize(reply,url,cache,rows),
                                  buttons=[a["label"] for a in buttons],leaves=reached),ensure_ascii=False)+"\n")
                stream.flush()
    score(mode,out)


def score(mode,out):
    results=list(map(json.loads,(out/"raw.jsonl").read_bytes().splitlines()))
    expected={}
    if mode=="independent":
        groups=json.loads((WORK/"v133-independent-certified/cases.json").read_bytes())
        expected={g["id"]+"/"+str(i):c["asks"] for g in groups for i,c in enumerate(g["pair"])}
    final={}
    for route in live.ROUTES:
        stats=Counter()
        all_refs=set()
        for row in results:
            if row["route"]!=route:continue
            stats["first_requests"]+=1
            stats["status_200"]+=row["status"]==200
            stats["with_options"]+=bool(row["buttons"])
            found=set()
            for l in row["leaves"]:
                stats["followups_terminal"]+=1
                stats["followups_verified"]+=l["verified"]
                if l["verified"]:
                    found.add(l["refs"][0])
            all_refs.update(found)
            if mode=="independent":
                asks=expected[row["key"]]
                for i,a in enumerate(asks):
                    target=a.get("ref")
                    first=row["first"][i] if i<len(row["first"]) else {}
                    if target:
                        direct=first.get("action")=="answer" and first.get("refs")==[target] and first.get("verified_refs")==[target]
                        stats["expected_supported"]+=1
                        stats["first_exact_cited"]+=direct
                        stats["expected_available_after_selection"]+=target in found
                        stats["either_first_or_matching_selection"]+=direct or target in found
                        stats["missing_direct_reachable_after_selection"]+=not direct and target in found
                    stats["first_wrong_citations"]+=len(set(first.get("refs",[]))-{target})
        final[route]=dict(stats,distinct_verified_refs=len(all_refs))
    live.write(out/"score.json",dict(host="v139",mode=mode,routes=final))
    print(json.dumps(final),flush=True)


if __name__=="__main__":
    crawl(sys.argv[1],Path(sys.argv[2]).resolve())
