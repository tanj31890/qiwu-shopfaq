"""Verify SKU-bound art techniques and compare the same evidence with and without v169."""

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen


DOG="RETAIL-kikkerland-44878903509049"
LAMP="RETAIL-kikkerland-45582166261817"
TREE="RETAIL-eeboo-45853851091142"
AXO="RETAIL-eeboo-45853851025606"
OTHER="RETAIL-eeboo-45853848371398"
WET_PENCIL=[
    (TREE,"纸上画过之后，再碰点水让颜色散开行吗？","加水晕染"),
    (AXO,"我画完铅笔线以后想蘸湿笔刷推开颜色，这样能行吗？","加水晕染"),
]
CASES=[
    (DOG,"那只小狗分开以后，是每一节都能拿来画吗？","每一段都是一支马克笔"),
    (DOG,"单拆一截也能写吗？","每一段都是一支马克笔"),
    (DOG,"拿下来的小段怎么拼回小狗？","堆叠拼成腊肠犬"),
    (DOG,"这种马克笔怎么用？","每一段都是一支马克笔"),
    (LAMP,"光线很暗的地方还能用它写字吗？","较暗的环境"),
    (TREE,"怎么让干彩线出现水彩效果？","加水晕染"),
    (AXO,"这款画材怎么用？","水溶性彩铅"),
    *WET_PENCIL,
    (DOG,"也可以加水做成水彩效果吗？",None),
    (TREE,"每一节拆开之后都能分开涂色吗？",None),
    (OTHER,"能把这套铅笔的颜色用水晕开吗？",None),
    (LAMP,"这支笔灯光的续航有多长时间？",None),
    (DOG,"涂在玻璃上还能洗掉吗？",None),
    (DOG,"这款的品牌货号是什么？",None),
    (DOG,"我买两套是多少钱？",None),
]


def live(origin):
    model_hits=0
    for sku,q,expected in CASES:
        payload=dict(sku=sku,quantity=1,question=q,catalogue_context=None)
        req=Request(origin+"/api/store/consult",json.dumps(payload).encode(),{"Content-Type":"application/json"})
        deadline=time.monotonic()+120
        while True:
            with urlopen(req,timeout=90) as response:
                result=json.load(response)
            if not result.get("model_preparing") or time.monotonic()>=deadline:
                break
            time.sleep(1)
        selection=result.get("recommendation") or {}
        if expected:
            assert expected in result.get("qualification","") and result.get("brand_reference"),(q,result)
            assert selection.get("fields")==["使用方式"],(q,result)
            if (sku,q,expected) in WET_PENCIL:
                assert selection.get("basis")=="model",(q,result)
            model_hits+=selection.get("basis")=="model"
        else:
            assert selection.get("fields")!=["使用方式"] and "使用方式：" not in result.get("qualification",""),(q,result)
    print(f"{len(CASES)} art-method API checks passed, {model_hits}/{sum(bool(x[2]) for x in CASES)} positive answers selected by the ranker.")


def compare(arm):
    root=Path(__file__).resolve().parents[1]/"work"
    sys.path[:0]=[str(root/name) for name in ("v169-recovery","v169-model","v169-runtime","v168-runtime","v167-runtime")]
    import product_console
    import field_suggestions as fs
    from store_catalogue import sourced_documents
    pins=json.loads((root/"v169-model/bge.json").read_bytes())["files"]
    model=next((root.parents[1]/"model-cache/hub/models--BAAI--bge-reranker-v2-m3/snapshots").iterdir())
    assert fs.verify_base(model)==pins
    scorer=fs.offline_scorer(model,pins,root/"v169-targeted-panel/selected.pt" if arm=="v169" else None)
    selected={sku for sku,_,_ in CASES}
    docs=[row for row in sourced_documents(product_console.public_value) if row["id"] in selected]
    docs=product_console.with_writing_evidence(product_console.with_art_evidence(docs))
    offers={row["id"]:row for row in docs}
    results=[]
    for sku,q,expected in CASES:
        row=offers[sku]
        fields=sorted(row["fields"])
        if "使用方式" not in fields:
            continue
        ranked=sorted(zip(scorer(fields,row["condition"],q,roles={**fs.ROLES,**row["roles"]}),fields),reverse=True)
        score,field=ranked[0]
        hit=field=="使用方式" and score>=-2 and score-ranked[1][0]>=3
        results.append((bool(expected),hit))
        print(arm,sku,q,field,round(score,2),round(score-ranked[1][0],2),flush=True)
    print(arm,"method at fixed threshold",sum(y and h for y,h in results),"/",sum(y for y,h in results),
          "unsupported false selections",sum((not y) and h for y,h in results),"/",sum(not y for y,h in results))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin",nargs="?")
    parser.add_argument("--arm",choices=["base","v169"])
    args=parser.parse_args()
    if args.arm:
        compare(args.arm)
    else:
        live(args.origin.rstrip("/"))
