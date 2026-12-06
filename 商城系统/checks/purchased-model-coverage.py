"""Score new purchased-item questions across both example customers over loopback HTTP."""

import argparse
import csv
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
import json
import os
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlparse


HERE = Path(__file__).resolve().parent
PANEL = HERE / "purchased-model-coverage-panel.tsv"
PANEL_SHA256 = "cbd1f46fdf44e1b8564de3020640f2da3f2bdfb95e593eb77526fda66b7fcce2"
ORDERS = {"demo-01": ("CO-1101", "CO-1103", "CO-1105"),
          "demo-02": ("CO-1102", "CO-1104", "CO-1106")}
SNAPSHOT_KEYS = ("line_id", "product_id", "quantity", "paid_unit_cents", "purchase")


def digest(data):
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf8")).hexdigest()


def coverage_verdict(judge, case, response):
    verdict = judge(case, response)
    answer = response.get("product_answer") or {}
    if verdict == "wrong_answer" and answer.get("method") == "clarify" and answer.get("text"):
        return "explicit_abstain"
    return verdict


def check_rubric(judge):
    """Verify that the same answer changes status when the requested field changes."""
    scope = dict(order_id="CO-1103", line_id="L2")
    known = dict(order="CO-1103", line="L2", field="船体外宽", need=["18厘米"])
    unknown = dict(known, field="-", need=[])
    fact = dict(scope=scope, product_answer=dict(
        field="船体外宽", method="model", text="该版本的船体外宽为18厘米。"))
    clarifying = dict(scope=scope, product_answer=dict(
        method="clarify", text="该规格的成交资料没有列明船体高度。"))
    choice_request = dict(scope=scope, product_answer=dict(
        method="clarify", text="想核对哪项成交规格？"))
    assert judge(known, fact) == "correct"
    assert judge(unknown, fact) == "wrong_answer"
    assert judge(unknown, clarifying) == "explicit_abstain"
    assert judge(unknown, choice_request) == "explicit_abstain"
    assert judge(unknown, dict(scope=scope, product_fields=["船体外宽"])) == "implicit_abstain"
    assert judge(unknown, dict(scope=scope, intent="settlement")) == "misrouted"
    assert judge(known, dict(fact, scope=dict(scope, line_id="L1"))) == "scope_error"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    parsed = urlparse(origin)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"} or parsed.path:
        parser.error("Use the loopback HTTP origin of the course server.")
    spec = spec_from_file_location("purchased_model_impact", HERE / "purchased-model-impact.py")
    shared = module_from_spec(spec)
    spec.loader.exec_module(shared)
    def judge(case, response):
        return coverage_verdict(shared.judge, case, response)

    check_rubric(judge)
    frozen = PANEL.read_bytes()
    if sha256(frozen).hexdigest() != PANEL_SHA256:
        raise RuntimeError("Frozen coverage panel changed")
    account_for_order = {order: account for account, orders in ORDERS.items() for order in orders}
    cases = [
        dict(id=f"C{index:02d}", group=row[0], order=row[1], line=row[2], question=row[3],
             field=row[4], need=row[5].split("|") if len(row) == 6 else [], account=account_for_order[row[1]])
        for index, row in enumerate(csv.reader(StringIO(frozen.decode("utf8")), delimiter="\t"))
        if row and not row[0].startswith("#")
    ]

    status_before, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    expires = monotonic() + 180
    while status_before["enabled"] and not status_before["ready"]:
        if monotonic() >= expires:
            raise RuntimeError("The purchased-item model is still loading.")
        sleep(1)
        status_before, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    context = "/api/commerce/after-sales/order-context/"
    tokens = {}
    snapshot = {}
    for account, orders in ORDERS.items():
        token = os.environ.get(f"SHOPFAQ_EVAL_TOKEN_{account[-2:]}")
        if not token:
            login, _ = shared.call(origin, "/api/store/demo-login", {"account": account})
            token = login["token"]
        tokens[account] = token
        foreign = next(order for order, owner in account_for_order.items() if owner != account)
        try:
            shared.call(origin, context + foreign, token=token)
        except HTTPError as error:
            if error.code != 404:
                raise
        else:
            raise RuntimeError(f"{account} can read a foreign example order")
        snapshot[account] = {}
        for order in orders:
            data, _ = shared.call(origin, context + order, token=token)
            snapshot[account][order] = [{key: line.get(key) for key in SNAPSHOT_KEYS} for line in data["lines"]]
    for case in cases:
        lines = snapshot[case["account"]][case["order"]]
        line = next(item for item in lines if item["line_id"] == case["line"])
        if case["field"] != "-" and case["field"] not in line["purchase"].get("fields", {}):
            raise RuntimeError(f"{case['id']} expected field absent from purchased snapshot")

    rows = []
    result = dict(origin=origin, access_isolation_verified=True, panel_sha256=PANEL_SHA256,
                  purchased_snapshot_sha256=digest(snapshot),
                  snapshot_by_account={account: digest(data) for account, data in snapshot.items()},
                  model_status_before=status_before, rows=rows, complete=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        payload = dict(order_id=case["order"], line_id=case["line"], question=case["question"],
                       multiple=True, line_navigation=True, plan_queries=True, cross_orders=True,
                       explain=True, product_answers=True)
        response, elapsed = shared.call(origin, shared.PRODUCT_ENDPOINT, payload, tokens[case["account"]])
        if response.get("product_model_preparing"):
            raise RuntimeError("The model was unavailable during evaluation.")
        rows.append(dict(case=case, response=response, ms=elapsed, verdict=judge(case, response)))
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    status_after, _ = shared.call(origin, shared.STATUS_ENDPOINT)
    if status_after != status_before:
        raise RuntimeError("The model mode changed during evaluation.")
    result.update(complete=True, model_status_after=status_after,
                  summary=shared.summarize(rows),
                  summary_by_account={
                      account: shared.summarize([r for r in rows if r["case"]["account"] == account])
                      for account in ORDERS
                  })
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(dict(purchased_snapshot_sha256=result["purchased_snapshot_sha256"], **result["summary"]),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
