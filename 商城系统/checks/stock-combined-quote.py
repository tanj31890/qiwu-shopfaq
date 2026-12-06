"""Verify same-turn stock and per-variant quotes against current catalogue and inventory."""

import argparse
import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work" / "v169-recovery"))
from stock_options import available, combined_request


SHIRT = "RETAIL-primary-43821397573691"
MATCHING_SHIRT = "RETAIL-primary-43821397868603"
BOTTLE = "SHOP-07-01-01"


def fixture():
    def offer(sku, colour, size, stock, price):
        return dict(id=sku, attributes={"颜色": colour, "尺码": size}, stock=stock, price_cents=price)

    selected = offer("selected", "白", "S", 8, 9999)
    family = [selected, offer("blue", "蓝", "S", 8, 1280), offer("green", "绿", "S", 7, 1975),
              offer("black", "黑", "S", 5, None), offer("red", "红", "S", 7, 1950),
              offer("wrong-size", "灰", "M", 10, 1720)]
    query, _, _ = combined_request("同尺码还有哪些颜色够买五件？各买三件多少钱？", selected["attributes"])
    reserved = {"blue": 3, "red": 3}
    options = available(query, selected, family, reserved, 0, priced=True)
    assert (options["minimum"], options["quote_quantity"]) == (5, 3), options
    assert options["choices"] == [
        {"sku": "blue", "stock": 5, "unit_price_cents": 1280, "subtotal_cents": 3840},
        {"sku": "green", "stock": 7, "unit_price_cents": 1975, "subtotal_cents": 5925},
        {"sku": "black", "stock": 5},
    ], options
    options = available(query, selected, family, reserved, 0)
    assert "quote_options" not in options and all("unit_price_cents" not in row for row in options["choices"]), options


def storefront(origin, baseline=False):
    def read(path, payload=None):
        data = None if payload is None else json.dumps(payload).encode()
        with urlopen(Request(origin + path, data, {"Content-Type": "application/json"}), timeout=60) as response:
            return json.load(response)

    def ask(sku, question, quantity=0, prior=None, previous=None):
        return read("/api/store/consult", dict(sku=sku, quantity=quantity, question=question,
                    history=[prior] if prior else [], catalogue_context=previous["catalogue_context"] if previous else None))

    products = read("/api/store/catalogue")["products"]
    families = {row["id"]: product["variants"] for product in products
                for row in product["variants"] if row["id"] in (SHIRT, BOTTLE)}
    stocks = read("/api/store/availability", {"ids": sorted({row["id"] for family in families.values()
                                                           for row in family})})["stock"]

    def verify(reply, sku, axis, minimum, other, count):
        options = reply["stock_options"]
        assert (options["axis"], options["minimum"], options["other_only"], options.get("quote_quantity")) == (
            axis, minimum, other, count), options
        assert options["quote_options"] is True and options["supported"] is True, options
        assert not reply.get("buying", {}).keys() & {"unit_price_cents", "subtotal_cents", "stock"}, reply
        family = families[sku]
        attrs = next(row["attributes"] for row in family if row["id"] == sku)
        expected = {}
        for row in family:
            key = row["id"]
            variant = row["attributes"]
            if variant != {**attrs, axis: variant[axis]} or (other and variant[axis] == attrs[axis]):
                continue
            if stocks[key] < minimum:
                continue
            expected[key] = {"sku": key, "stock": stocks[key], "unit_price_cents": row["price_cents"]}
            if count is not None:
                expected[key]["subtotal_cents"] = row["price_cents"] * count
        assert {row["sku"]: row for row in options["choices"]} == expected, (options, expected)

    combined = "同尺码还有什么颜色有货，各多少钱？"
    cases = [
        (combined, SHIRT, "颜色", 1, True, None, 0),
        ("同尺码，哪些颜色够买十二件？每种买三件多少钱？", SHIRT, "颜色", 12, False, 3, 0),
        ("同颜色还有哪些尺码有货，它们分别多少钱？", SHIRT, "尺码", 1, True, None, 0),
        ("哪些颜色有货分别什么价？", SHIRT, "颜色", 4, False, None, 4),
        ("哪些颜色有货，每种买十三件一共多少钱？", SHIRT, "颜色", 13, False, 13, 0),
        ("这款哪些容量有货？每种容量的售价是多少？", BOTTLE, "容量", 1, False, None, 0),
        ("我想买十件，这款哪些容量有货？每款单价是多少？", BOTTLE, "容量", 10, False, None, 0),
        ("这款哪些容量有货，按刚才的数量分别多少钱？", BOTTLE, "容量", 1, False, None, 0),
    ]
    if baseline:
        for question, sku, _, _, _, _, quantity in cases:
            reply = ask(sku, question, quantity)
            print(question, reply["mode"], reply.get("buying"))
        return
    for question, sku, axis, minimum, other, count, quantity in cases:
        reply = ask(sku, question, quantity)
        verify(reply, sku, axis, minimum, other, count)
        if "刚才" in question:
            assert "件数" in reply["message"], reply

    for question in ("哪些颜色有货，多少钱？", "哪些颜色有货，这些颜色买两件一共多少钱？",
                     "哪些颜色有货，各买三到五件多少钱？", "哪些颜色有货，这些尺码各多少钱？"):
        reply = ask(SHIRT, question)
        assert "buying" not in reply and "quote_options" not in reply["stock_options"], reply
        assert all("unit_price_cents" not in row for row in reply["stock_options"]["choices"]), reply

    price_only = ask(SHIRT, "哪些颜色有货？现在这个颜色单价多少钱？")
    assert price_only["buying"]["sku"] == SHIRT and "stock_options" not in price_only, price_only
    named = ask(SHIRT, "同尺码哪些颜色有货，navy-forest-plaid 3码多少钱？")
    assert named["offer_switch"]["sku"] == MATCHING_SHIRT and "buying" not in named, named
    material = ask(SHIRT, "哪些颜色有货，各多少钱，什么材质？")
    verify(material, SHIRT, "颜色", 1, False, None)
    assert material.get("recommendation", {}).get("fields") == ["品牌页标示成分"], material
    invoice = ask(SHIRT, "哪些颜色有货，各多少钱，可以开票吗？")
    verify(invoice, SHIRT, "颜色", 1, False, None)
    assert invoice["buying"]["invoice"] is True, invoice
    previous = ask(SHIRT, cases[1][0])
    repeated = ask(SHIRT, "这些颜色按刚才的数量各多少钱？", prior=cases[1][0], previous=previous)
    verify(repeated, SHIRT, "颜色", 12, False, 3)
    preserved = ask(SHIRT, "改买两件还有吗？", prior=combined, previous=ask(SHIRT, combined))
    assert preserved["stock_options"]["other_only"] and preserved["stock_options"]["minimum"] == 2, preserved
    print("18 same-turn stock, per-variant quote and scope cases passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    if not args.baseline:
        fixture()
    storefront(args.origin.rstrip("/"), args.baseline)
