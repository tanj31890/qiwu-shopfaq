"""Check follow-ups against the most recent live same-SKU budget comparison."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


SKU = "RETAIL-primary-43821397573691"
ROOT = "同尺码，哪些颜色够买十二件？"
UNIT = ROOT + "单价低于1元的有哪些？"
SUBTOTAL = ROOT + "买三件小计不超过1元的有哪些？"


def verify(origin, *, baseline=False):
    def read(path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        with urlopen(Request(origin + path, data, {"Content-Type": "application/json"}), timeout=45) as reply:
            return json.load(reply)

    def ask(question, last=None, *, sku=SKU, history=None):
        if history is None:
            history = [last[0]] if last else []
        response = read("/api/store/consult", dict(sku=sku, quantity=1, question=question,
                        history=history, catalogue_context=last[1]["catalogue_context"] if last else None))
        return question, response

    catalogue = read("/api/store/catalogue")["products"]
    family = next(product["variants"] for product in catalogue if any(row["id"] == SKU for row in product["variants"]))
    selected = next(row for row in family if row["id"] == SKU)
    stocks = read("/api/store/availability", {"ids": [row["id"] for row in family]})["stock"]
    prices = {row["id"]: row["price_cents"] for row in family if stocks[row["id"]] >= 12
              and row["attributes"] == {**selected["attributes"], "颜色": row["attributes"]["颜色"]}}
    assert len(prices) >= 2, prices
    smallest = min(prices.values())
    amount = f"{smallest // 100}.{smallest % 100:02d}"
    unit, subtotal = ask(UNIT), ask(SUBTOTAL)
    stock = ask(ROOT)
    cheapest = ask("这些颜色里哪种最便宜？", stock)
    cases = []

    def check(turn, basis, operator=None, limit=None):
        reply = turn[1]
        options = reply.get("stock_options", {})
        quantity = 3 if basis == "subtotal" else None
        match = (options.get("minimum") == 12 and options.get("quote_quantity") == quantity
                 and options.get("quote_options") and "buying" not in reply)
        predicate = dict(operator=operator, basis=basis, limit_cents=limit) if operator else None
        def qualifies(price):
            total = price * (quantity or 1)
            return limit is None or total < limit or (operator == "lte" and total == limit)
        expected = {sku: (price, stocks[sku], price * quantity if quantity else None)
                    for sku, price in prices.items() if qualifies(price)}
        actual = {row["sku"]: (row.get("unit_price_cents"), row["stock"], row.get("subtotal_cents"))
                  for row in options.get("choices", [])}
        cases.append((turn[0], bool(match and options.get("price_filter") == predicate and actual == expected), reply))

    check(unit, "unit", "lt", 100)
    check(subtotal, "subtotal", "lte", 100)
    check(ask("那上限改成180呢？", unit), "unit", "lt", 18000)
    updated = ask(f"那改成{amount}元呢？", unit)
    check(updated, "unit", "lt", smallest)
    check(ask(f"那不超过{amount}呢？", updated), "unit", "lte", smallest)
    check(ask("这些颜色的预算调到180元呢？", subtotal), "subtotal", "lte", 18000)
    check(ask("那180元呢？", subtotal), "subtotal", "lte", 18000)
    total = smallest * 3
    check(ask(f"小计上限改为￥{total // 100}.{total % 100:02d}呢？", subtotal),
          "subtotal", "lte", total)
    check(ask("先不设预算上限了", subtotal), "subtotal")
    check(ask("那取消价格限制呢？", unit), "unit")

    def no_filter(turn, *, clarify=False):
        reply = turn[1]
        ok = not reply.get("stock_options", {}).get("price_filter")
        if clarify:
            ok = ok and reply["mode"] == "clarify" and not reply.get("buying")
        cases.append((turn[0], ok, reply))

    for question in ("那180呢？", "那上限改成180美元呢？", "那上限改成180USD呢？",
                     "那上限改成180至200元呢？", "那上限改成180.999元呢？",
                     "那上限改成大约180元呢？", "这些尺码的预算调到180元呢？"):
        no_filter(ask(question, subtotal), clarify=True)
    no_filter(ask("那上限改成180呢？", stock))
    no_filter(ask("那上限改成180呢？", cheapest))
    no_filter(ask("那上限改成180呢？", subtotal, history=["刚才聊的是另一项"]))
    sibling = next(sku for sku in prices if sku != SKU)
    try:
        no_filter(ask("那上限改成180呢？", subtotal, sku=sibling))
    except HTTPError as error:
        reply = json.load(error)
        cases.append(("切换 SKU", error.code == 400 and "范围已经变化" in reply["error"], reply))
    no_filter(ask("那上限改成180呢？", ask("那取消价格限制呢？", subtotal)))
    current_price = ask("这件的价格是多少？", unit)
    cases.append((current_price[0], current_price[1].get("buying", {}).get("unit_price_cents") == selected["price_cents"],
                  current_price[1]))
    quantity_turn = ask("那改成3件呢？", subtotal)
    quantity_result = quantity_turn[1].get("stock_options", {})
    cases.append((quantity_turn[0], quantity_result.get("minimum") == 3 and not quantity_result.get("price_filter"),
                  quantity_turn[1]))
    no_filter(ask("运费改成180元了吗？", subtotal))
    for question, ok, reply in cases:
        if not ok:
            print(f"FAIL {question} {reply.get('mode')} {reply.get('message') or reply.get('error', '')} "
                  f"{reply.get('stock_options', {}).get('price_filter')}")
    passed = sum(ok for _, ok, _ in cases)
    print(f"Stock budget follow-ups {passed}/{len(cases)}")
    if not baseline:
        assert passed == len(cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    verify(args.origin.rstrip("/"), baseline=args.baseline)
