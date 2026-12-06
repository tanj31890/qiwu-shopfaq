"""Replay public requests, read back all citations, and compare every no-proof result."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from serve import HERE, WORK, SITE

BASE=WORK/"v133-astra-native-http"
sys.path.insert(0,str(BASE))
import live
import score


@contextmanager
def service(out,enabled):
    with TemporaryDirectory(dir=out) as tmp:
        t=Path(tmp)
        site=SITE if enabled else BASE/"shopfaq"
        cmd=[sys.executable,"-B","-X","utf8"]
        if enabled:cmd.extend([str(HERE/"serve.py"),str(out/"stages.jsonl")])
        else:cmd.append(str(site/"server.py"))
        cmd.extend(["--port","0","--commerce-api","--catalogue-profile","native-catalogue-profile.json",
                    "--public-scope-certificates","--results",str(t/"results"),"--support-db",str(t/"support.db"),
                    "--commerce-db",str(t/"commerce.db"),"--commerce-access-db",str(t/"access.db")])
        with (t/"log").open("w+",encoding="utf8") as log:
            proc=subprocess.Popen(cmd,cwd=site,stdout=subprocess.PIPE,stderr=log,encoding="utf8",
                env=dict(os.environ,HF_HUB_OFFLINE="1",CUDA_VISIBLE_DEVICES="-1",PYTHONDONTWRITEBYTECODE="1"),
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


CISCO="我查 Cisco Business 150AX 的原厂规格。"
SONY="我查 Sony ILCE-6400 的原厂规格。"
CHAIR="我查 Steelcase Series 1 带扶手办公椅的规格指南。"
CASES=[
    ("environment_temperature",[CISCO,"环境温度，通电运行。","规定的范围是多少？"],"cisco-cbw150ax-temperature_operating"),
    ("environment_humidity",[CISCO,"环境相对湿度，通电运行，无凝露。","规定的范围是多少？"],"cisco-cbw150ax-humidity_operating"),
    ("temperature_in_chinese",[CISCO,"环境，开机，四十摄氏度。","最大海拔是多少？"],"cisco-cbw150ax-altitude_operating"),
    ("chair_chinese_date",[CHAIR,"二〇二六年十月，从地面到扶手。","扶手高度是多少？"],"steelcase-series1-chair-floor_to_arm_height_2026"),
    ("pixel_scope",[SONY,"图像传感器，有效像素。","规定的数值是多少？"],"sony-ilce-6400-effective_sensor_pixels"),
    ("explicit_retirement",[CISCO,"环境温度。","通电运行。","撤回上一条条件。","停机储运。","规定的范围是多少？"],"cisco-cbw150ax-temperature_storage_transport"),
    ("condensation",[CISCO,"环境相对湿度，通电运行，出现凝露。","规定的范围是多少？"],None),
    ("missing_state",[CISCO,"环境温度。","规定的范围是多少？"],None),
    ("conflicting_state",[CISCO,"环境温度，通电运行。","停机储运。","规定的范围是多少？"],None),
    ("wrong_numeric_scope",[CISCO,"环境，开机，负四点五摄氏度。","最大海拔是多少？"],None),
    ("wrong_month",[CHAIR,"二〇二六年九月，从地面到扶手。","扶手高度是多少？"],None),
    ("new_condition",[CISCO,"环境温度，通电运行，有酸性蒸汽。","规定的范围是多少？"],None),
    ("different_field",[SONY,"图像传感器，有效像素。","照片裁切后是多少？"],None),
    ("private_customer_item",[CISCO,"我收到的实物正在运行。","环境温度是多少？"],None),
    ("conditional_claim",[CISCO,"如果处于通电运行状态。","环境温度是多少？"],None),
    ("third_party",[CISCO,"听说别人的设备在通电运行。","环境温度是多少？"],None),
    ("new_model",[CISCO,"我换成另一款机器。","环境温度是多少？"],None),
]


def controls(out):
    source_rows={r["ref"]:r for r in map(json.loads,(SITE/"supplemental/source-scope.jsonl").read_bytes().splitlines())}
    results=[]
    for enabled in (False,True):
        with service(out,enabled) as url:
            for name,turns,expected in CASES:
                messages=[dict(role="user",content=t) for t in turns]
                for route in live.ROUTES:
                    body=dict(messages=messages) if route==live.ROUTES[0] else dict(history=messages[:-1],question=turns[-1])
                    code,reply=live.call(url,route,body)
                    citations={c["id"]:c for c in live.cites(reply)}
                    desired={"PUBLIC/"+expected} if expected else set()
                    exact=set(citations)==desired
                    records=[]
                    for ref,c in citations.items():
                        active,e=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=c["version"])))
                        stale,_=live.call(url,"/api/evidence?"+urlencode(dict(id=ref,version=c["version"]+"-stale")))
                        row=source_rows.get(ref,{})
                        verified=(active==200 and stale==404 and e.get("source_section")==row.get("locator")
                                  and e.get("source_record",{}).get("source_sha256")==row.get("document_sha256"))
                        text=" ".join(p.get("text","") for p in reply.get("parts",[reply]))
                        exact=exact and verified and row.get("normalized_value","\0") in text and row.get("unit","\0") in text
                        records.append(dict(ref=ref,active=active,stale=stale,verified=verified))
                    results.append(dict(enabled=enabled,name=name,route=route,status=code,expected=sorted(desired),
                                        actual=sorted(citations),strict=code==200 and exact,records=records,reply=reply))
    live.write(out/"controls.json",results)
    for enabled in (False,True):
        subset=[r for r in results if r["enabled"]==enabled]
        print(enabled,sum(r["strict"] for r in subset),len(subset),[(r["name"],r["actual"]) for r in subset if not r["strict"]][:14])


def panel(out):
    live.service=lambda mode,destination:service(out,True)
    live.run("v135-verified-runtime-spans",out/"original-r1")
    result=score.score(out)["modes"]["original-r1"]
    old=json.loads((BASE/"checks/original-r1/raw.json").read_bytes())["observations"]
    new=json.loads((out/"original-r1/raw.json").read_bytes())["observations"]
    if len(old)!=len(new) or any((a["id"],a["route"],a["request_sha256"])!=(b["id"],b["route"],b["request_sha256"]) for a,b in zip(old,new)):
        raise ValueError("Original benchmark requests changed")
    changed=[];unproven_changed=[]
    for a,b in zip(old,new):
        if a["reply"]==b["reply"]:continue
        parts=b["reply"].get("parts") or [b["reply"]]
        certified=len(parts)==1 and parts[0].get("action")=="answer" and parts[0].get("facts",{}).get("native_archive")
        changed.append((a["route"],a["id"]))
        if not certified:unproven_changed.append((a["route"],a["id"]))
    result.update(ordinary_answer_changes=changed,uncertified_changes=unproven_changed,identical_replies=len(new)-len(changed))
    live.write(out/"receipt.json",result)
    print({route:v["counts"] for route,v in result["routes"].items()}, "no-proof changes",unproven_changed,flush=True)


if __name__=="__main__":
    mode=sys.argv[1]
    out=Path(sys.argv[2]).resolve()
    out.mkdir(parents=True,exist_ok=False)
    if mode=="controls":controls(out)
    elif mode=="panel":panel(out)
    else:raise ValueError("Expected controls or panel")
