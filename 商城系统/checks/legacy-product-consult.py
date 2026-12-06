"""Smoke-test public consultation for catalogue variants filed under 更多商品."""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen


def fetch(url, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = Request(url, data, {"Content-Type": "application/json"})
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    base = args.origin.rstrip("/") + "/api/store"
    results = []
    for product in fetch(base + "/catalogue")["products"]:
        if product["category"] != "更多商品":
            continue
        for sku in product["variants"]:
            scope = dict(sku=sku["id"], quantity=min(sku["stock"], 1))
            field = sku["fields"][0]
            try:
                reply = fetch(base + "/consult", {**scope, "question": f"这款的{field}要怎么看？", "catalogue_context":None})
                proof = fetch(base + "/proof", {**scope, "field":field})
                ok = bool(reply.get("mode")) and proof["claim"]["status"] in ("answered", "conflict")
                results.append(dict(sku=sku["id"], field=field, ok=ok, mode=reply.get("mode"), claim=proof["claim"]["status"]))
            except (OSError, ValueError, KeyError) as error:
                results.append(dict(sku=sku["id"], field=field, ok=False, error=str(error)))
    if args.record:
        args.record.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
    print(f"{sum(r['ok'] for r in results)}/{len(results)} legacy variants returned consultation and evidence")
    return int(not results or any(not r["ok"] for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
