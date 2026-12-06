"""Verify immediate budget and quantity changes without inheriting a different conversation."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


BOTTLE = "SHOP-04-01-01"
LEAD = "RETAIL-pentel-45346444083247"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    with urlopen(origin + "/api/store/catalogue", timeout=45) as response:
        products = json.load(response)["products"]
    offers = {v["id"]: v for p in products for v in p["variants"]}

    def post(route, body):
        request = Request(origin + "/api/store/" + route, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urlopen(request, timeout=60) as response:
            return json.load(response)

    initial_stock = post("availability", {"ids": [BOTTLE, LEAD]})["stock"]
    turns = 0

    def ask(sku, question, history, context):
        nonlocal turns
        turns += 1
        return post("consult", dict(sku=sku, quantity=1, question=question, history=history, catalogue_context=context))

    def chat(sku, script):
        history, context = [], None
        price, stock = offers[sku]["price_cents"], initial_stock[sku]
        for question, amount, quantity in script:
            reply = ask(sku, question, history, context)
            facts = reply.get("buying", {})
            if amount is None:
                assert "budget" not in facts, (question, reply)
            else:
                affordable = amount//price
                purchasable = min(affordable, stock)
                expected = dict(budget_cents=amount, affordable_quantity=affordable, purchasable_quantity=purchasable,
                                remaining_cents=amount-price*purchasable)
                if quantity is not None:
                    expected.update(requested_quantity=quantity, requested_subtotal_cents=quantity*price,
                                    balance_cents=amount-quantity*price)
                assert (facts["sku"], facts["unit_price_cents"], facts["stock"], facts["budget"]) == (sku, price, stock, expected), (question, reply)
            history.append(question)
            context = reply.get("catalogue_context")
        return history, context

    opening = ("我只有100元，最多能买几瓶？", 10000, None)
    history, context = chat(BOTTLE, [opening, ("那改成150元呢？", 15000, None), ("那四瓶呢？", 15000, 4),
                                    ("那80元呢？", 8000, 4), ("那最多能买几瓶呢？", 8000, None),
                                    ("预算改为￥168.50呢？", 16850, None), ("如果只算运费呢？", None, None),
                                    ("那四瓶呢？", None, None)])
    assert not context or context.get("buying_turn", {}).get("topic") != "budget"
    chat(BOTTLE, [opening, ("这款还有多少库存？", None, None), ("那四瓶呢？", None, None)])
    chat(LEAD, [("预算300块钱，能买几包？", 30000, None), ("换成三包呢？", 30000, 3),
                ("那改成五百元呢？", 50000, 3), ("这包铅芯多粗？", None, None), ("那改成80元呢？", None, None)])
    chat(LEAD, [("预算300块钱，能买几包？", 30000, None), ("那四根呢？", None, None)])
    chat(BOTTLE, [opening, ("那四块呢？", None, None)])
    history, context = chat(BOTTLE, [opening])
    # UI state carries user inputs only; stale financial data cannot override a live quote.
    context["buying_turn"].update(stock=0, unit_price_cents=1)
    actual = ask(BOTTLE, "那四瓶呢？", history, context)["buying"]
    assert actual["stock"] == initial_stock[BOTTLE] and actual["unit_price_cents"] == offers[BOTTLE]["price_cents"]
    assert "budget" not in ask(BOTTLE, "那四瓶呢？", ["这款是什么规格？"], context).get("buying", {})
    assert "budget" not in ask(LEAD, "那四份呢？", [], None).get("buying", {})
    try:
        ask(LEAD, "那四份呢？", history, context)
    except HTTPError as error:
        assert error.code == 400 and "范围" in json.loads(error.read())["error"]
    else:
        raise AssertionError("Context survived a SKU change")
    assert post("availability", {"ids": list(initial_stock)})["stock"] == initial_stock
    print(f"{turns} consultation turns passed across budget changes, unit changes, topic changes and stale contexts")


if __name__ == "__main__":
    main()
