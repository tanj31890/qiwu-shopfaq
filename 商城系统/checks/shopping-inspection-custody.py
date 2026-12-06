"""Exercise live shopping inspection refusal, physical custody and released claim quantities."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import requests
from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
SKU = store.SHIRT
CUSTODY = "reconcile_custody"
WORKBENCH = "/api/operator/store-workbench"
NOTICES = "/api/store/orders/notifications"


def exercise(origin, key, merchant_engine, buyer_engine, width, kind, *, baseline):
    owner = store.customer(origin, 1)
    other = store.customer(origin, 2)
    operator = {"X-ShopFAQ-Operator": key}
    order_id = store.order(origin, owner, [(SKU, 3)], received=True, key=key)["id"]
    plural = kind + "s"
    label = "退货" if kind == "return" else "换货"
    order_path = "/api/store/orders/detail?id=" + order_id
    operator_path = f"/api/operator/store-{plural}"

    def apply(quantity, reason, expected=200):
        result = store.call(origin, store.ORDERS + "/" + kind, {
            "order_id": order_id, "sku": SKU, "quantity": quantity, "reason": reason, "request": str(uuid4()),
        }, owner, expected)
        if expected == 200:
            return next(claim for claim in result["order"][plural] if claim["reason"] == reason)
        return result

    initial = apply(3, "分批退回，仓库仅实收两件。")
    claim_id = initial["id"]
    transition = f"{operator_path}/{claim_id}/transition"

    def operation(name, record, **fields):
        return {"action": name, "expected_revision": record["revision"], "request_id": str(uuid4()),
                "note": "已核对退回实物。", **fields}

    def advance(name, record, expected=200, **fields):
        return store.call(origin, transition, operation(name, record, **fields), operator, expected).get("claim")

    def current_order_claim():
        result = store.call(origin, order_path, headers=owner)["order"]
        return next(claim for claim in result[plural] if claim["id"] == claim_id)

    def read():
        return store.call(origin, f"{operator_path}/{claim_id}", headers=operator)["claim"]

    def available():
        return store.call(origin, "/api/store/availability", {"ids": [SKU]})["stock"][SKU]

    def held_list():
        return store.call(origin, operator_path + "?status=custody_pending", headers=operator)["claims"]

    approved = advance("approve", initial, **({"quality_verified": True} if kind == "exchange" else {}))
    handoff = store.call(origin, store.ORDERS + f"/{kind}-handoff", {
        "order_id": order_id, "claim_id": claim_id, "request": str(uuid4()), "expected_revision": approved["revision"],
        "mode": "counter",
    }, owner)["order"][plural][0]
    partial = advance("receive", handoff, quantity_received=2)
    assert (partial["status"], partial["received_quantity"], partial["reserved_quantity"]) == ("approved", 2, 3)
    advance("reject", partial, expected=409)
    received = advance("finalize_receipt", partial, remaining_not_returning=True)
    inspection = advance("flag_dispute", received)
    assert inspection["status"] == "inspection_hold"
    assert "剩余可申请数量为 1" in apply(2, "先测试余件申请限制。", expected=409)["error"]

    with merchant_engine.launch() as managers, buyer_engine.launch() as buyers:
        seller = managers.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        buyer = buyers.new_page(viewport={"width": 1440 if width == 320 else 320, "height": 900},
                                reduced_motion="reduce")
        seller.goto(origin + "/operator", wait_until="networkidle")
        seller.locator("#operator-key").fill(key)
        seller.locator("#operator-unlock").click()
        seller.get_by_role("tab", name="待办与通知").click()
        task = seller.locator("#workbench-todos li").filter(has_text=claim_id[-8:])
        expect(task).to_contain_text("核实退回商品")
        task.get_by_role("button").click()
        panel = seller.locator("#claim-editor")
        choices = panel.locator("#claim-action")
        note = panel.locator("#claim-note")
        submit = panel.locator("#claim-submit")
        expect(panel.locator("#claim-detail")).to_contain_text("质检待复核")
        buyer.goto(origin + "/after-sales", wait_until="networkidle")
        buyer.get_by_role("button", name="登录顾客一", exact=True).click()
        buyer.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name=label + "服务", exact=True).click()
        record = buyer.locator("#demo-store-service-" + claim_id)
        expect(record.locator(".return-state")).to_have_text("质检待复核")
        if baseline:
            expect(choices.locator('option[value="reject"]')).to_have_count(0)
            expect(choices.locator('option[value="clear_dispute"]')).to_have_count(1)
            advance("reject", inspection, expected=409)
            assert current_order_claim()["status"] == "inspection_hold"
            print(f"{kind}, {merchant_engine.name} {width}: inspection cannot refuse after partial physical receipt", flush=True)
            return

        choices.select_option("reject")
        note.fill("质检后不予办理，仍有两个实物在仓库待核对。")
        submit.click()
        expect(panel.locator("#claim-outcome")).to_contain_text("已更新申请")
        rejected = read()
        assert (rejected["status"], rejected["received_quantity"], rejected["held_quantity"],
                rejected["reserved_quantity"]) == ("rejected", 2, 2, 2)
        assert not rejected.get("ledger") and not rejected.get("replacement_shipment")
        assert [claim["id"] for claim in held_list() if claim["id"] == claim_id] == [claim_id]
        advance("complete" if kind == "return" else "dispatch_replacement", rejected, expected=409,
                **({"carrier":"中通快递", "tracking":"CUSTODY-INVALID"} if kind == "exchange" else {}))
        amount_check = operation(CUSTODY, rejected, custody_outcome="returned_to_customer", quantity_reconciled=1)
        store.call(origin, transition, amount_check, owner, 403)
        advance(CUSTODY, rejected, expected=400, custody_outcome="unchecked", quantity_reconciled=1)
        advance(CUSTODY, rejected, expected=409, custody_outcome="returned_to_customer", quantity_reconciled=3)
        assert apply(1, "未入库的第三件另行办理。")["status"] == "submitted"
        assert "剩余可申请数量为 0" in apply(1, "核实之前不得再次办理。", expected=409)["error"]
        stock = available()

        buyer.locator("#close-demo-detail").click()
        buyer.locator("#order-news summary").click()
        buyer.locator("#refresh-order-news").click()
        notice = buyer.locator("#order-news-list li").filter(has_text=claim_id[-8:])
        expect(notice).to_contain_text("质检未通过，原商品去向待核对")
        expect(notice).to_contain_text("未记录退款或换发")
        notice.get_by_role("button", name="查看详情", exact=True).click()
        expect(record).to_be_focused()
        expect(record.locator(".return-state")).to_contain_text("去向待核对")
        assert current_order_claim()["held_quantity"] == 2

        writes = []

        def drop_first(route):
            writes.append(route.request.post_data_json)
            if len(writes) == 1:
                assert route.fetch().ok
                route.abort()
            else:
                route.continue_()

        seller.route(origin + transition, drop_first)
        choices.select_option(CUSTODY)
        panel.locator("#claim-custody").select_option("returned_to_customer")
        panel.locator("#claim-reconciled").fill("1")
        note.fill("已核实顾客收回一件，仓库仍保留另一件。")
        submit.click()
        expect(submit).to_have_text("按原操作重试")
        submit.click()
        expect(panel.locator("#claim-outcome")).to_contain_text("已更新申请")
        assert len(writes) == 2 and writes[0] == writes[1]
        first = read()
        assert first["held_quantity"] == first["reserved_quantity"] == 1
        steps = [step for step in first["timeline"] if step["action"] == CUSTODY]
        assert len(steps) == 1 and steps[0]["quantity_reconciled"] == 1
        assert steps[0]["custody_outcome"] == "returned_to_customer"
        advance(CUSTODY, first, expected=409, custody_outcome="not_ordered_item", quantity_reconciled=2)
        assert apply(1, "已经核实收回的一件另行申请。")["status"] == "submitted"
        assert "剩余可申请数量为 0" in apply(1, "最后一件仍在仓库。", expected=409)["error"]
        panel.get_by_role("button", name="关闭", exact=True).click()
        expect(task).to_contain_text("核对商家留存的退回商品")

        def reconcile_last():
            body = operation(CUSTODY, first, custody_outcome="not_ordered_item", quantity_reconciled=1)
            return requests.post(origin + transition, json=body, headers=operator, timeout=20)

        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = [pool.submit(reconcile_last) for _ in range(2)]
            results = [call.result() for call in pending]
        assert sorted(response.status_code for response in results) == [200, 409]
        current = next(response for response in results if response.ok).json()["claim"]
        assert current["received_quantity"] == 2 and current["held_quantity"] == current["reserved_quantity"] == 0
        assert not current.get("ledger") and not current.get("replacement_shipment") and available() == stock
        assert not any(claim["id"] == claim_id for claim in held_list())
        assert apply(1, "最后一件完成实物核对后另行申请。")["status"] == "submitted"
        store.call(origin, order_path, headers=other, expected=404)
        assert not any(item["order_id"] == order_id for item in store.call(origin, NOTICES, headers=other)["notifications"])
        buyer.locator("#close-demo-detail").click()
        buyer.locator("#refresh-order-news").click()
        expect(notice).to_contain_text("已核对原商品去向")
        notice.get_by_role("button", name="查看详情", exact=True).click()
        expect(record.locator(".return-state")).not_to_contain_text("去向待核对")
        record.get_by_text("处理记录", exact=True).click()
        expect(record.locator(".exchange-timeline")).to_contain_text("已退还顾客")
        expect(record.locator(".exchange-timeline")).to_contain_text("已核实非原订单商品")
        for page in (seller, buyer):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(f"{kind}, {merchant_engine.name} {width}: refused inspection, held two, released individually, no refund or shipment",
          flush=True)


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
        for merchant, buyer, width, kind in ((pw.webkit, pw.firefox, 320, "return"),
                                             (pw.firefox, pw.webkit, 1440, "exchange")):
            exercise(args.origin, key, merchant, buyer, width, kind, baseline=args.baseline)
