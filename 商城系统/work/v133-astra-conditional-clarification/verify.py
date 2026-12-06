"""Two genuine endpoints, frozen dialogue inputs, live evidence and old-version checks."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
import json
import os
import subprocess
import sys
HERE=Path(__file__).resolve().parent
SITE=HERE/"shopfaq"
sys.path.insert(0,str(HERE.parent/"v133-astra-native-http"))
from live import ROUTES,call,cites,write,run
import live


@contextmanager
def serve(mode,_output):
    with TemporaryDirectory(dir=HERE) as folder:
        temp=Path(folder)
        args=[sys.executable,"-X","utf8","-B","server.py","--port","0","--commerce-api",
              "--catalogue-profile","native-catalogue-profile.json","--public-scope-certificates",
              "--native-request-study",mode,"--reviewed-family-variants",str(HERE/"identity-contract.json"),
              "--results",str(temp/"r"),"--support-db",str(temp/"support.db"),"--commerce-db",str(temp/"commerce.db"),
              "--commerce-access-db",str(temp/"access.db")]
        with (temp/"stderr").open("w+",encoding="utf8") as errors:
            proc=subprocess.Popen(args,cwd=SITE,stdout=subprocess.PIPE,stderr=errors,encoding="utf8",
                env=dict(os.environ,CUDA_VISIBLE_DEVICES="-1"),creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            try:
                line=proc.stdout.readline()
                if not line.startswith("Local portal http://127.0.0.1:"):
                    errors.seek(0);raise ValueError(errors.read())
                yield line.split()[-1]
            finally:
                proc.terminate();proc.wait(timeout=15)


SONY=["我查 Sony ILCE-6400。"]
CISCO=["我查 Cisco Business 150AX。"]
TOTAL="PUBLIC/sony-ilce-6400-total_sensor_pixels"
EFFECTIVE="PUBLIC/sony-ilce-6400-effective_sensor_pixels"
TEMP="PUBLIC/cisco-cbw150ax-temperature_operating"
DATA=[
 ("confirmed",SONY,"成像像素的有效像素数多少？",[EFFECTIVE]),
 ("scope_only",SONY,"不确定看有效像素还是总像素，成像像素多少？",["?quantity_basis"]),
 ("condition_pair",CISCO,"运行湿度还是停机储运湿度，没确定。湿度多少？",["?power_state"]),
 ("past_scope",CISCO+["湿度我还没确定看运行还是停机储运。"],"湿度多少？",["?power_state"]),
 ("sibling_left",CISCO,"湿度是看运行湿度还是停机储运湿度？运行温度范围多少？",["?power_state",TEMP]),
 ("sibling_right",CISCO,"运行温度范围多少？湿度是看运行湿度还是停机储运湿度？",[TEMP,"?power_state"]),
 ("separate_pixel",SONY,"成像像素的总像素数多少？成像像素要看有效像素还是总像素？",[TOTAL,"?quantity_basis"]),
 ("only_one_alternative",SONY,"我还没决定用哪张照片，成像像素多少？",["-"]),
 ("different_subject",CISCO+["湿度还没确定看运行还是停机储运。"],"我现在这个开机后的实测温度多少？",["-"]),
 ("physical",SONY,"我自己裁掉一半之后这张照片的有效像素数是多少？",["-"]),
 ("wrong_edition",SONY,"1996年修订版记的有效像素数多少？",["-"]),
 ("wrong_unit",CISCO,"运行温度范围多少华氏度？",["-"]),
 ("private",CISCO,"我的订单里发来设备开机测得的湿度多少？",["-"]),
 ("other_party",["同事选了 Sony ILCE-6400。"],"我这台的出厂有效像素数多少？",["-"]),
 ("retraction",SONY+["我撤回刚才那个型号。"],"成像像素的有效像素数多少？",["-"]),
]


def controls(mode,dest):
    data=[]; reads={}
    with serve(mode,dest) as url:
        for name,history,q,expected in DATA:
            ms=[dict(role="user",content=t) for t in [*history,q]]
            for route in ROUTES:
                args=dict(messages=ms) if route==ROUTES[0] else dict(history=ms[:-1],question=q)
                status,body=call(url,route,args)
                items=body.get("parts") or [body]
                result=[]
                for part in items:
                    ids={r["id"] for r in part.get("citations",[])}
                    received=next(iter(ids)) if len(ids)==1 else "MULTIPLE" if ids else (
                        "?"+",".join(part.get("missing",[])) if part.get("action")=="clarify" else "-")
                    result.append(received)
                refs=list(cites(body))
                for record in refs:
                    key=record["id"],record["version"]
                    if key not in reads:
                        def hit(ver):return call(url,"/api/evidence?"+urlencode(dict(id=key[0],version=ver)))
                        code,doc=hit(key[1]);stale,_=hit(key[1]+"-stale")
                        reads[key]=dict(ref=key[0],code=code,stale=stale,section=doc.get("source_section"),
                                        source_sha=(doc.get("source_record") or {}).get("source_sha256"))
                factual={r["id"] for r in refs}
                allowed={v for v in expected if v.startswith("PUBLIC/")}
                decisions=len(expected)==len(result) and all(a==b or a=="-" and b.startswith("?") for a,b in zip(expected,result))
                data.append(dict(case=name,route=route,http=status,result=result,expected=expected,correct=decisions,
                            wrong_citations=sorted(factual-allowed),parts=items))
    write(dest,dict(route_observations=data,readbacks=list(reads.values())))
    print(mode,sum(o["correct"] for o in data),"/",len(data),"wrong",
          sum(bool(o["wrong_citations"]) for o in data),flush=True)


if __name__=="__main__":
    mode,kind,out=sys.argv[1:]
    if kind=="controls":controls(mode,HERE/out)
    elif kind=="originals":live.service=serve;run(mode,HERE/out)
