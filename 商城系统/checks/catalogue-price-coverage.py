"""Exercise the same public quantity quote on an actual SKU from each priced category."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    base = args.origin.rstrip("/") + "/api/store"
    with urlopen(base + "/catalogue", timeout=30) as response:
        products = json.load(response)["products"]
    samples = {}
    for product in products:
        category = product["category"]
        for variant in product["variants"]:
            if not isinstance(variant.get("price_cents"), int):
                continue
            if category not in samples or (samples[category]["stock"] < 2 <= variant["stock"]):
                samples[category] = variant
    if not samples:
        raise ValueError("No priced categories available")

    def probe(item):
        category, variant = item
        question = "这款买两件一共多少钱？"
        body = {"sku": variant["id"], "quantity": min(variant["stock"], 1), "question": question,
                "history": [], "catalogue_context": None}
        request = Request(base + "/consult", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urlopen(request, timeout=60) as response:
            quote = json.load(response).get("buying", {})
        passed = (quote.get("sku"), quote.get("quote_quantity"), quote.get("unit_price_cents"),
                  quote.get("subtotal_cents")) == (variant["id"], 2, variant["price_cents"], 2 * variant["price_cents"])
        return {"category": category, "sku": variant["id"], "passed": passed, "unit_price_cents": variant["price_cents"],
                "quoted_subtotal_cents": quote.get("subtotal_cents")}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(probe, sorted(samples.items())))
    if args.record:
        args.record.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
    failures = [r["category"] for r in results if not r["passed"]]
    print(f"{len(results)-len(failures)}/{len(results)} priced categories; failures: {failures[:12]}")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
