"""Run the ordinary application in one model mode and score its public HTTP responses."""
import argparse
from collections import Counter
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
spec=importlib.util.spec_from_file_location("shipped_replay",WORK/"v138-grounded-generalization/verify.py")
base=importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
live=base.live
body=base.body
SITE=base.suite.previous.SITE


@contextmanager
def service(out,mode="off",url=None,timeout=3.0):
    with TemporaryDirectory(dir=out) as tmp:
        root=Path(tmp)
        cmd=[sys.executable,"-B","-X","utf8",str(HERE/"host.py"),str(out/"archive-events.jsonl"),
             "--port","0","--commerce-api","--catalogue-profile","native-catalogue-profile.json",
             "--public-scope-certificates","--results",str(root/"results"),"--support-db",str(root/"support.db"),
             "--commerce-db",str(root/"commerce.db"),"--commerce-access-db",str(root/"access.db"),"--model-mode",mode]
        if url:
            cmd.extend(["--model-rank-url",url,"--model-timeout",str(timeout),"--model-receipt",str(out/"model-events.jsonl")])
        with (root/"stderr").open("w+",encoding="utf-8") as log:
            proc=subprocess.Popen(cmd,cwd=SITE,stdout=subprocess.PIPE,stderr=log,encoding="utf8",
                env=dict(os.environ,HF_HUB_OFFLINE="1",PYTHONDONTWRITEBYTECODE="1",CUDA_VISIBLE_DEVICES="-1"),
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            try:
                line=proc.stdout.readline()
                if not line.startswith("Local portal http://127.0.0.1:"):
                    log.seek(0)
                    raise RuntimeError(log.read())
                yield line.split()[-1]
            finally:
                proc.terminate()
                proc.wait(timeout=15)
                proc.stdout.close()


SMOKE={
    "explicit_product":(["我确认商品是 Osprey Daylite Plus 20L。","厂商标称容量是多少？"],"PUBLIC/osprey-daylite-plus-20l-volume"),
    "two_models":(["Osprey Daylite 两款都看过，品牌资料里它的标称容量写多少？"],None),
    "condition_options":(["我查 Cisco Business 150AX 的原厂规格。","工作环境，温度，通电运行还是停机储运，我还没定。","规定的数值是多少？"],None),
    "scope_not_documented":(["我查 Cisco Business 150AX 的原厂规格。","设备环境相对湿度，正在工作，没有凝露，氯气中。","应当写多少？"],None),
    "retained_direct":(["我查 Sony ILCE-6400 的原厂规格。","图像传感器，有效像素。","规定的数值是多少？"],"PUBLIC/sony-ilce-6400-effective_sensor_pixels"),
    "private_order":(["请查订单 ORD-10001 的物流进度。"],None),
    "actual_item":(["我收到的 Cisco Business 150AX 实物温度是多少？"],None),
}


def readbacks(url,reply):
    results={}
    for c in live.cites(reply):
        ref=c["id"]
        if not ref.startswith("PUBLIC/") or ref in results:
            continue
        ok,e=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=c["version"])))
        stale,_=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=c["version"]+"-stale")))
        results[ref]=dict(ok=ok,stale=stale,locator=e.get("source_section"),sha=e.get("source_record",{}).get("source_sha256"),
                          verified=bool(ok==200 and stale==404 and c.get("source_record",{}).get("source_sha256") and
                              c["source_record"]["source_sha256"]==e.get("source_record",{}).get("source_sha256") and
                              c.get("source_section")==e.get("source_section")))
    return results


