"""Replay independent acknowledgement, ambiguity and SKU scope after a mixed shopping turn."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import time
from urllib.error import HTTPError


spec = spec_from_file_location("compound_shopper", Path(__file__).with_name("compound-shopper.py"))
shopper = module_from_spec(spec)
spec.loader.exec_module(shopper)


def cases():
    raw = Path(__file__).with_name("compound-followup-cases.json").read_bytes()
    assert sha256(raw).hexdigest() == "420660c42568332f440086a8439be4c79c473f0bb86ee2900e5c7a78f91f2c29"
    return json.loads(raw)


def expect_reply(result, expected, sku, price, stock):
    buying = result.get("buying", {})
    choices = result.get("history_options", [])
    problems = []
    if "price" in expected and (buying.get("sku"), buying.get("quote_quantity"), buying.get("subtotal_cents")) != (
            sku, expected["price"], price * expected["price"]):
        problems.append("subtotal")
    if "stock" in expected and (buying.get("sku"), buying.get("stock_request_quantity"), buying.get("stock")) != (
            sku, expected["stock"], stock):
        problems.append("stock")
    if "choices" in expected and (choices != expected["choices"] or buying or result.get("mode") != "reference_options"):
        problems.append("quantity choices")
    if expected.get("no_choices") and choices:
        problems.append("stale choices")
    if expected.get("no_purchase") and (buying or result.get("offer_switch") or result.get("offer_compare")):
        problems.append("unrequested quote or variant")
    if expected.get("has_parts") and not result.get("questions"):
        problems.append("no separate specification answer")
    reply_text = " ".join([result.get("message", ""), result.get("qualification", ""),
                           *(q.get("message", "") for q in result.get("questions", []))])
    if any(word not in reply_text for word in expected.get("text", [])):
        problems.append("missing explanation")
    if result.get("after_sales"):
        problems.append("incorrect after-sales")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("origin")
    ap.add_argument("output", type=Path)
    ap.add_argument("--require-pass", action="store_true")
    args = ap.parse_args()
    panel = cases()
    offers = {v["id"]: v for p in shopper.api(args.origin, "catalogue")["products"] for v in p["variants"]}
    ids = {expected.get("sku", case["sku"]) for case in panel for _, expected in case["turns"]}
    stocks = shopper.api(args.origin, "availability", {"ids": sorted(ids)})["stock"]

    def replay(case):
        sku, history, context = case["sku"], [], None
        rows = []
        for question, expected in case["turns"]:
            # The wire-level SKU control intentionally sends the old history to a different specification.
            sku = expected.get("sku", sku)
            try:
                for _ in range(75):
                    answer = shopper.api(args.origin, "consult", dict(sku=sku, quantity=1, question=question,
                        history=history, catalogue_context=context))
                    if not answer.get("model_preparing"):
                        break
                    time.sleep(1)
                else:
                    raise TimeoutError(question)
                problems = expect_reply(answer, expected, sku, offers[sku]["price_cents"], stocks[sku])
            except HTTPError as error:
                answer = json.load(error)
                problems = [] if error.code==400 and "sku" in expected and "范围" in answer.get("error", "") else [f"HTTP {error.code}"]
            rows.append(dict(id=case["id"], sku=sku, question=question, expected=expected, answer=answer, problems=problems))
            history.append(question)
            context=answer.get("catalogue_context")
        return rows

    with ThreadPoolExecutor(2) as workers:
        rows=[row for dialogue in workers.map(replay,panel) for row in dialogue]
    args.output.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
    for row in rows:
        if row["problems"]:
            print(row["id"], row["question"], row["problems"], flush=True)
    print(sum(not row["problems"] for row in rows),"/",len(rows),flush=True)
    if args.require_pass:
        assert not any(row["problems"] for row in rows)


if __name__ == "__main__":
    main()
