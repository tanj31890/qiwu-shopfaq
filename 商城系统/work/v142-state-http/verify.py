"""Replay unmodified v141 public HTTP conversations against the state-enabled host."""
import argparse
from collections import Counter
from contextlib import contextmanager,redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE=Path(__file__).resolve().parent
WORK=HERE.parent
sys.path.insert(0,str(WORK/"v141-model-http"))
import replay


@contextmanager
def service(out,mode,url,timeout):
    with TemporaryDirectory(dir=out) as tmp:
        root=Path(tmp)
        cmd=[sys.executable,"-B","-X","utf8",str(HERE/"host.py"),str(out/"archive-events.jsonl"),"--port","0","--commerce-api",
             "--catalogue-profile","native-catalogue-profile.json","--public-scope-certificates","--results",str(root/"results"),
             "--support-db",str(root/"support.db"),"--commerce-db",str(root/"commerce.db"),"--commerce-access-db",str(root/"access.db"),
             "--state-mode",mode]
        if mode!="off":
            cmd+=["--state-provider","loopback" if url else "catalogue","--state-timeout",str(timeout),"--state-receipt",str(out/"states.jsonl")]
        if url:cmd+=["--state-url",url]
        with (root/"log").open("w+",encoding="utf8") as log:
            proc=subprocess.Popen(cmd,cwd=replay.SITE,stdout=subprocess.PIPE,stderr=log,encoding="utf8",
                 creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1"))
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


def fresh_cases():
    root=WORK/"v141-data/new-independent"
    frozen=json.loads((root/"freeze.json").read_bytes())
    raw=(root/"cases.json").read_bytes()
    if sha256(raw).hexdigest()!=frozen["cases_sha256"]:raise ValueError("Fresh panel changed")
    return [(r["id"]+"/"+str(i),case["turns"],case["asks"]) for r in json.loads(raw) for i,case in enumerate(r["pair"])]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--suite",choices=("smoke","historical","independent","fresh"),required=True)
    p.add_argument("--mode",choices=("off","shadow","verified"),default="off")
    p.add_argument("--url")
    p.add_argument("--timeout",type=float,default=3)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    replay.service=service
    if args.suite=="fresh":replay.sources=lambda s:fresh_cases()
    out=args.out.resolve()
    with redirect_stdout(io.StringIO()):
        result=replay.run(args.suite,out,args.mode,args.url,args.timeout)
    for k in ("new_proven","model_status","model_records"):result.pop(k,None)
    events=out/"states.jsonl"
    rows=list(map(json.loads,events.read_bytes().splitlines())) if events.is_file() else []
    result["state_calls"]=len(rows)
    result["provider"]="loopback" if args.url else "catalogue" if args.mode!="off" else "off"
    result["states_by_status"]=Counter(r["status"] for r in rows)
    result["verified_changes"]=sum(r["applied"] for r in rows)
    result["shadow_verified"]=sum(r["verified"] and not r["applied"] for r in rows)
    if args.suite=="fresh":
        cases={key:expected[0] for key,_,expected in fresh_cases()}
        observations=list(map(json.loads,(out/"responses.jsonl").read_bytes().splitlines()))
        for route,counts in result["routes"].items():
            by_id={r["key"]:r for r in observations if r["route"]==route}
            good={}
            for key,e in cases.items():
                r=by_id[key]
                only=r["parts"][0] if len(r["parts"])==1 else {}
                ref=e.get("ref")
                good[key]=bool(r["http"]==200 and (only.get("action")=="answer" and only.get("refs")==[ref]
                             and r["evidence"].get(ref,{}).get("verified") if ref else only.get("action")=="clarify" and not only.get("refs")))
            counts["direct_exact_readback"]=sum(good[k] for k,e in cases.items() if e.get("ref"))
            counts["clarify_correct"]=sum(good[k] for k,e in cases.items() if not e.get("ref"))
            counts["perfect_pairs"]=sum(good[k] and good[k[:-1]+"1"] for k in good if k.endswith("/0"))
    (out/"summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(json.dumps(result,ensure_ascii=False))
