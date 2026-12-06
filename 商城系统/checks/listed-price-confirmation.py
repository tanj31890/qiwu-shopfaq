"""Check shoppers' quoted prices against the currently selected offer."""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    sku = "SHOP-04-01-01"
    origin = args.origin.rstrip("/")
    with urlopen(origin + "/api/store/catalogue", timeout=30) as response:
        products = json.load(response)["products"]
    price = next(v["price_cents"] for p in products for v in p["variants"] if v["id"] == sku)
    cases = [
        ("这一瓶是28块钱吗？", 1, True), ("这个一瓶是25元吧？", 1, False),
        ("一瓶28块对吗？", 1, True), ("两瓶是50元，对吗？", 2, False),
        ("两瓶五十六块钱吗？", 2, True), ("每瓶是31元吧？", 1, False),
        ("请问这个是27.99元吗？", 1, False), ("28元吗？", 1, True), ("每份28块吗？", 1, True),
        ("25元是运费吗？", None, None), ("100元的优惠券能用吗？", None, None),
        ("我出25元卖吗？", None, None), ("这瓶是25美元吗？", None, None),
        ("我购买的另一款是28元吧？", None, None),
    ]
    results = []
    for question, count, agrees in cases:
        payload = dict(sku=sku, question=question, quantity=1, history=[], catalogue_context=None)
        req = Request(origin + "/api/store/consult", json.dumps(payload).encode(), {"Content-Type": "application/json"})
        with urlopen(req, timeout=60) as response:
            reply = json.load(response)
        buying = reply.get("buying", {})
        answer = reply.get("qualification", "")
        if count is None:
            passed = "unit_price_cents" not in buying and not answer.startswith(("对，", "按当前标价，"))
        else:
            total = count * price
            passed = (buying.get("sku") == sku and buying.get("unit_price_cents") == price
                      and buying.get("subtotal_cents", price) == total and answer.startswith("对，") == agrees
                      and f"{total // 100}.{total % 100:02d} 元" in answer)
        results.append(dict(question=question, passed=passed, answer=answer, buying=buying))
    if args.record:
        args.record.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
    errors = [r for r in results if not r["passed"]]
    print(f"{len(results)-len(errors)}/{len(results)}", errors)
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
