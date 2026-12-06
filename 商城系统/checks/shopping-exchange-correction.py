"""Verify correction and confirmation of an in-flight shopping exchange parcel."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
SKU = "SIM-BAG-1"
EXCHANGES = "/api/operator/store-exchanges"
NOTICES = "/api/store/orders/notifications"
CORRECTION = "correct_replacement_tracking"


def request(action, claim, **fields):
    return {"action": action, "note": "已按有效凭据核对。",
            "request_id": str(uuid4()), "expected_revision": claim["revision"], **fields}


def exercise(origin, key, merchant_engine, buyer_engine, width, *, baseline, used_tracking=None):
    customer = store.customer(origin, 1)
    merchant = {"X-ShopFAQ-Operator": key}
    order = store.order(origin, customer, [(SKU, 1)], received=True, key=key)
    order_id = order["id"]
    old_tracking = "OLD-" + uuid4().hex[:10].upper()
    new_tracking = "NEW-" + uuid4().hex[:10].upper()
    return_tracking = "BACK-" + uuid4().hex[:10].upper()
    initial = store.call(origin, store.ORDERS + "/exchange",
                         {"order_id": order_id, "request": str(uuid4()), "sku": SKU,
                          "quantity": 1, "reason": "原件有质量问题，申请换发。"}, customer)["order"]["exchanges"][0]
    claim_id = initial["id"]
    path = f"{EXCHANGES}/{claim_id}"
    transition = path + "/transition"

    def alter(body, status=200):
        return store.call(origin, transition, body, merchant, status).get("claim")

    def read():
        return store.call(origin, path, headers=merchant)["claim"]

    approved = alter(request("approve", initial, quality_verified=True))
    store.call(origin, store.ORDERS + "/exchange-handoff",
               {"order_id": order_id, "claim_id": claim_id, "request": str(uuid4()),
                "expected_revision": approved["revision"], "mode": "courier", "carrier": "中通快递",
                "tracking": return_tracking}, customer)
    received = alter(request("receive", read(), quantity_received=1))
    dispatched = alter(request("dispatch_replacement", received, carrier="中通快递", tracking=old_tracking))
    proposal = request(CORRECTION, dispatched, previous_tracking=old_tracking, same_parcel_verified=True,
                       carrier="顺丰速运", tracking=new_tracking)
    stock = store.call(origin, "/api/store/availability", {"ids": [SKU]})["stock"][SKU]

    with merchant_engine.launch() as managers, buyer_engine.launch() as buyers:
        seller = managers.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        buyer = buyers.new_page(viewport={"width": 1440 if width == 320 else 320, "height": 900},
                                reduced_motion="reduce")
        seller.goto(origin + "/operator", wait_until="networkidle")
        seller.locator("#operator-key").fill(key)
        seller.locator("#operator-unlock").click()
        seller.get_by_role("tab", name="待办与通知").click()
        task = seller.locator("#workbench-todos li").filter(has_text=order_id).filter(has_text="核对换发签收")
        task.get_by_role("button").click()
        panel = seller.locator("#claim-editor")
        expect(panel.locator("#claim-detail")).to_contain_text(old_tracking)
        action = panel.locator("#claim-action")
        option = action.locator(f'option[value="{CORRECTION}"]')
        if baseline:
            expect(option).to_have_count(0)
            alter(proposal, 400)
            assert read()["replacement_shipment"]["tracking"] == old_tracking
            print(f"{merchant_engine.name} {width}: shopping exchange waybill cannot be corrected", flush=True)
            return

        expect(option).to_have_count(1)
        store.call(origin, transition, proposal, customer, 403)
        alter({**proposal, "same_parcel_verified": False}, 400)
        alter({**proposal, "previous_tracking": new_tracking}, 409)
        alter({**proposal, "tracking": return_tracking}, 400)
        alter({**proposal, "tracking": old_tracking, "carrier": "中通快递"}, 409)
        if used_tracking:
            alter({**proposal, "tracking": used_tracking}, 400)
        assert read()["revision"] == dispatched["revision"]

        buyer.goto(origin + "/after-sales", wait_until="networkidle")
        buyer.get_by_role("button", name="登录顾客一", exact=True).click()
        buyer.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name="换货服务", exact=True).click()
        current = buyer.locator("#demo-store-service-" + claim_id + " .exchange-shipment")
        expect(current).to_contain_text(old_tracking)

        submissions = []

        def drop_correction(route):
            submissions.append(route.request.post_data_json)
            if len(submissions) == 1:
                assert route.fetch().ok
                route.abort()
            else:
                route.continue_()

        seller.route(origin + transition, drop_correction)
        action.select_option(CORRECTION)
        panel.locator("#claim-carrier").fill("顺丰速运")
        panel.locator("#claim-tracking").fill(new_tracking.lower())
        panel.locator("#claim-note").fill("已核实同一换发包裹，这里更正录入。")
        panel.locator("#claim-same-parcel").check()
        submit = panel.locator("#claim-submit")
        submit.click()
        expect(submit).to_have_text("按原操作重试")
        submit.click()
        expect(panel.locator("#claim-outcome")).to_contain_text("已更新申请")
        assert len(submissions) == 2 and submissions[0] == submissions[1]
        expect(panel.locator("#claim-detail")).to_contain_text(new_tracking)
        fixed = read()
        assert fixed["status"] == "replacement_shipped"
        assert fixed["replacement_shipment"] == {**dispatched["replacement_shipment"],
                                                  "carrier": "顺丰速运", "tracking": new_tracking}
        changes = [step for step in fixed["timeline"] if step["action"] == CORRECTION]
        assert len(changes) == 1 and changes[0]["previous_tracking"] == old_tracking
        assert changes[0]["previous_carrier"] == "中通快递" and changes[0]["carrier"] == "顺丰速运"
        assert changes[0]["tracking"] == new_tracking
        assert store.call(origin, "/api/store/availability", {"ids": [SKU]})["stock"][SKU] == stock
        order_api = f"/api/store/orders/detail?id={order_id}"
        other = store.customer(origin, 2)
        store.call(origin, order_api, headers=other, expected=404)
        assert not any(item["order_id"] == order_id for item in store.call(origin, NOTICES, headers=other)["notifications"])

        buyer.locator("#close-demo-detail").click()
        buyer.locator("#order-news summary").click()
        buyer.locator("#refresh-order-news").click()
        row = buyer.locator("#order-news-list li").filter(has_text="换发运单已更正").filter(has_text=order_id)
        expect(row).to_contain_text(new_tracking)
        row.get_by_role("button", name="查看详情", exact=True).click()
        record = buyer.locator("#demo-store-service-" + claim_id)
        expect(record).to_be_focused()
        expect(current.get_by_text("顺丰速运 · 运单 " + new_tracking, exact=True)).to_be_visible()
        expect(current.get_by_text("中通快递 · 运单 " + old_tracking, exact=True)).to_have_count(0)
        record.get_by_text("处理记录", exact=True).click()
        expect(record.locator(".exchange-timeline")).to_contain_text(f"{old_tracking} 已更正为 {new_tracking}")
        notices = [item for item in store.call(origin, NOTICES, headers=customer)["notifications"]
                   if item.get("record_id") == claim_id]
        assert len(notices) == 1 and "换发运单已更正" in notices[0]["title"]

        alter(request("confirm_replacement_delivery", dispatched, delivery_confirmed=True), 409)
        completed = alter(request("confirm_replacement_delivery", fixed, delivery_confirmed=True))
        assert completed["replacement_shipment"]["tracking"] == new_tracking
        assert completed["replacement_shipment"]["delivered_at"] and completed["status"] == "completed"
        assert alter(submissions[0])["revision"] == completed["revision"]
        alter(request(CORRECTION, completed, previous_tracking=new_tracking, same_parcel_verified=True,
                      carrier="中通快递", tracking=old_tracking), 409)
    print(f"{merchant_engine.name} {width}: correction, exact retry, buyer notice and signed tracking verified", flush=True)
    return new_tracking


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
        used_tracking = None
        for merchant, buyer, width in ((pw.webkit, pw.firefox, 320), (pw.firefox, pw.webkit, 1440)):
            used_tracking = exercise(args.origin, key, merchant, buyer, width, baseline=args.baseline,
                                     used_tracking=used_tracking)
