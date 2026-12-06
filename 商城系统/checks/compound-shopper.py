"""Compare independent requests inside one shopper turn through the live consult contract."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen


def api(origin, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(f"{origin}/api/store/{path}", data, {"Content-Type": "application/json"})
    with urlopen(request, timeout=90) as response:
        return json.load(response)


def load_cases():
    raw = Path(__file__).with_name("compound-shopper-cases.json").read_bytes()
    assert sha256(raw).hexdigest() == "82711dc24acd2856369ab912962bf2167154aa6b6a4dfc19ae7e22382e2f3350"
    return json.loads(raw)


def ask(origin, case, *, selected_quantity=1):
    request = dict(sku=case["sku"], quantity=selected_quantity, question=case["question"],
                   history=[], catalogue_context=None)
    for _ in range(75):
        answer = api(origin, "consult", request)
        if not answer.get("model_preparing"):
            return answer
        time.sleep(1)
    raise TimeoutError(case["id"])


def contains(message, value):
    if value.isascii() and value.isdigit():
        return bool(re.search(rf"(?<!\d){value}(?!\d)", message))
    return value in message


def check(case, answer, offer, stock):
    buying = answer.get("buying", {})
    problems = []
    if "price_quantity" in case:
        quantity = case["price_quantity"]
        if (buying.get("sku"), buying.get("quote_quantity"), buying.get("subtotal_cents")) != (
                case["sku"], quantity, offer["price_cents"] * quantity):
            problems.append("price")
    if "stock_quantity" in case:
        if (buying.get("sku"), buying.get("stock_request_quantity"), buying.get("stock")) != (
                case["sku"], case["stock_quantity"], stock):
            problems.append("stock")
    if case.get("no_buying") and (buying or answer.get("offer_switch") or answer.get("offer_compare")):
        problems.append("wrong scope")
    if case.get("no_total") and buying.get("subtotal_cents") is not None:
        problems.append("unconfirmed quantity total")
    if target := case.get("switch_sku"):
        switch = answer.get("offer_switch", {})
        if switch.get("sku") != target or "两件" not in switch.get("question", "") or "长宽高" in switch.get("question", "") or buying:
            problems.append("switch")
    parts = case.get("parts", [case["part"]] if "part" in case else [])
    for part in parts:
        if not any((not part.get("field") or part["field"] in item["fields"])
                   and (not part.get("text") or contains(item.get("message", ""), part["text"]))
                   and (not part.get("unavailable") or not (item["fields"] or item["measurement_choices"]))
                   for item in answer.get("questions", [])):
            problems.append(part.get("field") or "unavailable")
    if answer.get("after_sales"):
        problems.append("unsolicited after-sales action")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("output", type=Path)
    parser.add_argument("--require-pass", action="store_true")
    args = parser.parse_args()
    cases = load_cases()
    offer_map = {v["id"]: v for product in api(args.origin, "catalogue")["products"] for v in product["variants"]}
    stocks = api(args.origin, "availability", {"ids": sorted({c["sku"] for c in cases})})["stock"]

    def run(case):
        answer = ask(args.origin, case)
        problems = check(case, answer, offer_map[case["sku"]], stocks[case["sku"]])
        return dict(**case, problems=problems, answer=answer)

    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(run, cases))
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
    print(f"{sum(not row['problems'] for row in results)}/{len(results)}", flush=True)
    for row in results:
        print(row["id"], row["problems"], flush=True)
    if args.require_pass:
        assert all(not row["problems"] for row in results)


if __name__ == "__main__":
    main()
