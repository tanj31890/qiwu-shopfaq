"""Verify that retail label answers use this SKU's published field and the correct measurement."""

import argparse
import json
from urllib.request import Request, urlopen


CANDLE="RETAIL-paddywax-42236313338029"
LIGHT="RETAIL-lezyne-48451501490421"
SHELF="RETAIL-yamazaki-41929822830679"
CASES=[
    (CANDLE,"装这款蜡烛的是玻璃杯还是铁罐？","容器","金属罐"),
    (CANDLE,"标签给的重量是多少？","标示重量","6 盎司"),
    (CANDLE,"蜡烛的罐子口径有几厘米？",None,None),
    (CANDLE,"能查下这个罐子的高度吗？",None,None),
    (CANDLE,"用完后单独一个空壳重多少？",None,None),
    (CANDLE,"把外包装和邮寄纸箱算进去一共多重？",None,None),
    (CANDLE,"整支用完需要烧多少小时？",None,None),
    (CANDLE,"蜡烧完之后只称盒子有几克？",None,None),
    (CANDLE,"这款写的是蜡的净重吗，多少克？",None,None),
    (LIGHT,"骑夜路开到最亮，多久就要充电？",None,None),
    (LIGHT,"是前灯还是尾灯？","器材类型","自行车尾灯"),
    (LIGHT,"充电口是USB-C吗？","产品特性","USB-C 充电"),
    (LIGHT,"最亮档能撑几小时？",None,None),
    (SHELF,"这款置物架是什么材料做成的？","标示用材","钢"),
    (SHELF,"它是哪个牌子出的？","品牌","Yamazaki Home"),
    ("RETAIL-yamazaki-44029722329175","这包磁贴加上包装一共重多少克？",None,None),
]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin=parser.parse_args().origin.rstrip("/")
    with urlopen(origin+"/api/store/catalogue",timeout=45) as response:
        variants={v["id"]:v for p in json.load(response)["products"] for v in p["variants"]}
    for sku,question,field,value in CASES:
        data=dict(sku=sku,quantity=min(1,variants[sku]["stock"]),question=question,history=[],catalogue_context=None)
        request=Request(origin+"/api/store/consult",json.dumps(data).encode(),{"Content-Type":"application/json"})
        with urlopen(request,timeout=60) as response:
            answer=json.load(response)
        choice=answer.get("recommendation",{})
        if field:
            assert choice.get("fields")==[field] and choice["basis"] in ("model","matched"),(question,answer)
            assert answer.get("brand_reference") and value in answer["qualification"],(question,answer)
        else:
            assert not choice and not answer.get("qualification"),(question,answer)
    print(f"{len(CASES)} label, origin and unsupported-measurement checks passed")


if __name__=="__main__":
    main()
