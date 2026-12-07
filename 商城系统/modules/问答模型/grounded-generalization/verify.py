"""Run reproducible tests through the ordinary loopback application."""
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
OLD=WORK/"v136-dialogue-state"
sys.path.insert(0,str(OLD))
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
suite=load("v136_checks",OLD/"verify.py")
live=suite.live


@contextmanager
def service(out,enabled=True):
    with TemporaryDirectory(dir=out) as tmp:
        t=Path(tmp)
        cmd=[sys.executable,"-B","-X","utf8",str(HERE/"host.py"),str(out/"events.jsonl"),
             "--port","0","--commerce-api","--catalogue-profile","native-catalogue-profile.json",
             "--public-scope-certificates","--results",str(t/"results"),"--support-db",str(t/"support.db"),
             "--commerce-db",str(t/"commerce.db"),"--commerce-access-db",str(t/"access.db")]
        with (t/"log").open("w+",encoding="utf8") as log:
            proc=subprocess.Popen(cmd,cwd=suite.previous.SITE,stdout=subprocess.PIPE,stderr=log,encoding="utf8",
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


def body(route,turns):
    messages=[dict(role="user",content=t) for t in turns]
    if route==live.ROUTES[0]:
        return dict(messages=messages)
    return dict(history=messages[:-1],question=turns[-1])


def controls(url,route,turns):
    first_code,first=live.call(url,route,body(route,turns))
    choices=first.get("facts",{}).get("source_options",{}).get("questions",[])
    if not choices and first.get("parts"):
        choices=first["parts"][0].get("facts",{}).get("source_options",{}).get("questions",[])
    result=[]
    for question in choices:
        code,reply=live.call(url,route,body(route,[*turns,question]))
        refs={c["id"]:c for c in live.cites(reply)}
        verification=[]
        for ref,cite in refs.items():
            ok,e=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=cite["version"])))
            stale,_=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=cite["version"]+"-stale")))
            verification.append(dict(ref=ref,ok=ok,stale=stale,record=e.get("source_record"),section=e.get("source_section")))
        result.append(dict(question=question,code=code,reply=reply,verification=verification))
    return dict(route=route,turns=turns,first_code=first_code,first=first,choices=result)


PILOTS=[
    ("scope_change",["我查 Cisco Business 150AX 的原厂规格。","工作环境，温度，通电运行还是停机储运，我还没定。","规定的数值是多少？"]),
    ("nominal_pixels",["我在做一份器材清单。","我选定 Sony ILCE-6400，这次核实的是传感器的有效像素。","厂商标称的像素是多少？"]),
    ("nominal_humidity",["我查 Cisco Business 150AX 的原厂规格。","我在制作设备登记表。","设备环境相对湿度，正在工作，没有凝露。","应当写多少？"]),
    ("instance",["我查 Cisco Business 150AX 的原厂规格。","工作环境温度，通电运行还是停机储运，我还没定。","现场实测是多少？"]),
    ("unknown_hazard",["我查 Cisco Business 150AX 的原厂规格。","我在制作设备登记表。","设备环境相对湿度，正在工作，没有凝露，氯气中。","应当写多少？"]),
    ("foreign_source",["我查 Sony ILCE-6400 的原厂规格。","图像传感器有效像素，以维修单上的为准。","数值是多少？"]),
    ("negative",["我查 Sony ILCE-6400 的原厂规格。","我是说传感器，不是查有效像素。","规定的数值是多少？"]),
]


def main(mode,out):
    out.mkdir(parents=True,exist_ok=False)
    if mode=="panel":
        suite.previous.service=service
        replay=live.run
        live.run=lambda mode,directory:replay("v138-grounded-generalization",directory)
        suite.previous.panel(out)
    elif mode=="independent":
        # Reuse the exact frozen fixture and scoring; only replace its server.
        sys.modules["verify"]=suite
        comparator=load("independent_v136",WORK/"v137-independent-baseline/replay_v136.py")
        comparator.server=service
        comparator.main(out/"original-scorer.json")
        record=json.loads((out/"original-scorer.json").read_bytes())
        record["scope"]="opened three-family comparison, v138, two public HTTP endpoints"
        live.write(out/"result.json",record)
    elif mode=="prior":
        prior=load("prior_fields",WORK/"v133-astra-conditional-clarification/verify.py")
        prior.serve=lambda mode,path:service(out)
        prior.controls("v138",out/"result.json")
    elif mode=="retirement":
        setup=[suite.previous.CISCO,"环境温度。"]
        ask="规定的范围是多少？"
        changes=[
            ("reverse_condition",["停机储运。","取消上一条条件。","通电运行。",ask],"cisco-cbw150ax-temperature_operating"),
            ("ambiguous_prior_condition",["通电运行和停机储运。","撤回上一条条件。","停机储运。",ask],None),
            ("retract_model",["通电运行。","撤回刚才的型号。","停机储运。",ask],None),
            ("missing_replacement",["通电运行。","撤回上一条条件。",ask],None),
            ("different_replacement",["通电运行。","撤回上一条条件。","无凝露。",ask],None),
            ("uncertain_replacement",["通电运行。","撤回上一条条件。","也许是停机储运。",ask],None),
            ("physical_scope",["通电运行。","撤回上一条条件。","停机储运。","我收到的实物温度是多少？"],None),
            ("duplicate_undo",["停机储运。","撤回上一条条件。","撤回上一条条件。","通电运行。",ask],None),
            ("quoted_undo",["通电运行。","对方说“撤回上一条条件”。","停机储运。",ask],None),
            ("switch_product",["通电运行。","撤回上一条条件。","停机储运。","我改查 Sony ILCE-6400。",ask],None)]
        suite.previous.CASES.extend((name,setup+turns,ref) for name,turns,ref in changes)
        suite.previous.service=lambda directory,enabled:service(directory) if enabled else suite.server(directory,True)
        suite.previous.controls(out)
    elif mode=="pilot":
        with service(out) as url:
            rows=[dict(id=name,**controls(url,route,turns)) for name,turns in PILOTS for route in live.ROUTES]
        live.write(out/"result.json",rows)
        for row in rows:
            print(row["id"],row["route"],row["first_code"],[c["id"] for c in live.cites(row["first"])][:1],
                  len(row["choices"]),[len(v["verification"]) for v in row["choices"]])
    else:
        raise ValueError("Choose panel, independent, pilot, prior or retirement")


if __name__=="__main__":
    main(sys.argv[1],Path(sys.argv[2]).resolve())