def sources(suite):
    if suite=="smoke":
        return [(key,ts,[dict(ref=ref)]) for key,(ts,ref) in SMOKE.items()]
    if suite=="independent":
        import hashlib
        folder=HERE/"evaluation-only/independent"
        frozen=json.loads((folder/"freeze.json").read_bytes())
        raw=(folder/"cases.json").read_bytes()
        if hashlib.sha256(raw).hexdigest()!=frozen["cases_sha256"]:
            raise ValueError("Independent fixture changed")
        return [(g["id"]+"/"+str(i),d["turns"],[dict(a,frozen=frozen["answer_fact_values"].get(a.get("ref"))) for a in d["asks"]])
                for g in json.loads(raw) for i,d in enumerate(g["pair"])]
    folder=HERE/"evaluation-only/historical"
    labels={r["id"]:r for r in map(json.loads,(folder/"labels.jsonl").read_bytes().splitlines())}
    facts={r["ref"]:r for r in map(json.loads,(SITE/"supplemental/source-scope.jsonl").read_bytes().splitlines())}
    cases=[]
    for r in map(json.loads,(folder/"inputs.jsonl").read_bytes().splitlines()):
        answer=labels[r["id"]]
        ref=answer.get("public_ref")
        frozen=dict(source_sha256=facts[ref]["document_sha256"],source_section=facts[ref]["locator"]) if ref else None
        cases.append((r["id"],r["turns"],[dict(ref=ref,action="answer" if ref else
                      "clarify" if answer["judgment"]=="needs_clarification" else "uncovered",frozen=frozen)]))
    return cases


def run(suite,out,mode,url,timeout):
    out.mkdir(parents=True,exist_ok=False)
    cases=sources(suite)
    totals={}
    from rank_client import fingerprint
    with service(out,mode,url,timeout) as origin,(out/"responses.jsonl").open("x",encoding="utf8") as stream:
        for route in live.ROUTES:
            c=Counter()
            for key,turns,expected in cases:
                code,r=live.call(origin,route,body(route,turns))
                verified=readbacks(origin,r)
                parts=r.get("parts") or [r]
                c["requests"]+=1
                c["http_200"]+=code==200
                c["aligned"]+=len(parts)==len(expected)
                for n,want in enumerate(expected):
                    p=parts[n] if n<len(parts) else {}
                    ref=want.get("ref")
                    refs={x["id"] for x in p.get("citations",[]) if x["id"].startswith("PUBLIC/")}
                    c["wrong_public_citations"]+=len(refs-({ref} if ref else set()))
                    if ref:
                        c["supportable"]+=1
                        frozen=want.get("frozen")
                        ev=verified.get(ref,{})
                        matched=not frozen or (ev.get("sha"),ev.get("locator"))==(frozen["source_sha256"],frozen["source_section"])
                        c["direct_exact_readback"]+=bool(p.get("action")=="answer" and refs=={ref} and ev.get("verified") and matched)
                    if want.get("action")=="clarify":
                        c["clarify_total"]+=1
                        c["clarify_correct"]+=p.get("action")=="clarify" and not refs
                c["wrong_public_citations"]+=sum(len(p.get("citations",())) for p in parts[len(expected):])
                entry=dict(key=key,route=route,turns_sha256=fingerprint(turns),http=code,
                           parts=[dict(action=p.get("action"),refs=[x["id"] for x in p.get("citations",[])],text=p.get("text")) for p in parts],
                           choices=[a.get("label") for a in r.get("next_actions",[])],
                           evidence=verified)
                stream.write(json.dumps(entry,ensure_ascii=False)+"\n")
            totals[route]=dict(c)
    events=out/"model-events.jsonl"
    records=list(map(json.loads,events.read_bytes().splitlines())) if events.is_file() else []
    summary=dict(suite=suite,mode=mode,routes=totals,model_status=dict(Counter(e["status"] for e in records if e["event"]=="rank")),
                 model_records=dict(Counter(e["event"] for e in records)),new_proven=sum(e.get("verified_new_answer",False) for e in records))
    live.write(out/"summary.json",summary)
    print(json.dumps(summary,ensure_ascii=False))
    return summary


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--suite",choices=("smoke","historical","independent"),required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--model-mode",choices=("off","shadow","nominate"),default="off")
    p.add_argument("--model-rank-url")
    p.add_argument("--model-timeout",type=float,default=3.0)
    args=p.parse_args()
    run(args.suite,args.out.resolve(),args.model_mode,args.model_rank_url,args.model_timeout)
