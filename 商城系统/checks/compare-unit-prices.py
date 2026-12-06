"""Check price comparisons against independently specified SKU pack contents."""

import argparse
import json
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


TEA18 = "RETAIL-stashtea-17687341858885"
TEA16 = "RETAIL-stashtea-41626834665541"
CAN = "RETAIL-rishi-48776753348858"
JAR = "RETAIL-flybyjing-41358532116538"
PENCIL12 = "RETAIL-eeboo-45853848371398"
PENCIL25 = "RETAIL-eeboo-44672683344070"
LEAD36 = "RETAIL-pentel-45346444083247"
LEAD16 = "RETAIL-pentel-45823326781487"
SOAP1 = "RETAIL-simplehuman-46651849244803"
SOAP3 = "RETAIL-simplehuman-46651850031235"
MIXED = "RETAIL-partake-43267709108322"
POUND = "RETAIL-rishi-48705297580282"
QUARTER = "RETAIL-rishi-48705297613050"

# Each basis is (whole-pack cents, number of reference units in a pack).
TEAS = {TEA18: (1200, 18), TEA16: (600, 16)}
CASES = [
    ([TEA18, TEA16], "个茶包", TEAS),
    ([TEA16, CAN, TEA18], "个茶包", TEAS),
    ([TEA16, TEA18, MIXED], "个茶包", TEAS),
    ([TEA16], "个茶包", {TEA16: (600, 16)}),
    ([CAN, "RETAIL-rishi-47770421133562"], "罐", {CAN: (3400, 12), "RETAIL-rishi-47770421133562": (10300, 12)}),
    ([CAN, JAR], None, {}),
    ([JAR, "RETAIL-flybyjing-41358532149306"], "罐", {JAR: (12600, 2), "RETAIL-flybyjing-41358532149306": (12600, 3)}),
    ([PENCIL12, PENCIL25], "支", {PENCIL12: (6200, 12), PENCIL25: (9200, 25)}),
    ([LEAD36, LEAD16], "根", {LEAD36: (14500, 36), LEAD16: (8100, 16)}),
    ([PENCIL12, LEAD36], None, {}),
    ([PENCIL12, "RETAIL-pentel-45851876917295"], None, {}),
    ([SOAP1, SOAP3], "瓶", {SOAP1: (10200, 1), SOAP3: (10200, 3)}),
    ([SOAP3, "RETAIL-simplehuman-46651849801859"], None, {}),
    ([TEA16, "RETAIL-threebythree-45481830777132"], None, {}),
    ([MIXED], None, {}),
    ([POUND, QUARTER], "100克", {POUND: (9600, Fraction("4.5359237")), QUARTER: (9600, Fraction("4.5359237") / 4)}),
    (["SHOP-04-01-01", "SHOP-04-01-04"], "100毫升",
     {"SHOP-04-01-01": (2800, Fraction("1.8")), "SHOP-04-01-04": (2800, Fraction("2.5"))}),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    base = args.origin.rstrip("/") + "/api/store/"
    def post(payload, route="compare-unit-prices"):
        request = Request(base + route, json.dumps(payload).encode(), {"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=30) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)
    with urlopen(base + "catalogue", timeout=30) as response:
        catalogue_before = response.read()
    results = []
    for ids, unit, expected in CASES:
        status, reply = post({"ids": ids})
        assert status == 200 and reply["unit"] == unit and reply["items"].keys() == expected.keys(), (ids, reply)
        for sku, (price, count) in expected.items():
            row = reply["items"][sku]
            count = Fraction(count)
            cents = (Decimal(price * count.denominator) / count.numerator).quantize(Decimal(1), rounding=ROUND_HALF_UP)
            assert (row["pack_price_cents"] == price and Fraction(row["count"], row["scale"]) == count
                    and row["average_cents"] == int(cents)), (sku, row)
        results.append({"ids": ids, "reply": reply})
    invalid = [{}, {"ids": []}, {"ids": [TEA16, TEA16]}, {"ids": [TEA16, TEA18, CAN, JAR]},
               {"ids": "oops"}, {"ids": [None]}, {"ids": ["nonexistent"]}, {"ids": [CAN], "price": 1}]
    for payload in invalid:
        status, reply = post(payload)
        assert status == 400 and reply.get("error"), (payload, status, reply)
    switches = ["我想换成100克装，多少钱？", "换100克那袋，多少钱？", "改买100克那款，多少钱？",
                "我想换100克装，折合每100克多少钱？"]
    for question in switches + ["选的这包，每100克多少钱？", "我想换999克装，多少钱？"]:
        status, reply = post(dict(sku="SHOP-03-01-01", quantity=1, question=question, catalogue_context=None), "consult")
        target = reply.get("offer_switch", {}).get("sku")
        assert status == 200 and not reply.get("buying"), (question, reply)
        if question in switches:
            assert target == "SHOP-03-01-03" and "qualification" not in reply, (question, reply)
        elif "999" in question:
            assert target is None and reply["mode"] == "clarify" and "规格" in reply["message"], (question, reply)
        else:
            assert target is None and "每100克约 66.00 元" in reply["qualification"], (question, reply)
    with urlopen(base + "catalogue", timeout=30) as response:
        assert response.read() == catalogue_before, "the catalogue changed during read-only comparison"
    if args.record:
        args.record.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(results)} comparisons, {len(invalid)} rejected inputs, 6 rate/selection checks, catalogue preserved")


if __name__ == "__main__":
    main()
