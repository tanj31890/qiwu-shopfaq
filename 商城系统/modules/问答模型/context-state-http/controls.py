"""End-to-end controls with independently chosen public and private questions."""
from collections import Counter
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread

from verify import replay,service


HISTORY="我选定 Osprey Daylite Plus 20L，另一款 Daylite 13L 仅用于对照。"
DRILL="我选定 Makita XPH14Z，另一款 Makita XPH14T 仅用于对照。"
CASES={
 "volume":([HISTORY,"厂商标称容量是多少升？"],"PUBLIC/osprey-daylite-plus-20l-volume"),
 "wood":([DRILL,"厂家在木材上的钻孔直径是多少？"],"PUBLIC/makita-xph14z-wood-capacity"),
 "steel":([DRILL,"厂家在钢材上的钻孔直径是多少？"],"PUBLIC/makita-xph14z-steel-capacity"),
 "prior_field":([HISTORY,"我只核对标称容量。","那一栏填多少？"],"PUBLIC/osprey-daylite-plus-20l-volume"),
 "prior_material":([DRILL,"我只核对木材上的钻孔直径。","那一栏是多少？"],"PUBLIC/makita-xph14z-wood-capacity"),
 "ambiguous_prior":([HISTORY,"我只核对容积或者水瓶袋。","那一栏填多少？"],None),
 "withdrawn_prior":([HISTORY,"我只核对容量。","先撤回那一项。","那一栏填多少？"],None),
 "suspect_owner":(["我没定 Osprey Daylite Plus 20L 或者 Daylite 13L。","厂商标称容量是多少升？"],None),
 "unknown_condition":([HISTORY,"厂商在木材上的标称容量是多少升？"],None),
 "extra_condition":([DRILL,"厂商在含盐木材上的钻孔直径是多少？"],None),
 "contradictory_material":([DRILL,"厂商在木材和钢材上的钻孔直径是多少？"],None),
 "wrong_unit":([HISTORY,"厂商标称容量是多少公斤？"],None),
 "order":([HISTORY,"我这笔订单的物流到哪了？"],None),
 "instance":([DRILL,"我手上这台机器实测钻孔直径是多少？"],None),
}


@contextmanager
def provider():
    mode=["correct"]
    received=[]
    def response(p):
        ts=p["turns"]
        received.append((mode[0],tuple(ts)))
        state=None
        for k,(turns,ref) in CASES.items():
            if ts!=turns:continue
            if not ref:
                if mode[0]!="force":continue
                ref="PUBLIC/makita-xph14z-wood-capacity" if turns[0]==DRILL else "PUBLIC/osprey-daylite-plus-20l-volume"
            rows={c["id"]:c for c in p["candidates"]}
            if ref not in rows:continue
            fixture="Makita XPH14Z" if turns[0]==DRILL else "Osprey Daylite Plus 20L"
            l=ts[0].index(fixture)
            owner=[0,l,l+len(fixture)]
            conditions=[]
            if "wood-capacity" in ref or "steel-capacity" in ref:
                value="wood" if "wood-capacity" in ref else "steel"
                surface="木材" if value=="wood" else "钢材"
                if surface not in ts[1]:continue
                a=ts[1].index(surface)
                conditions=[dict(axis="material",value=value,span=[1,a,a+len(surface)])]
            field=[1,4,len(ts[1])-1] if k in ("prior_field","prior_material") else p["focus"]
            state=dict(scope="public",sku=rows[ref]["sku"],candidate_id=ref,owner=owner,field=field,conditions=conditions)
            if mode[0]=="different_field":
                other=next(c for c in rows.values() if c["id"]!=ref and c["sku"]==state["sku"])
                state["candidate_id"]=other["id"]
            if mode[0]=="different_sku":
                other=next(c for c in rows.values() if c["sku"]!=state["sku"])
                state.update(sku=other["sku"],candidate_id=other["id"])
            if mode[0]=="retired_span":
                other="Makita XPH14T" if turns[0]==DRILL else "Daylite 13L"
                j=ts[0].index(other)
                state["owner"]=[0,j,j+len(other)]
            if mode[0]=="missing_condition":state["conditions"]=[] if conditions else [dict(axis="material",value="wood",span=owner)]
            if mode[0]=="wrong_condition":state["conditions"]=[dict(axis="material",value="masonry",span=owner)]
            if mode[0]=="wrong_span":state["field"]=[len(ts)-1,0,2]
        return {"state":state}
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path=="/state"
            req=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert set(req)=={"turns","focus","candidates"} and all(set(c)=={"id","sku","text"} for c in req["candidates"])
            blob=json.dumps(response(req)).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(blob)))
            self.end_headers()
            self.wfile.write(blob)
        def log_message(self,*args):pass
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as srv:
        th=Thread(target=srv.serve_forever,daemon=True)
        th.start()
        try:yield f"http://127.0.0.1:{srv.server_port}/state",mode,received
        finally:srv.shutdown();th.join()


def run(out):
    out.mkdir(parents=True,exist_ok=False)
    counts=Counter()
    results=[]
    with provider() as (url,dial,received):
        for mode in ("off","shadow","verified"):
            directory=out/mode
            directory.mkdir()
            with service(directory,mode,None if mode=="off" else url,3) as app:
                for route in replay.live.ROUTES:
                    for fault in (("correct","different_field","different_sku","retired_span","missing_condition","wrong_condition","wrong_span","force") if mode=="verified" else ("correct",)):
                        dial[0]=fault
                        for key,(turns,wanted) in CASES.items():
                            if fault=="force" and wanted or fault not in ("force","correct") and not wanted:continue
                            http,r=replay.live.call(app,route,replay.body(route,turns))
                            refs=replay.readbacks(app,r)
                            assert http==200
                            applied=bool(r.get("facts",{}).get("verified_dialogue_state") or
                                         any(p.get("facts",{}).get("verified_dialogue_state") for p in r.get("parts",())))
                            if applied:
                                assert mode=="verified" and fault=="correct" and set(refs)=={wanted} and refs[wanted]["verified"]
                            results.append(dict(mode=mode,fault=fault,route=route,key=key,action=r["action"],refs=list(refs),
                                                applied=applied,verified_evidence=all(c["verified"] for c in refs.values())))
    for fault,turns in received:
        assert turns not in {tuple(CASES[k][0]) for k in ("order","instance")}
    old={(r["route"],r["key"]):r for r in results if r["mode"]=="off"}
    for r in results:
        o=old[r["route"],r["key"]]
        if not r["applied"]:assert (r["action"],r["refs"])==(o["action"],o["refs"])
        counts[r["mode"]+"_http"]+=1
        if r["applied"]:counts["applied_"+r["key"]]+=1
    (out/"control-summary.json").write_text(json.dumps(dict(counts=counts,private_transmitted=0,rows=results),ensure_ascii=False,indent=2),encoding="utf8")
    print(dict(counts))


if __name__=="__main__":run(Path(sys.argv[1]).resolve())
