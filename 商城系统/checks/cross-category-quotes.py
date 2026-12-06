"""Compare shopper-facing quantity quotes with the current catalogue price in cents."""

import argparse
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen


def check(origin):
    with urlopen(origin + "/api/store/catalogue", timeout=30) as response:
        products = json.load(response)["products"]
    offers = {v["id"]: v for p in products for v in p["variants"]}
    tea = "RETAIL-rishi-47716193239290"
    puzzle = "RETAIL-eeboo-45853852205254"
    bag = "RETAIL-tombihn-47029448999101"
    unavailable = "RETAIL-tombihn-46275837591741"
    lead = "RETAIL-pentel-45346444083247"
    scenarios = [
        (tea, [("这款50克的，如果买两袋是多少钱？", 2), ("那三袋呢？", 3)]),
        (puzzle, [("我想买两盒同款拼图，要多少钱？", 2)]),
        (bag, [("一个多少钱？", 1), ("要是改成三个呢？", 3)]),
        (lead, [("不是问里面几根，我是想问两包一共多少钱。", 2)]),
        (unavailable, [("这个颜色如果买两件，一共多少钱？", 2)]),
        (tea, [("这款的库存还有多少？", "stock"), ("那三袋呢？", "no_total")]),
        (tea, [("两三袋大概多少钱？", "no_single_total")]),
    ]
    ids = sorted({sku for sku, _ in scenarios})
    availability = Request(origin + "/api/store/availability", json.dumps({"ids": ids}).encode(),
                           {"Content-Type": "application/json"})
    with urlopen(availability, timeout=30) as response:
        stocks = json.load(response)["stock"]
    results = []
    for sku, turns in scenarios:
        offer = offers[sku]
        scope = {"sku": sku, "quantity": min(1, offer["stock"]), "history": [], "catalogue_context": None}
        for question, expected in turns:
            request = Request(origin + "/api/store/consult", json.dumps({**scope, "question": question}).encode(),
                              {"Content-Type": "application/json"})
            for _ in range(30):
                with urlopen(request, timeout=90) as response:
                    reply = json.load(response)
                if not reply.get("model_preparing"):
                    break
                time.sleep(1)
            scope["history"].append(question)
            scope["catalogue_context"] = reply.get("catalogue_context")
            buying = reply.get("buying", {})
            unit = offer.get("price_cents")
            if expected == "stock":
                passed = buying.get("stock") == stocks[sku] and buying.get("subtotal_cents") is None
            elif isinstance(expected, str):
                passed = buying.get("subtotal_cents") is None
            else:
                passed = (buying.get("sku") == sku and buying.get("unit_price_cents") == unit and
                          buying.get("quote_quantity") == expected and buying.get("subtotal_cents") == unit * expected)
                if offer["stock"] == 0:
                    passed = passed and buying.get("stock") == 0
            results.append({"sku": sku, "question": question, "expected": expected, "passed": passed, "response": reply})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    results = check(args.origin.rstrip("/"))
    if args.record:
        args.record.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
    print(f"{sum(r['passed'] for r in results)}/{len(results)}", [r["question"] for r in results if not r["passed"]])
    raise SystemExit(int(not all(r["passed"] for r in results)))
