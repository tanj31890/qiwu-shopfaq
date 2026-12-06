"""Check changes of topic, brand-declared sale packs and non-count drink questions."""

import argparse
import json
import time
from urllib.request import Request, urlopen


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin=parser.parse_args().origin.rstrip("/")
    with urlopen(origin+"/api/store/catalogue",timeout=40) as response:
        skus={v["id"]:v for p in json.load(response)["products"] for v in p["variants"]}
    turns=0
    def ask(sku,q,history=(),context=None,quantity=1):
        nonlocal turns
        turns+=1
        data=dict(sku=sku,quantity=min(quantity,skus[sku]["stock"]),question=q,history=history,catalogue_context=context)
        request=Request(origin+"/api/store/consult",json.dumps(data).encode(),{"Content-Type":"application/json"})
        with urlopen(request,timeout=90) as response:
            return json.load(response)
    ginger="RETAIL-rishi-47935499665658"
    first="我想找没有咖啡因的，这款标签写了没？"
    previous=ask(ginger,first)
    deadline=time.monotonic()+90
    while previous.get("model_preparing") and time.monotonic()<deadline:
        time.sleep(1)
        previous=ask(ginger,first)
    assert previous.get("recommendation")=={"basis":"model","fields":["咖啡因标示"]},previous
    bag=ask("SIM-BAG-1","我问的是扩容款，包高是多少？")
    assert bag.get("recommendation",{}).get("fields")==["包高"] and not bag.get("brand_reference"),bag
    bag_price=ask("SIM-BAG-1","这款包买两件一共多少钱？")
    assert bag_price.get("buying",{}).get("subtotal_cents")==28400,bag_price
    for sku,q,snippets in [
        (ginger,"先不看咖啡因，买一份究竟给一罐还是一打？",["12-Pack","12 罐"]),
        (ginger,"不问价格，买一份是单罐还是整打？",["12-Pack","12 罐"]),
        ("RETAIL-rishi-47770421133562","不是问味道，订一份是单罐装还是整打装？",["12 Pack","12 罐"]),
        ("RETAIL-rishi-48776753348858","这一份到底有几听？",["12 罐"]),
        ("RETAIL-rishi-47935499731194","我订两份饮料，到手一共几罐？",["12 罐","24 罐"]),
        ("RETAIL-rishi-47935499600122","每份里面有多少罐？",["12 罐"]),
        ("RETAIL-rishi-45504214728954","一份有几瓶，能看一下吗？",["3-Pack","3 件","未注明"]),
        ("RETAIL-rishi-44398246035706","一份是一罐装还是一打装？",["12-Pack","12 件","未注明"]),
        ("RETAIL-rishi-47770421133562","想确认下一份是几个罐装的。",["12 罐"]),
        ("RETAIL-rishi-44398246035706","所选这档一份有多少个独立包装？",["12 件","未注明"]),
    ]:
        r=ask(sku,q,[first] if sku==ginger else [],previous.get("catalogue_context") if sku==ginger else None)
        assert r.get("recommendation",{}).get("fields")==["包装规格"] and r.get("brand_reference"),(q,r)
        assert all(s in r.get("qualification","") for s in snippets),(q,r)
    selected=ask("RETAIL-rishi-47770421133562","照我页面现在选的数量，拿到手一共有几听？",quantity=3)
    assert "3 份" in selected["qualification"] and "36 罐" in selected["qualification"]
    chai="RETAIL-rishi-45504214728954"
    first_method="这款浓缩液怎么喝？"
    method=ask(chai,first_method)
    for q,quantity,total in [
        ("不是问冲法了，下单一份给几件？",2,None),
        ("包装里面一共有几件？",3,None),
        ("这款每份到底几件？",3,None),
        ("买两份总共能收到多少件？",1,"共 6 件"),
    ]:
        reply=ask(chai,q,[first_method],method.get("catalogue_context"),quantity=quantity)
        assert "一份是 3 件" in reply.get("qualification","") and reply.get("brand_reference"),(q,reply)
        assert (total in reply["qualification"] if total else "按 " not in reply["qualification"]),(q,reply)
    for q in ("买几件可以包邮？","现在每人最多能买几件？","不是问包装里面有几件，只问退款流程。",
              "这一单想退几件可以吗？","每份有几件赠品？","每份有几件缺失了怎么登记？"):
        r=ask(chai,q)
        assert "一份是 3 件" not in r.get("qualification",""),(q,r)
    for q,note in [("每罐容量是多少毫升？","未列明每罐或每瓶的容量"),("每罐里面到底有多少毫克咖啡因？","未列明每罐或每瓶的具体咖啡因毫克数")]:
        reply=ask(ginger,q)
        assert note in reply.get("message","") and not reply.get("recommendation"),(q,reply)
    elderberry="RETAIL-rishi-48776753348858"
    pack_q="想确认下一份是几个罐装的。"
    elder_open=ask(elderberry,pack_q)
    unknown=ask(elderberry,"先不说装数，每罐的咖啡因具体几毫克？",[pack_q],elder_open["catalogue_context"])
    assert "未列明" in unknown.get("message","") and "标示为" not in unknown["message"],unknown
    lemon="RETAIL-rishi-47935499731194"
    lemon_open=ask(lemon,"这一份有几罐？")
    volume=ask(lemon,"我改问容量，单罐到底多少毫升？",["这一份有几罐？"],lemon_open["catalogue_context"])
    assert "未列明每罐或每瓶的容量" in volume.get("message",""),volume
    for sku,q,field,values,external in [
        ("RETAIL-rishi-47935499600122","我先问这饮料是什么类型。","产品形态",["气泡饮"],True),
        ("RETAIL-stashtea-2947181576216","我买一份是不是就有一打独立茶包？","包装规格",["100 克散茶","未列出独立茶包的个数"],True),
        ("SHOP-04-02-01","这一款一份是一打吗？","包装形式",["1 瓶","330毫升"],False),
        ("RETAIL-rishi-45504214728954","这款饮品属于哪一类？","产品形态",["浓缩液"],True),
        ("RETAIL-stashtea-11316328323","这袋茶按小包卖，还是称克数的散茶？","包装规格",["100 克散茶"],True),
        ("SHOP-04-02-02","下单一份能收到几瓶？我只看到了400毫升。","包装形式",["1 瓶","400毫升"],False),
    ]:
        reply=ask(sku,q)
        assert reply.get("recommendation",{}).get("fields")==[field] and bool(reply.get("brand_reference"))==external,(q,reply)
        assert all(v in reply.get("qualification","") for v in values),(q,reply)
    for q in ("我买1.5份的话一共几罐？","买-2份一共几罐？","两三份一共几听？"):
        reply = ask(ginger,q)
        assert "几份完整包装" in reply.get("message","") and not reply.get("qualification"),(q,reply)
    for sku,q in [
        (ginger,"我不问几罐，只想知道有没有咖啡因。"),(ginger,"不要算罐数，这款单价多少钱？"),
        (ginger,"一个罐子有多少毫升？"),(ginger,"想问这一打怎么收费，多少钱？"),
        (ginger,"买一份有几种口味，各有几罐？"),(ginger,"单卖一罐是什么价格？"),
        (ginger,"我订了两份，收到后少了几罐，怎么登记？"),
        ("RETAIL-rishi-68338173313274","一份是一罐还是一打？"),
    ]:
        r=ask(sku,q)
        assert not ("一份是" in r.get("qualification","") or "共 24 罐" in str(r)),(q,r)
        if "多少钱" in q or "价格" in q:
            assert r.get("mode") in ("buying","clarify") or r.get("buying"),(q,r)
    print(f"{turns} drink consultations passed across five canned SKUs, two concentrates and a weight-only tea")


if __name__=="__main__":
    main()
