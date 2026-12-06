"""Exercise the preparation guide on selected SKUs through the storefront API."""

import json
import sys
from urllib.request import Request, urlopen


def main(origin):
    ginger = "RETAIL-rishi-45504214728954"
    london = "RETAIL-rishi-44398244757754"
    mint = "RETAIL-stashtea-2947181576216"
    grey = "RETAIL-stashtea-11316160323"
    soda = "RETAIL-rishi-47935499731194"
    total = 0

    def ask(sku,q,prior=None):
        nonlocal total
        total += 1
        payload = {"sku":sku,"quantity":1,"question":q,"history":[prior[0]] if prior else [],
                   "catalogue_context":prior[1].get("catalogue_context") if prior else None}
        req = Request(origin+"/api/store/consult",json.dumps(payload).encode(),{"Content-Type":"application/json"})
        with urlopen(req,timeout=90) as r:
            return json.load(r)

    for sku,q,parts in [
        (ginger,"这款怎么冲调？",("摇匀","1:1")),
        (ginger,"这款要兑几倍水？",("未列兑水","牛奶")),
        (london,"用原液0.25升，需要多少奶调开？",("250 毫升浓缩液","250 毫升奶")),
        (london,"手边有95.5毫升燕麦奶，配多少浓缩液？",("95.5 毫升浓缩液","95.5 毫升奶")),
        (ginger,"想兑成合计300毫升的热饮，各要倒多少原液和奶？",("150 毫升浓缩液","150 毫升奶","93°C")),
        (ginger,"想调成200毫升的奶茶，浓缩液要用多少？",("100 毫升浓缩液","100 毫升奶")),
        (ginger,"我要调成300毫升的冰饮，包括冰块，怎么配？",("先确定加冰前","冰块")),
        (london,"怎么冲出一杯冰饮？",("冰块","1:1")),
        (ginger,"这一份可以冲多少杯？",("15+","杯子大小")),
        (london,"能泡几杯？",("60+","杯子大小")),
        (mint,"这款茶怎么冲泡？",("250 毫升","3–5 分钟","不一致")),
        (grey,"冲泡水温是多少？",("88–99°C","3–5 分钟")),
        (mint,"100克一袋能泡多少杯？",("45–50 杯","估算")),
        (grey,"冲泡一次放几克？",("未列每次投茶的克数",)),
        (grey,"这款散茶可以加奶吗？",("未列加奶比例",)),
        (mint,"怎么冲出冰茶？",("未列冷泡","3–5 分钟")),
    ]:
        r = ask(sku,q)
        assert r.get("brand_reference") and all(p in r.get("qualification","") for p in parts),(q,r)
    a = "用120毫升原液冲调，一共配多少奶？"
    r = ask(ginger,a)
    assert "120 毫升奶" in r["qualification"],r
    b = "那冰的呢？"
    iced = ask(ginger,b,(a,r))
    assert "冰块" in iced.get("qualification",""),iced
    hot = ask(ginger,"改成喝热的呢？",(b,iced))
    assert "93°C" in hot.get("qualification",""),hot
    other = ask(ginger,"这个包装里有多少件？",(a,r))
    assert "1:1" not in str(other) and not other.get("catalogue_context",{}).get("preparation_turn"),other
    changed = ask(ginger,b,("这个包装里有多少件？",other))
    assert not changed.get("brand_reference") and not changed.get("qualification"),changed
    fresh = ask(london,b)
    assert not fresh.get("qualification"),fresh
    unverified = ask(soda,"这瓶气泡饮也要加奶冲吗？")
    assert "未列" in unverified.get("message","") and not unverified.get("brand_reference"),unverified
    for q in ("这款的库存还有多少？","这款咖啡因是多少毫克？","没有兑水的问题，单价是多少？"):
        assert "1:1" not in str(ask(ginger,q)),q
    print(f"{total} preparation and scope checks passed")


if __name__=="__main__":
    main(sys.argv[1].rstrip("/"))
