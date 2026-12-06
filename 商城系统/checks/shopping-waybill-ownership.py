"""Exercise waybill ownership across new-order dispatch, returns and exchanges."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
LOGISTICS = "/api/operator/store-logistics"
CARRIER = "中通快递"
OTHER_CARRIER = "顺丰速运"


def exercise(origin, key, manager_engine, shopper_engine, width, *, baseline):
    alice, bob = (store.customer(origin, account) for account in (1, 2))
    operator = {"X-ShopFAQ-Operator": key}
    first = store.order(origin, alice, [(store.SHIRT, 1), ("SIM-BAG-1", 1)])["id"]
    second = store.order(origin, bob, [(store.KIT, 2)])["id"]
    shared_number = "COLLISION-" + uuid4().hex[:11].upper()
    correct_outbound = "SHIP-" + uuid4().hex[:11].upper()
    return_number = "BACK-" + uuid4().hex[:11].upper()
    replacement_number = "EXCHANGE-" + uuid4().hex[:11].upper()

    def order(owner, order_id, expected=200):
        return store.call(origin, "/api/store/orders/detail?id=" + order_id, headers=owner, expected=expected).get("order")

    def advance(order_id, action, expected_stage, expected=200, **fields):
        return store.call(origin, LOGISTICS, {"order_id": order_id, "action": action,
                         "expected_stage": expected_stage, "request_id": str(uuid4()), **fields}, operator, expected)

    first_ship = {"order_id": first, "action": "ship", "expected_stage": "pending", "expected_revision": 0,
                  "request_id": str(uuid4()), "carrier": CARRIER, "tracking": shared_number}
    before = store.call(origin, LOGISTICS, first_ship, operator)["order"]
    assert store.call(origin, LOGISTICS, first_ship, operator)["order"]["shipment"] == before["shipment"]

    with manager_engine.launch() as managers, shopper_engine.launch() as shoppers:
        admin = managers.new_page(viewport={"width": width, "height": 920}, reduced_motion="reduce")
        buyer_width = 1440 if width == 320 else 320
        shopper_a, shopper_b = (shoppers.new_page(viewport={"width": buyer_width, "height": 920},
                                                reduced_motion="reduce") for _ in range(2))
        admin.goto(origin + "/operator", wait_until="networkidle")
        admin.locator("#operator-key").fill(key)
        admin.locator("#operator-unlock").click()
        admin.get_by_role("tab", name="物流管理", exact=True).click()
        admin.locator(f'#logistics-list [data-order-id="{second}"]').get_by_role("button", name="管理物流").click()
        editor = admin.locator("#logistics-editor")
        save = editor.locator("#logistics-save")
        input_carrier = editor.locator("#logistics-carrier")
        input_waybill = editor.locator("#logistics-tracking")
        status = editor.locator("#logistics-editor-status")
        editor.locator("#logistics-action").select_option("ship")
        input_carrier.fill(CARRIER)
        input_waybill.fill(shared_number.lower())
        save.click()
        if baseline:
            expect(status).to_contain_text("已保存")
            assert order(bob, second)["shipment"]["tracking"].upper() == shared_number
        else:
            expect(status).to_contain_text("运单已用于另一包裹")
            expect(status).not_to_contain_text(first)
            expect(editor.locator("#logistics-detail")).to_contain_text("待发货")
            assert order(bob, second)["stage"] == "pending"
            input_carrier.fill(OTHER_CARRIER)
            input_waybill.fill(shared_number)
            save.click()
            expect(status).to_contain_text("已保存")

        for page, label, oid in ((shopper_a, "一", first), (shopper_b, "二", second)):
            page.goto(origin + "/after-sales", wait_until="networkidle")
            page.get_by_role("button", name="登录顾客" + label, exact=True).click()
            page.locator(f'[data-order-id="{oid}"]').get_by_role("button", name="查看详情", exact=True).click()
        a_status = shopper_a.locator(".order-shipping-status")
        b_status = shopper_b.locator(".order-shipping-status")
        expect(a_status).to_contain_text(shared_number)
        expect(a_status).to_contain_text(CARRIER)
        expect(b_status).to_contain_text(shared_number.lower() if baseline else shared_number)
        expect(b_status).to_contain_text(CARRIER if baseline else OTHER_CARRIER)
        assert len(order(alice, first)["lines"]) == 2
        order(alice, second, expected=404)
        order(bob, first, expected=404)

        advance(second, "out_for_delivery", "shipped")
        store.call(origin, store.ORDERS + "/advance", {"order_id": second, "action": "receive"}, bob)

        def apply(kind, reason):
            result = store.call(origin, store.ORDERS + "/" + kind, {"order_id": second, "sku": store.KIT,
                                "quantity": 1, "reason": reason, "request": str(uuid4())}, bob)["order"]
            return next(record for record in result[kind+"s"] if record["reason"] == reason)

        def process(kind, record, action, expected=200, **fields):
            path = f"/api/operator/store-{kind}s/{record['id']}/transition"
            return store.call(origin, path, {"action": action, "expected_revision": record["revision"],
                             "request_id": str(uuid4()), "note": "核对本包裹。", **fields}, operator, expected).get("claim")

        def return_handoff(kind, record, carrier, number):
            result = store.call(origin, store.ORDERS + f"/{kind}-handoff", {"order_id": second, "claim_id": record["id"],
                                "request": str(uuid4()), "expected_revision": record["revision"], "mode": "courier",
                                "carrier": carrier, "tracking": number}, bob)["order"]
            return next(item for item in result[kind+"s"] if item["id"] == record["id"])

        claim = process("return", apply("return", "校验退件归属。"), "approve")
        declared = return_handoff("return", claim, CARRIER, shared_number)
        if baseline:
            received = process("return", declared, "receive", quantity_received=1)
            assert received["received_quantity"] == 1 and received["return_handoff"]["tracking"] == shared_number
        else:
            process("return", declared, "receive", expected=409, quantity_received=1)
            actual = next(record for record in order(bob, second)["returns"] if record["id"] == claim["id"])
            assert actual["received_quantity"] == 0 and actual["return_handoff"]["tracking"] == shared_number
            corrected = return_handoff("return", declared, CARRIER, return_number)
            received = process("return", corrected, "receive", quantity_received=1)
            assert received["received_quantity"] == 1
            advance(first, "tracking", "shipped", expected=409, carrier=CARRIER, tracking=return_number)
            assert order(alice, first)["shipment"]["tracking"] == shared_number

        exchange = process("exchange", apply("exchange", "校验换发归属。"), "approve", quality_verified=True)
        exchange = process("exchange", exchange, "receive", quantity_received=1)
        if baseline:
            sent = process("exchange", exchange, "dispatch_replacement", carrier=CARRIER, tracking=shared_number)
            assert sent["replacement_shipment"]["tracking"] == shared_number
            print(f"{manager_engine.name} {width}: one carrier/number accepted on two accounts, reverse receipt and replacement",
                  flush=True)
            return

        process("exchange", exchange, "dispatch_replacement", expected=409, carrier=CARRIER, tracking=shared_number)
        process("exchange", exchange, "dispatch_replacement", expected=409, carrier=CARRIER, tracking=return_number)
        own = process("exchange", exchange, "dispatch_replacement", carrier=CARRIER, tracking=replacement_number)
        advance(first, "tracking", "shipped", expected=409, carrier=CARRIER, tracking=replacement_number)
        advance(first, "tracking", "shipped", carrier=CARRIER, tracking=correct_outbound)
        process("exchange", own, "correct_replacement_tracking", expected=409, carrier=CARRIER,
                tracking=shared_number, previous_tracking=replacement_number, same_parcel_verified=True)
        assert order(alice, first)["shipment"]["tracking"] == correct_outbound
        b_order = order(bob, second)
        assert b_order["shipment"]["carrier"] == OTHER_CARRIER and b_order["shipment"]["tracking"] == shared_number
        assert b_order["returns"][0]["return_handoff"]["tracking"] == return_number
        assert b_order["exchanges"][0]["replacement_shipment"]["tracking"] == replacement_number

        advance(first, "out_for_delivery", "shipped")
        store.call(origin, store.ORDERS + "/advance", {"order_id": first, "action": "receive"}, alice)
        cross_return = store.call(origin, store.ORDERS + "/return", {"order_id": first, "sku": store.SHIRT,
                                  "quantity": 1, "reason": "核对另一账号已实收的退件号。", "request": str(uuid4())},
                                  alice)["order"]["returns"][0]
        cross_return = process("return", cross_return, "approve")
        cross_return = store.call(origin, store.ORDERS + "/return-handoff", {
            "order_id": first, "claim_id": cross_return["id"], "request": str(uuid4()),
            "expected_revision": cross_return["revision"], "mode": "courier", "carrier": CARRIER,
            "tracking": return_number,
        }, alice)["order"]["returns"][0]
        process("return", cross_return, "receive", expected=409, quantity_received=1)
        assert order(alice, first)["returns"][0]["received_quantity"] == 0
        for page in (admin, shopper_a, shopper_b):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(f"{manager_engine.name} {width}: cross-account, direction and historic waybill conflicts blocked; valid parcels preserved",
          flush=True)


def concurrent_dispatch(origin, key):
    operator = {"X-ShopFAQ-Operator": key}
    number = "RACE-" + uuid4().hex[:11].upper()
    order_ids = [store.order(origin, store.customer(origin, account), [(store.SHIRT,1)])["id"] for account in (1,2)]

    def dispatch(order_id):
        payload = {"order_id": order_id, "action": "ship", "expected_stage": "pending",
                   "request_id": str(uuid4()), "carrier": CARRIER, "tracking": number}
        return requests.post(origin + LOGISTICS, json=payload, headers=operator, timeout=20)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(dispatch, order_id) for order_id in order_ids]
        replies = [future.result() for future in futures]
    assert sorted(reply.status_code for reply in replies) == [200, 409]
    rejected = next(reply for reply in replies if reply.status_code == 409)
    assert not any(order_id in rejected.text for order_id in order_ids)
    print("simultaneous distinct dispatches sharing a carrier/waybill: one commit, one conflict", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    target = urlsplit(args.origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment):
        parser.error("This test writes orders. Use a disposable loopback store.")
    key = args.key_file.read_text(encoding="ascii").strip()
    with sync_playwright() as pw:
        for merchant, shopper, width in ((pw.webkit, pw.firefox, 320), (pw.firefox, pw.webkit, 1440)):
            exercise(args.origin, key, merchant, shopper, width, baseline=args.baseline)
    if not args.baseline:
        concurrent_dispatch(args.origin, key)
