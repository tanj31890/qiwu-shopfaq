"""Verify same-product price comparisons against current SKU inventory and catalogue prices."""

import argparse
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work" / "v169-recovery"))
from stock_options import available, comparison_message, comparison_request


SHIRT = "RETAIL-primary-43821397573691"
ROOT = "同尺码，哪些颜色够买十二件？每种买三件多少钱？"


def fixture():
    def offer(sku, colour, stock, price, size="S"):
        return dict(id=sku, attributes={"颜色": colour, "尺码": size}, stock=stock, price_cents=price)

    selected = offer("selected", "白", 15, 798)
    family = [selected, offer("blue", "蓝", 10, 1280), offer("green", "绿", 9, 1975),
              offer("black", "黑", 8, None), offer("red", "红", 8, 799),
              offer("wrong-size", "灰", 8, 530, size="M")]
    base = dict(axis="颜色", other_only=True, fixed_axes=["尺码"], requested_quantity=8)
    reserved = {"blue": 2, "red": 1}
    for question, count, skus in [
        ("这些颜色里哪种最便宜？", None, ["blue"]),
        ("这些颜色里买三件小计不超过59.25元的有哪些？", 3, ["blue", "green"]),
        ("哪些颜色买三件小计低于59.25元？", 3, ["blue"]),
        ("这些颜色里哪种买九件不超过200元？", 9, ["green"]),
    ]:
        query = comparison_request(question, base)
        assert query and "price_filter" in query, query
        result = available(query, selected, family, reserved, 0, priced=True)
        assert [choice["sku"] for choice in result["choices"]] == skus, result
        assert result.get("quote_quantity") == count and result["minimum"] == max(8, count or 0), result
        assert result.get("unpriced_count", 0) == (0 if count == 9 else 1), result
        assert all(choice["unit_price_cents"] in (1280, 1975) for choice in result["choices"]), result
        if count:
            assert all(choice["subtotal_cents"] == count * choice["unit_price_cents"]
                       for choice in result["choices"]), result
        else:
            assert "按已标价的备选" in comparison_message(result), result
    packed = {**family[1], "attributes": {**family[1]["attributes"], "包装规格": "10 袋"}}
    packed_current = {**selected, "attributes": {**selected["attributes"], "包装规格": "10 袋"}}
    query = comparison_request("这些颜色每袋不超过20元的有哪些？", base)
    result = available(query, packed_current, [packed], reserved, 0, priced=True)
    assert not result["choices"] and "按整份销售" in result["price_scope_message"], result


def storefront(origin):
    def read(path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        with urlopen(Request(origin + path, data, {"Content-Type": "application/json"}), timeout=60) as reply:
            return json.load(reply)

    def ask(question, prior=None, previous=None, quantity=0):
        return read("/api/store/consult", dict(sku=SHIRT, quantity=quantity, question=question,
                    history=[prior] if prior else [], catalogue_context=previous["catalogue_context"] if previous else None))

    catalogue = read("/api/store/catalogue")["products"]
    family = next(product["variants"] for product in catalogue if any(row["id"] == SHIRT for row in product["variants"]))
    stocks = read("/api/store/availability", {"ids": [row["id"] for row in family]})["stock"]
    selected = next(row for row in family if row["id"] == SHIRT)
    attrs = selected["attributes"]
    prior = ask(ROOT)
    qualified = {row["id"]: row["price_cents"] for row in family
                 if row["attributes"] == {**attrs, "颜色": row["attributes"]["颜色"]} and stocks[row["id"]] >= 12}
    assert len(qualified) >= 2, qualified
    lowest = min(qualified.values())
    amount = f"{lowest // 100}.{lowest % 100:02d}元"

    def verify(reply, basis, operator, *, limit=None, count=None):
        options = reply["stock_options"]
        expected = dict(basis=basis, operator=operator)
        if limit is not None:
            expected["limit_cents"] = limit
        assert options["price_filter"] == expected and options["minimum"] == 12, options
        assert options.get("quote_quantity") == count and "buying" not in reply, reply
        def qualifies(price):
            cost = price * (count or 1)
            if operator == "cheapest":
                return price == lowest
            return cost < limit if operator == "lt" else cost <= limit
        expected_rows = {sku: (price, stocks[sku]) for sku, price in qualified.items() if qualifies(price)}
        assert {row["sku"]: (row["unit_price_cents"], row["stock"]) for row in options["choices"]} == expected_rows, options
        if count:
            assert all(row["subtotal_cents"] == row["unit_price_cents"] * count for row in options["choices"]), options

    cheapest = ask("这些颜色里哪种最便宜？", ROOT, prior)
    verify(cheapest, "subtotal", "cheapest", count=3)
    verify(ask(f"这些颜色里单价不超过{amount}的有哪些？", ROOT, prior), "unit", "lte", limit=lowest)
    verify(ask(f"这些颜色里单价低于{amount}的有哪些？", ROOT, prior), "unit", "lt", limit=lowest)
    verify(ask("这些颜色里单价不超过200的有哪些？", ROOT, prior), "unit", "lte", limit=20000)
    verify(ask(f"这些颜色里单价低于{amount[:-1]}的有哪些？", ROOT, prior),
           "unit", "lt", limit=lowest)
    previous = "同尺码哪些颜色有货？"
    verify(ask("这些颜色里哪种最便宜？", previous, ask(previous, quantity=12), quantity=1), "unit", "cheapest")
    cap = lowest * 3
    total = f"{cap // 100}.{cap % 100:02d}元"
    verify(ask(f"这些颜色里哪种买三件不超过{total}？", ROOT, prior), "subtotal", "lte", limit=cap, count=3)
    verify(ask(f"这些颜色里小计不超过{total[:-1]}的有哪些？", ROOT, prior),
           "subtotal", "lte", limit=cap, count=3)
    verify(ask(f"同尺码，哪些颜色够买十二件？买三件小计不超过{total}的有哪些？"),
           "subtotal", "lte", limit=cap, count=3)

    for question in (f"这些颜色里预算{total}的有哪些？", "这些颜色里预算200的有哪些？",
                     "备选单价不超过200到300的有哪些？", "备选单价不超过199.999的有哪些？",
                     "备选单价不超过200，300的有哪些？", "备选单价不超过200USD的有哪些？",
                     "备选单价折后不超过200的有哪些？", "备选单价和小计不超过200的有哪些？",
                     "这些颜色里单价200至300元的有哪些？", "这些颜色里折后不超过200元的有哪些？",
                     "这些备选尺码里哪种最便宜？"):
        reply = ask(question, ROOT, prior)
        assert reply["mode"] == "clarify" and reply["message"], reply
        assert "stock_options" not in reply and "buying" not in reply, reply
    isolated = ask("这些颜色里哪种最便宜？")
    assert isolated["mode"] == "clarify" and "buying" not in isolated, isolated


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?")
    args = parser.parse_args()
    fixture()
    if args.origin:
        storefront(args.origin.rstrip("/"))
    print("Stock and price comparison cases passed.")
