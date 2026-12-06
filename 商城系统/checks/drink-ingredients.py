"""Verify brand ingredient lookups without leaking recipe history or asserting unlisted quantities."""

import json
import sys
from urllib.request import Request, urlopen


def main(origin):
    london = "RETAIL-rishi-45504211255546"
    ginger = "RETAIL-rishi-44398246035706"
    grey = "RETAIL-stashtea-11316160323"
    mint = "RETAIL-stashtea-2947181576216"
    def ask(sku,q,previous=None):
        payload = {"sku":sku,"quantity":1,"history":[previous[0]] if previous else [],"question":q,
                   "catalogue_context":previous[1].get("catalogue_context") if previous else None}
        req = Request(origin+"/api/store/consult",json.dumps(payload).encode(),{"Content-Type":"application/json"})
        with urlopen(req,timeout=75) as response:
            return json.load(response)

    ingredients = "我想知道这款茶底里都加了什么东西。"
    for sku,q,expected in (
        (london,ingredients,"佛手柑汁"), (ginger,"包装上的配料表写了什么？","有机姜黄根"),
        (grey,"这袋散茶是拿什么拼配的？","柠檬油"), (mint,"这个是用哪些原料做的？","留兰香"),
        (london,"这款茶底里面都有什么？","有机红茶"), (ginger,"原液本身加了糖吗？","有机蔗糖"),
    ):
        result = ask(sku,q)
        assert result.get("brand_reference") and expected in result.get("qualification",""),(q,result)
        assert not result.get("recommendation") and "preparation_turn" not in result["catalogue_context"],(q,result)
    for sku,q in (
        (london,"原液每100毫升的糖含量是多少？"), (ginger,"我对配料里的生姜过敏，还能喝吗？"),
        (grey,"散茶外包装是用什么材料做的？"), (london,"我自己冲的时候需要加什么？"),
        (mint,"这款茶喝起来是什么口味？"), (ginger,"原液开封之后怎么保存？"),
        (ginger,"这款浓缩液是否含咖啡因？"), ("RETAIL-rishi-47935499731194",ingredients),
        (london,"不用查原料，只想知道兑几倍水。"),
    ):
        result = ask(sku,q)
        assert "品牌列出的配料为" not in str(result),(q,result)
    prep = "这款怎么冲调？"
    recipe = ask(london,prep)
    first = ask(london,ingredients,(prep,recipe))
    assert "佛手柑汁" in first["qualification"] and "preparation_turn" not in first["catalogue_context"]
    unrelated = ask(london,"那冰的呢？",(ingredients,first))
    assert "冰块" not in str(unrelated), unrelated
    print("18 storefront ingredient and conversation-boundary checks passed")


if __name__=="__main__":
    main(sys.argv[1].rstrip("/"))
