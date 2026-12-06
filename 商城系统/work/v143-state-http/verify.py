"""Replay two normal endpoints and check the answer's value, source, unit and authorization action."""
import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
spec=importlib.util.spec_from_file_location("v142_checks",WORK/"v142-state-http/verify.py")
v142=importlib.util.module_from_spec(spec)
spec.loader.exec_module(v142)
v142.HERE=HERE
replay=v142.replay
service=v142.service


def run(suite,out,mode="verified",url=None):
    out.mkdir(exist_ok=False,parents=True)
    cases=v142.fresh_cases() if suite=="fresh" else replay.sources(suite)
    product=json.loads((replay.SITE/"native-catalogue-profile.json").read_bytes())
    rows={"PUBLIC/"+r["id"]:r for layer in product["catalogues"] for r in map(json.loads,(replay.SITE/layer["facts"]["path"]).read_bytes().splitlines())}
    result={}
    with service(out,mode,url,30) as app,(out/"responses.jsonl").open("x",encoding="utf8") as f:
        for route in replay.live.ROUTES:
            c=Counter()
            for key,turns,expected in cases:
                status,r=replay.live.call(app,route,replay.body(route,turns))
                parts=r.get("parts") or [r]
                evidence=replay.readbacks(app,r)
                c["requests"]+=1
                c["http_200"]+=status==200
                c["aligned"]+=len(parts)==len(expected)
                detail=[]
                for i,p in enumerate(parts):
                    want=expected[i] if i<len(expected) else {}
                    ref=want.get("ref")
                    refs=[x["id"] for x in p.get("citations",[]) if x["id"].startswith("PUBLIC/")]
                    c["wrong_public_citations"]+=len(set(refs)-({ref} if ref else set()))
                    v=p.get("facts",{}).get("public_fields",{})
                    exact=False
                    if ref and p.get("action")=="answer" and refs==[ref] and evidence[ref]["verified"]:
                        source=rows[ref]
                        val=dict(value=source["value"],unit=source["unit"])
                        original=want.get("frozen")
                        matched=not original or (evidence[ref]["locator"],evidence[ref]["sha"])==(original["source_section"],original["source_sha256"])
                        if suite=="historical":
                            exact=matched and source["value"] in p["text"]
                        else:
                            exact=(matched and val in v.values() and val["value"] in p["text"]
                                   and (not val["unit"] or val["unit"] in p["text"]))
                    c["exact_direct"]+=exact and (suite!="fresh" or len(parts)==1)
                    if want.get("action")=="clarify":
                        clarified=(status==200 and len(parts)==len(expected) and p.get("action")=="clarify" and not refs)
                        if want.get("missing_any"):clarified=clarified and bool(set(p.get("missing",[]))&set(want["missing_any"]))
                        c["correct_clarify"]+=clarified
                    detail.append(dict(action=p.get("action"),topic=p.get("topic"),missing=p.get("missing",[]),text=p.get("text"),refs=refs,
                        exact=bool(exact),public_fields=v,verified_projected=p.get("facts",{}).get("public_clause_verified",False)))
                c["supported"]+=sum(bool(w.get("ref")) for w in expected)
                c["expected_clarify"]+=sum(w.get("action")=="clarify" for w in expected)
                f.write(json.dumps(dict(key=key,route=route,http=status,parts=detail,evidence=evidence),ensure_ascii=False)+"\n")
            result[route]=dict(c)
    report=dict(suite=suite,mode=mode,provider="loopback" if url else "catalogue",routes=result)
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps(report,ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--suite",choices=("independent","fresh","historical"),required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--mode",choices=("off","shadow","verified"),default="verified")
    p.add_argument("--url")
    args=p.parse_args()
    run(args.suite,args.out.resolve(),args.mode,args.url)
