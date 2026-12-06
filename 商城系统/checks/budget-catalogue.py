"""Cross-check customer budgets against listed prices and current stock across categories."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from urllib.request import Request, urlopen


def run(origin, with_reserve=False):
    base = origin.rstrip("/") + "/api/store"

    def post(route, body):
        req = Request(base + "/" + route, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urlopen(req, timeout=60) as reply:
            return json.load(reply)

    with urlopen(base + "/catalogue", timeout=30) as reply:
        catalogue = json.load(reply)["products"]
    samples = {}
    for product in catalogue:
        category = product["category"]
        for sku in product["variants"]:
            if sku.get("price_cents") and category not in samples:
                samples[category] = sku
    ids = [v["id"] for v in samples.values()]
    stock = {}
    for offset in range(0, len(ids), 100):
        stock.update(post("availability", {"ids": ids[offset:offset + 100]})["stock"])

    def probe(entry):
        category, sku = entry
        unit = sku["price_cents"]
        # One cent short of a third full retail unit. A stock limit can lower the result further.
        cash = unit * 3 - 1
        amount = f"{cash // 100}.{cash % 100:02d}"
        question = f"预算{amount}元，这款最多能买几件？"
        if with_reserve:
            reserve = 1735
            total = cash + reserve
            question = f"我一共有{total // 100}.{total % 100:02d}元，留17.35元，这款最多能买几件？"
        quantity = min(stock[sku["id"]], 2)
        reply = post("consult", {"sku": sku["id"], "quantity": min(stock[sku["id"]], 1), "question": question,
                                 "history": [], "catalogue_context": None})
        buying = reply.get("buying", {})
        budget = buying.get("budget", {})
        expected = {"budget_cents": cash, "affordable_quantity": 2, "purchasable_quantity": quantity,
                    "remaining_cents": cash - quantity * unit}
        if with_reserve:
            expected.update(total_budget_cents=total, reserved_cents=reserve)
        passed = (buying.get("sku") == sku["id"] and buying.get("unit_price_cents") == unit and
                  buying.get("stock") == stock[sku["id"]] and all(budget.get(k) == v for k, v in expected.items()))
        return dict(category=category, sku=sku["id"], stock=stock[sku["id"]], expected=expected,
                    observed=budget, passed=passed)

    with ThreadPoolExecutor(max_workers=4) as workers:
        return list(workers.map(probe, sorted(samples.items())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    parser.add_argument("--reserve", action="store_true", help="reserve part of the total before quoting")
    args = parser.parse_args()
    rows = run(args.origin, args.reserve)
    if args.record:
        args.record.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
    failed = [r["category"] for r in rows if not r["passed"]]
    print(f"{len(rows)-len(failed)}/{len(rows)} priced categories; failures: {failed[:12]}")
    raise SystemExit(int(bool(failed) or not rows))
