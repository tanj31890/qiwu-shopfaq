"""Check the private chat and ticket interfaces using fresh credentials and SQLite."""

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
RUNTIME = Path("work/v133-astra-compiled-source-runtime/shopfaq")


def load_runtime(release, temporary):
    if release is not None:
        sys.path.insert(0, str(release.resolve() / RUNTIME))
        return
    source = HERE.parents[1] / "v169-handoff-review-final" / RUNTIME
    sys.path.insert(0, str(HERE.parent))
    from private_ticket_read import patch_private_ticket_read

    name = "commerce_private_read.py"
    (temporary / name).write_bytes(patch_private_ticket_read((source / name).read_bytes()))
    sys.path[:0] = [str(temporary), str(HERE), str(source)]


def check_dispatch(state):
    from commerce_access import CustomerAccess
    from commerce_api import CommerceAPI
    from commerce_catalog import CommerceCatalog
    from commerce_errors import CommerceError
    from commerce_handoff import CommerceHandoff
    from engine import Shop
    from support import Tickets

    catalog = CommerceCatalog(Shop())
    queue = Tickets(state / "support.db")
    access = CustomerAccess(state / "access.db", catalog.customer_ids)
    api = CommerceAPI(catalog, None, access, None, CommerceHandoff(queue, catalog))
    tokens = {customer: "Bearer " + access.issue(customer)["token"] for customer in ("CUST002", "CUST001")}
    def request(path, payload=None, customer="CUST002", expected=200):
        authorization = tokens.get(customer)
        try:
            status, result = api.dispatch(
                "GET" if payload is None else "POST", urlsplit("/api/commerce/" + path),
                lambda: access.authenticate(authorization), None, lambda: payload, authorization,
            )
        except CommerceError as error:
            assert error.status == expected, (payload, error.status, expected)
            return error.code
        assert status == expected, (path, status, expected)
        return result

    return check(request, queue.resolve)


def check_http(release, state):
    from support import Tickets

    sys.path.insert(0, str(release / "work/v144-audit"))
    import replay144

    os.environ.update(HF_HUB_OFFLINE="1", CUDA_VISIBLE_DEVICES="-1")
    with replay144.service(release / "work/v169-runtime", state, None) as (origin, tokens):
        def request(path, payload=None, customer="CUST002", expected=200):
            status, response = replay144.call(origin, "/api/commerce/" + path, payload, tokens.get(customer))
            assert status == expected, (path, status, expected, response)
            return response if status < 400 else response["code"]

        db, = state.glob("*/support.sqlite3")
        return dict(check(request, Tickets(db, initialize=False).resolve), transport="loopback_http")


def check(request, resolve):
    lines = "support/order-line-tickets"
    orders = "support/tickets"

    def lookup(question, order=None, **kwargs):
        body = {"question": question}
        if order:
            body["order_id"] = order
        return request("chat", body, **kwargs)

    def ids(answer):
        return [row["id"] for row in answer["facts"]["tickets"]]

    issue = dict(order_id="CO-1002", line_id="L2", issue="shortage", summary="包内缺少数据线。",
                 confirmed=True, request_id="first")
    line_id = request(lines, issue, expected=201)["ticket"]["id"]
    sibling = request(lines, dict(issue, line_id="L1", request_id="sibling"), expected=201)["ticket"]["id"]
    other = request(lines, dict(issue, order_id="CO-1010", line_id="L1", request_id="other"),
                    expected=201)["ticket"]["id"]
    legacy = request(orders, dict(order_id="CO-1002", request_id="legacy", confirmed=True,
                                 summary="需要人工跟进订单。"), expected=201)["ticket"]["id"]
    assert set(ids(lookup("查我的工单进度"))) == {line_id, sibling, other, legacy}
    assert set(ids(lookup("查我的工单进度", "CO-1002"))) == {line_id, sibling, legacy}
    assert ids(lookup("查这单 L2 的工单进度", "CO-1002")) == [line_id]
    assert lookup("查 L1 的工单进度")["missing"] == ["order_id"]
    assert lookup("查我的工单进度", customer="CUST001")["facts"]["tickets"] == []
    question = "查工单 " + line_id
    assert lookup(question, customer="CUST001", expected=404) == "ticket_not_found"
    assert lookup(question, "CO-1010", expected=404) == "ticket_not_found"
    assert lookup(question, customer=None, expected=401) == "unauthorized"
    assert [row["id"] for row in request(orders)["tickets"]] == [legacy]
    assert {row["id"] for row in request(lines)["tickets"]} == {line_id, sibling, other}
    assert request(f"{orders}/{line_id}/cancel", {}, expected=404) == "ticket_not_found"
    assert request(f"{lines}/{legacy}/cancel", {}, expected=404) == "ticket_not_found"

    resolution = "已核实漏装，已安排模拟补寄。"
    resolve(line_id, resolution)
    answer = lookup(question)
    receipt, = answer["facts"]["tickets"]
    assert (receipt["line_id"], receipt["order_id"], receipt["product_id"], receipt["issue"]) == (
        "L2", "CO-1002", "SKU002", "shortage")
    assert receipt["resolution"] == resolution and resolution in answer["text"] and "L2" in answer["text"]
    follow = request(f"{lines}/{line_id}/follow-up", dict(request_id="follow", confirmed=True,
                     summary="请告知补寄单号。"), expected=201)["ticket"]["id"]
    request(f"{lines}/{follow}/cancel", {})
    answer = lookup("查我最新的工单", "CO-1002")
    row, = answer["facts"]["tickets"]
    assert row["id"] == follow and row["parent_id"] == line_id
    assert row["status"] == "cancelled" and "已撤销" in answer["text"]
    assert lookup(question)["facts"]["tickets"][0]["status"] == "resolved"
    return {"passed": True, "own_order_and_line": True, "foreign_and_anonymous_isolation": True,
            "legacy_list_and_cancellation": True, "resolution_and_followup": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, help="Verify source from an independently extracted application")
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        temp = Path(directory)
        load_runtime(args.release, temp)
        result = check_http(args.release.resolve(), temp) if args.release else check_dispatch(temp)
        print(json.dumps(result, ensure_ascii=False, indent=2))
