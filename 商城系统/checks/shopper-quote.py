"""Verify live per-SKU prices, subtotals, stock and shopping-topic isolation."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    with urlopen(origin + "/api/store/catalogue", timeout=45) as response:
        products = json.load(response)["products"]

    def post(route, payload):
        req = Request(origin + "/api/store/" + route, json.dumps(payload).encode(), {"Content-Type": "application/json"})
        with urlopen(req, timeout=60) as response:
            return json.load(response)

    candidates = [(item, v) for item in products for v in item["variants"]
                  if v["price_cents"] is not None and item["category"] != "药品标签"]
    shirt = next(v for item, v in candidates if item["category"] == "服饰" and v["stock"] >= 3)
    puzzle = next(v for item, v in candidates if item["category"] == "拼图" and v["stock"])
    tea = next(v for _, v in candidates if v["id"] == "RETAIL-rishi-47716193239290")
    sold = next(v for _, v in candidates if v["stock"] == 0)
    calls = 0

    def turns(variant, prompts, selected=1):
        nonlocal calls
        history, context = [], None
        sku = variant["id"]
        available = post("availability", {"ids": [sku]})["stock"][sku]
        for question, count, topic in prompts:
            response = post("consult", dict(sku=sku, quantity=selected, question=question, history=history, catalogue_context=context))
            calls += 1
            facts = response.get("buying", {})
            if topic == "quote":
                assert facts["sku"] == sku and facts["quote_quantity"] == count, (question, response)
                assert facts["unit_price_cents"] == variant["price_cents"], (question, facts)
                assert facts["subtotal_cents"] == count * variant["price_cents"] and facts["stock"] == available
            else:
                assert "quote_quantity" not in facts and "subtotal_cents" not in facts, (question, facts)
                if topic == "stock":
                    assert facts["stock"] == available and "unit_price_cents" not in facts
                    assert facts.get("stock_request_quantity") == count, (question, facts)
                elif topic == "delivery":
                    assert facts["delivery"] and "unit_price_cents" not in facts
                elif topic == "uncertain":
                    assert facts["quote_needs_quantity"] and facts["unit_price_cents"] == variant["price_cents"]
                elif topic == "unit":
                    assert facts["unit_price_cents"] == variant["price_cents"]
            history.append(question)
            context = response.get("catalogue_context")
        return history, context

    history, context = turns(shirt, [("一件多少钱？", 1, "quote"), ("那两件呢？", 2, "quote"), ("那三件呢？", 3, "quote")])
    turns(shirt, [("买两件多少钱？", 2, "quote"), ("那三件呢？", 3, "quote"),
                  ("这款的库存还有多少？", None, "stock"), ("那三件呢？", 3, "stock"),
                  ("两件运费多少钱？", None, "delivery"), ("那三件呢？", None, "other")])
    turns(shirt, [("按我现在选的数量，一共多少钱？", 3, "quote")], 3)
    turns(puzzle, [("我想买两盒同款拼图，要多少钱？", 2, "quote"), ("换成三盒呢？", 3, "quote"),
                   ("500片的多少钱？", None, "unit")])
    turns(sold, [("这个颜色如果买两件，一共多少钱？", 2, "quote")], 0)
    turns(tea, [("买两袋多少钱？", 2, "quote"), ("如果买三包呢？", 3, "quote"),
                ("买两三袋多少钱？", None, "uncertain"), ("这款50克多少钱？", None, "unit"),
                ("三件套多少钱？", None, "unit"), ("三盒装多少钱？", None, "unit")])
    turns(shirt, [("一件多少钱？", 1, "quote"), ("这件衣服的洗涤方式是什么？", None, "other"),
                  ("那两件呢？", None, "other")])
    try:
        post("consult", dict(sku=puzzle["id"], quantity=1, question="那三盒呢？", history=history, catalogue_context=context))
    except HTTPError as error:
        assert error.code == 400 and "范围" in json.loads(error.read())["error"]
    else:
        raise AssertionError("A shopping context from another SKU was accepted")
    print(f"{calls} shopper turns and cross-SKU rejection passed; prices and stock verified against the catalogue and availability API")


if __name__ == "__main__":
    main()
