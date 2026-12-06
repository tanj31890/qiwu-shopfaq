"""Exercise per-100 prices on the live catalogue, consult and comparison endpoints."""

import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-recovery"))
from net_measure_price import compare_basis, missing_nutrition, price_reply, requested_units, rounded_rate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    with urlopen(origin + "/api/store/catalogue", timeout=45) as response:
        products = json.load(response)["products"]
    offers = {v["id"]: dict(v, category=p["category"]) for p in products for v in p["variants"]}

    def post(route, body):
        request = Request(origin + "/api/store/" + route, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urlopen(request, timeout=45) as response:
            return json.load(response)

    def consult(sku, question):
        return post("consult", dict(sku=sku, quantity=min(1, offers[sku]["stock"]), question=question, catalogue_context=None))

    tea, pound, quarter = "RETAIL-rishi-47716193239290", "RETAIL-rishi-48705297580282", "RETAIL-rishi-48705297613050"
    stash, food, drink = "RETAIL-stashtea-11316160323", "SHOP-03-01-01", "SHOP-04-01-01"
    positives = [(tea, "折合每100克多少钱？", 50), (pound, "百克均价多少？", Fraction("453.59237")),
                 (quarter, "每一百克是多少钱？", Fraction("453.59237")/4), (stash, "每100 g的单价呢？", 100),
                 (food, "这包每100克多少钱？", 50), (drink, "这瓶每100mL的价格呢？", 180),
                 ("SIM-PLUS-032", "每百毫升多少钱？", 240), ("SIM-PLUS-034", "每100克多少钱？", 480)]
    for sku, question, amount in positives:
        unit = next(iter(requested_units(question)))
        rate = offers[sku]["price_cents"] * 100 / Fraction(amount)
        expected = (rate.numerator * 2 + rate.denominator) // (2 * rate.denominator)
        reply = consult(sku, question)
        assert f"每{unit}约 {expected//100}.{expected%100:02d} 元" in reply.get("qualification", ""), (sku, question, reply)
        assert not reply.get("buying", {}).get("subtotal_cents")
    blocked = [("RETAIL-rishi-48705297645818", "每100克多少钱？"),
               ("RETAIL-rishi-48776753348858", "这汽水折合每100毫升多少钱？"),
               ("RETAIL-kleankanteen-54303866159476", "每100毫升多少钱？"), (tea, "每100毫升多少钱？"),
               ("SIM-PLUS-035", "每100克多少钱？"), (food, "券后每100克多少钱？"),
               (drink, "含运费每100毫升多少钱？"), (tea, "冲泡后每100克多少钱？")]
    for sku, question in blocked:
        reply = consult(sku, question)
        assert reply.get("message") and not reply.get("qualification"), (sku, question, reply)
        assert "unit_price_cents" not in reply.get("buying", {}), (sku, question, reply)
    for sku, question in [(drink, "每100毫升折算含糖多少克？"), (food, "每100克折合多少千焦？"),
                          (food, "每100克的营养折合多少？"), (drink, "每100毫升蛋白质有多少？")]:
        reply = consult(sku, question)
        assert not reply.get("buying") and not reply.get("offer_switch") and "元" not in reply.get("qualification", ""), (question, reply)
        if "营养折合" not in question:
            assert "未列明" in reply.get("message", "") and not reply.get("recommendation"), (question, reply)
    switched = consult(food, "我想换成100克装，折合每100克多少钱？")
    assert not switched.get("qualification") and switched["mode"] == "clarify", switched
    for question in ("每100毫升含糖多少克？这瓶多少钱？", "这瓶多少钱？每100毫升含糖多少克？"):
        reply = consult(drink, question)
        assert reply["buying"]["unit_price_cents"] == offers[drink]["price_cents"]
        assert any("未列明" in part["message"] and "糖含量" in part["message"] for part in reply["questions"]), reply
    reply = consult(drink, "每100毫升含糖多少克？每100毫升的价格呢？")
    assert "每100毫升约" in reply["qualification"] and any("糖含量" in part["message"] for part in reply["questions"])
    assert "营养成分表" not in consult(drink, "这瓶饮料含不含糖？").get("message", "")
    for ids, unit, count in [([tea, pound, quarter], "100克", 3), ([tea, stash], "100克", 2),
                             ([food, "SHOP-03-01-02"], "100克", 2), ([drink, "SHOP-04-01-02"], "100毫升", 2),
                             ([tea, drink], None, 0), ([food, tea], None, 0),
                             ([tea, "RETAIL-rishi-48705297645818"], None, 0)]:
        reply = post("compare-unit-prices", {"ids": ids})
        assert reply["unit"] == unit and len(reply["items"]) == count, (ids, reply)
        for sku, row in reply["items"].items():
            _, _, n, scale = compare_basis(offers[sku])
            assert row["count"] == n and row["scale"] == scale
            assert row["average_cents"] == rounded_rate(offers[sku]["price_cents"], n, scale)
    assert price_reply(offers[tea], "现在有100克装的吗？", 1500) is None
    assert price_reply(offers[tea], "每100克平均有多少糖？", 1500) is None
    assert "message" in price_reply(offers[tea], "每100克多少钱？", None)
    assert "message" in price_reply(offers[tea], "每100克和每100毫升分别多少钱？", 2000)
    assert missing_nutrition([{"fields":{"营养成分表":{}}}], "每100克有多少千焦？") is None
    assert missing_nutrition([{"fields":{}}], "这瓶饮料含不含糖？") is None
    counts = Counter(basis[1] for offer in offers.values() if (basis := compare_basis(offer)))
    print(f"{len(positives)} per-100 quotes, {len(blocked)} blocked inapplicable quotes, 4 non-price questions, 4 mixed/ingredient questions, 1 pack switch, 7 comparison selections, 6 scope controls; {dict(counts)} eligible offers")


if __name__ == "__main__":
    main()
