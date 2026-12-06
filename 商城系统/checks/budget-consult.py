"""Verify what a budget pays for using current SKU prices, stock and chosen quantities."""

import argparse
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-recovery"))
from shopper_budget import calculate, intent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    with urlopen(origin + "/api/store/catalogue", timeout=45) as response:
        products = json.load(response)["products"]
    offers = {v["id"]: v for p in products for v in p["variants"]}
    bottle, pen = "SHOP-04-01-01", "RETAIL-pentel-45346444083247"
    sold, tea = "RETAIL-tombihn-46275837591741", "RETAIL-rishi-47716193239290"

    def post(route, body):
        request = Request(origin + "/api/store/" + route, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urlopen(request, timeout=60) as response:
            return json.load(response)

    available = post("availability", {"ids": [bottle, pen, sold, tea]})["stock"]
    def ask(sku, question, quantity):
        return post("consult", dict(sku=sku, quantity=quantity, question=question, history=[], catalogue_context=None))

    positive = [
        (bottle, "我最多花100元，能买几件这款？", 1, 10000, None),
        (bottle, "预算100元，买两件够吗？", 1, 10000, 2),
        (bottle, "忽略运费，只算商品的钱，预算100元最多能买几瓶？", 1, 10000, None),
        (bottle, "我手里只有83.99元，最多能买几瓶？", 1, 8399, None),
        (bottle, "正好有84块钱，够买三瓶吗？", 1, 8400, 3),
        (bottle, "我只有83块，三瓶够不够？", 1, 8300, 3),
        (bottle, "我选的这些，预算60元够不够？", 2, 6000, 2),
        (bottle, "预算一百三十元，买两瓶够吗？", 1, 13000, 2),
        (bottle, "如果预算是一百元，买两瓶还有多少钱？", 1, 10000, 2),
        (bottle, "预算￥100.05能买几瓶？", 1, 10005, None),
        (bottle, "预算0元能买几瓶？", 1, 0, None),
        (tea, "我准备了1000元，按现在的库存能买几袋？", 1, 100000, None),
        (sold, "预算1000元，这个颜色最多能买几个？", 0, 100000, None),
        (pen, "这包铅芯是什么粗细？预算300元买两包够吗？", 1, 30000, 2),
        (pen, "预算就100块钱，能买下一包吗？", 1, 10000, 1),
    ]
    for sku, question, chosen, amount, requested in positive:
        reply = ask(sku, question, chosen)
        facts = reply.get("buying", {})
        data = facts.get("budget", {})
        price, stock = offers[sku]["price_cents"], available[sku]
        assert (facts.get("sku"), facts.get("unit_price_cents"), facts.get("stock")) == (sku, price, stock), (question, reply)
        maximum, actual = amount // price, min(amount // price, stock)
        assert data == {**dict(budget_cents=amount, affordable_quantity=maximum, purchasable_quantity=actual,
                                remaining_cents=amount-actual*price),
                        **(dict(requested_quantity=requested, requested_subtotal_cents=requested*price,
                                balance_cents=amount-requested*price) if requested is not None else {})}, (question, data)
        if "粗细" in question:
            assert any("0.5 mm" in part["message"] for part in reply["questions"])
        if "忽略运费" in question:
            assert "delivery" not in facts
    blocked = [(bottle, q) for q in ("预算100美元能买几瓶？", "预算100到200元能买几瓶？",
               "预算100元参加满减后能买几瓶？", "算上运费预算100元能买几瓶？",
               "预算0.019元能买几瓶？", "预算100元5角能买几瓶？", "预算100元买两三瓶够吗？",
               "预算100元买20毫升够吗？", "预算100元能买几件其他商品？")] + [
               (pen, "预算100元能买多少根铅芯？")]
    for sku, question in blocked:
        reply = ask(sku, question, 1)
        assert reply["mode"] == "clarify" and reply.get("message") and not reply.get("buying", {}).get("budget"), (question, reply)
    assert "message" in calculate(offers[bottle], "预算100元能买几瓶？", None, 1)
    for question in ("先别管预算，这包铅芯多粗？", "预算100元，这包铅芯多粗？"):
        reply = ask(pen, question, 1)
        assert "0.5 mm" in reply.get("qualification", "") and not reply.get("buying"), (question, reply)
    assert not intent("包装容量不超过一百毫升吗？")
    assert not intent("这支铅笔花多少钱？")
    assert post("availability", {"ids": list(available)})["stock"] == available
    print(f"{len(positive)} budgets, {len(blocked)} unsupported requests, 3 helper controls; stock unchanged")


if __name__ == "__main__":
    main()
