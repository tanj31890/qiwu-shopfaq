"""Send only original questions. The scoring process is separate from the service."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import argparse
from collections import Counter
import json
import os
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parent;SITE=ROOT/"shopfaq"
WORK=ROOT.parent
SOURCE=WORK/"v133-astra-source-conditioned-data"
ROUTES=("/api/chat","/api/commerce/knowledge")


def write(path,obj):
    with path.open("x",encoding="utf8",newline="\n") as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write("\n")


def call(url,path,body=None):
    req=Request(url+path,data=None if body is None else json.dumps(body,ensure_ascii=False).encode(),
                headers={"Content-Type":"application/json"})
    try:
        with urlopen(req,timeout=350) as resp:return resp.status,json.load(resp)
    except HTTPError as e:return e.code,json.load(e)


@contextmanager
def service(mode,output):
    with TemporaryDirectory(dir=ROOT) as d:
        t=Path(d);log=(t/"stderr").open("w+",encoding="utf8")
        cmd=[sys.executable,"-X","utf8","-B",str(ROOT/"observed_server.py"),"--port","0","--commerce-api",
             "--catalogue-profile","native-catalogue-profile.json","--public-scope-certificates",
             "--results",str(t/"results"),"--support-db",str(t/"support.db"),"--commerce-db",str(t/"commerce.db"),
             "--commerce-access-db",str(t/"access.db")]
        if mode!="original":cmd.extend(["--native-request-study","reviewed-ceiling" if mode=="operator" else mode])
        proc=subprocess.Popen(cmd,cwd=SITE,stdout=subprocess.PIPE,stderr=log,encoding="utf8",
            env=dict(os.environ,SHOPFAQ_STUDY_COUNTS=str(output/"counters.jsonl"),PYTHONDONTWRITEBYTECODE="1",
                     HF_HUB_OFFLINE="1",CUDA_VISIBLE_DEVICES="-1",SHOPFAQ_OPERATOR_CEILING=str(int(mode=="operator"))),
                     creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            line=proc.stdout.readline()
            if not line.startswith("Local portal http://127.0.0.1:"):log.seek(0);raise ValueError(log.read())
            yield line.split()[-1]
        finally:
            proc.terminate();proc.wait(timeout=15);log.close()


def cites(value):
    if isinstance(value,dict):
        yield from (r for r in value.get("citations",[]) if isinstance(r,dict))
        for x in value.values():yield from cites(x)
    elif isinstance(value,list):
        for x in value:yield from cites(x)


def run(mode,dest):
    dest.mkdir(exist_ok=False,parents=True)
    inputs=[json.loads(s) for s in (SOURCE/"inputs.jsonl").read_bytes().splitlines()]
    observations=[];readbacks=[]
    with service(mode,dest) as url:
        def send(row):
            msgs=[dict(role="user",content=t) for t in row["turns"]]
            states=[]
            for route in ROUTES:
                body={"messages":msgs} if route==ROUTES[0] else {"history":msgs[:-1],"question":msgs[-1]["content"]}
                start=time.monotonic();code,out=call(url,route,body)
                states.append(dict(id=row["id"],route=route,status=code,reply=out,
                    elapsed=round(time.monotonic()-start,3),
                    request_sha256=sha256(json.dumps(body,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()))
            return states
        with ThreadPoolExecutor(max_workers=6) as pool:
            for result in pool.map(send,inputs):observations.extend(result)
        pairs={ (c["id"],c["version"]) for o in observations for c in cites(o["reply"]) }
        for ref,ver in sorted(pairs):
            http,active=call(url,"/api/evidence?"+urlencode(dict(id=ref,version=ver)))
            stale,_=call(url,"/api/evidence?"+urlencode(dict(id=ref,version=ver+"-stale")))
            readbacks.append(dict(ref=ref,version=ver,http=http,active=active,stale=stale))
    raw=dict(mode=mode,observations=observations,readbacks=readbacks)
    write(dest/"raw.json",raw)
    events=dest/"counters.jsonl"
    counts=Counter(json.loads(line) for line in events.read_bytes().splitlines()) if events.exists() else {}
    write(dest/"counters.json",counts)
    print(mode,dict(Counter(o["status"] for o in observations)),counts,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode");p.add_argument("output",type=Path)
    a=p.parse_args();run(a.mode,a.output.resolve())
