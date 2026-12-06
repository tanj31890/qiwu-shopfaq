"""Check that a stock alternatives follow-up quotes the qualifying SKUs."""

import json
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work" / "v169-recovery"))
from stock_options import available, request, resume


def read(origin, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    with urlopen(Request(origin + path, data, {"Content-Type": "application/json"}), timeout=60) as response:
        return json.load(response)


def fixture():
    def offer(sku, colour, price, size="S"):
        return dict(id=sku, attributes={"颜色": colour, "尺码": size}, stock=8, price_cents=price)

    current = offer("white", "白", 9999)
    family = [
        current, offer("red", "红", 1250), offer("blue", "蓝", 2175),
        offer("black", "黑", None), offer("green", "绿", 6670),
        offer("large", "黄", 7770, "L"),
    ]
    root = "其他哪些颜色够买五件？"
    memo = dict(sku=current["id"], root=root, question=root, requested_quantity=5)
    query, _ = resume("这些备选按刚才的数量各多少钱？", memo, [root], current["id"], current["attributes"])
    held = {"red": 3, "green": 4}
    priced = available(query, current, family, held, 0, priced=True)
    assert priced["quote_options"] is True and priced["quote_quantity"] == 5 and priced["choices"] == [
        {"sku": "red", "stock": 5, "unit_price_cents": 1250, "subtotal_cents": 6250},
        {"sku": "blue", "stock": 8, "unit_price_cents": 2175, "subtotal_cents": 10875},
        {"sku": "black", "stock": 8},
    ], priced
    stock_only = available(query, current, family, held, 0)
    assert not {"quote_options", "quote_quantity"} & stock_only.keys() and stock_only["choices"] == [
        {"sku": "red", "stock": 5}, {"sku": "blue", "stock": 8}, {"sku": "black", "stock": 8},
    ], stock_only
    assert not request("哪些颜色有货，各多少钱？")


def storefront(origin):
    sku = "RETAIL-primary-43821397540923"
    another = "RETAIL-primary-43821397835835"
    family = next(p["variants"] for p in read(origin, "/api/store/catalogue")["products"]
                  if sku in {v["id"] for v in p["variants"]})
    variants = {v["id"]: v for v in family}
    selected = variants[sku]
    permitted = {v["id"] for v in family
                 if v["attributes"] == {**selected["attributes"], "颜色": v["attributes"]["颜色"]}}
    stocks = read(origin, "/api/store/availability", {"ids": sorted(permitted)})["stock"]

    def ask(question, previous=None, history=(), *, scope=sku):
        context = previous["catalogue_context"] if previous else None
        return read(origin, "/api/store/consult",
                    dict(sku=scope, quantity=0, question=question, history=list(history), catalogue_context=context))

    root = "同尺码，哪些颜色够买十二件？"
    first = ask(root)
    for question, threshold, count in (
        ("这些备选多少钱？", 12, None),
        ("这些颜色各多少钱？", 12, None),
        ("这些备选按刚才的数量各多少钱？", 12, 12),
        ("那这些颜色买三件各要多少钱？", 3, 3),
        ("这些备选各买三件多少钱？", 3, 3),
        ("每个备选规格买三件要多少钱？", 3, 3),
        ("每种颜色的单价是多少元？", 12, None),
        ("这些颜色每种买三件多少钱？", 3, 3),
        ("这些颜色买9999件分别多少钱？", 9999, 9999),
    ):
        reply = ask(question, first, [root])
        assert reply["mode"] == "stock_options" and "buying" not in reply, (question, reply)
        options = reply["stock_options"]
        assert options["quote_options"] is True and options["axis"] == "颜色", (question, options)
        assert options["minimum"] == threshold and options.get("quote_quantity") == count, (question, options)
        expected = {}
        for offer in permitted:
            if stocks[offer] >= threshold:
                price = variants[offer]["price_cents"]
                expected[offer] = {"sku": offer, "stock": stocks[offer], "unit_price_cents": price}
                if count is not None:
                    expected[offer]["subtotal_cents"] = price * count
        assert {v["sku"]: v for v in options["choices"]} == expected, (question, options, expected)

    for reply in (
        ask("这些备选多少钱？"),
        ask("这些备选多少钱？", first, ["刚才问的是颜色吗？"]),
        ask("这些尺码各多少钱？", first, [root]),
        ask("那这些颜色十二件一共多少钱？", first, [root]),
    ):
        assert reply["mode"] == "clarify" and "buying" not in reply and "stock_options" not in reply, reply
    try:
        reply = ask("这些备选多少钱？", first, [root], scope=another)
    except HTTPError as exc:
        assert exc.code == 400
    else:
        assert reply["mode"] == "clarify" and "stock_options" not in reply and "buying" not in reply, reply

    ambiguous = ask("那多少钱？", first, [root])
    assert "quote_options" not in ambiguous["stock_options"] and ambiguous["message"].startswith("请先选择") and all(
        "unit_price_cents" not in choice for choice in ambiguous["stock_options"]["choices"]
    ), ambiguous
    direct = ask("现在这个颜色买三件多少钱？", first, [root])["buying"]
    assert direct["sku"] == sku and direct["subtotal_cents"] == 3 * selected["price_cents"], direct
    uncounted = "同尺码，哪些颜色有货？"
    needs_count = ask("这些备选按刚才的数量各多少钱？", ask(uncounted), [uncounted])
    assert "件数" in needs_count["message"] and "quote_quantity" not in needs_count["stock_options"], needs_count
    print("17 stock follow-ups and selected-price safeguards passed; fixture prices and reservations verified.")


if __name__ == "__main__":
    fixture()
    storefront(sys.argv[1].rstrip("/"))
