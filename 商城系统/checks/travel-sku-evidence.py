"""Verify that every travel variant cites its own product evidence on the public API."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    source = Path(__file__).resolve().parents[1] / "work/v169-recovery/travel-organizer-specs.json"
    expected = json.loads(source.read_bytes())
    with urlopen(origin + "/api/store/catalogue", timeout=30) as response:
        products = json.load(response)["products"]
    travel = [p for p in products if p["source_url"] in expected]
    assert {p["source_url"] for p in travel} == set(expected)
    checks = [(sku, field, value) for product in travel for sku in product["variants"]
              for field, value in expected[product["source_url"]].items()]

    def verify(check):
        sku, field, value = check
        payload = {"sku": sku["id"], "quantity": min(1, sku["stock"]), "field": field}
        request = Request(origin + "/api/store/proof", json.dumps(payload).encode(),
                          {"Content-Type": "application/json"})
        with urlopen(request, timeout=45) as response:
            result = json.load(response)
        claim = result["claim"]
        assert (claim["status"], claim["value"], claim["citations"]) == (
            "answered", value, [sku["id"]]), (payload, claim)
        assert [record["value"] for record in result["evidence"]] == [value], payload

    with ThreadPoolExecutor(max_workers=4) as workers:
        list(workers.map(verify, checks))
    print(f'{len(travel)} products, {sum(len(p["variants"]) for p in travel)} variants, '
          f'{len(checks)} verified source-specific answers')


if __name__ == "__main__":
    main()
