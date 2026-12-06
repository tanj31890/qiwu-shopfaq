"""Verify current basket quantities and explicitly hypothetical bundle counts over the public API."""
import argparse
import json
import time
from urllib.request import Request, urlopen


def ask(origin, sku, quantity, question, history=()):
    data = dict(sku="RETAIL-" + sku, quantity=quantity, question=question,
                history=list(history), catalogue_context=None)
    req = Request(origin + "/api/store/consult",json.dumps(data).encode(),{"Content-Type":"application/json"})
    for _ in range(30):
        with urlopen(req,timeout=45) as response:
            result = json.load(response)
        if not result.get("model_preparing"):
            return result
        time.sleep(1)
    raise TimeoutError("model preparing")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    cubes = "eaglecreek-48360523399305"
    plugs = "kikkerland-44878911963193"
    bottles = "kikkerland-44878410874937"
    cases = [
        (cubes,2,"按我选的数量，一共收到几个整理包？",(),("4个压缩整理包","各2个")),
        (cubes,2,"假如改买三份，一共是多少个？",(),("6个压缩整理包","各3个")),
        (cubes,2,"三份的话呢？",("一共收到几个整理包？",),("6个压缩整理包","各3个")),
        (cubes,2,"买三份，每份里装几个收纳包？",(),("每份内含","2个压缩整理包")),
        (cubes,2,"两件套一共几个？",(),("每份内含","2个压缩整理包")),
        (plugs,2,"假如买四套，一共拿到几只耳塞？",(),("16只","8对","4个旅行收纳盒")),
        (bottles,3,"按当前数量合计有多少个漏斗？",(),("3个香水分装喷瓶","3个漏斗")),
        (cubes,2,"买两份或三份，一共有几个？",(),("确定","份数")),
        (cubes,2,"买两份能装几条长裤？",(),("取决于",)),
    ]
    for sku,n,q,h,required in cases:
        ans=ask(args.origin,sku,n,q,h)
        msg="".join((ans.get("qualification") or ans.get("message") or "").split())
        assert all(word in msg for word in required),(q,msg)
    print(f"{len(cases)} bundle purchase consultation cases passed")
