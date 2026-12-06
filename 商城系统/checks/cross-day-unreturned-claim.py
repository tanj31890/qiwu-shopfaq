"""Check a stale handoff, partial warehouse receipt and new claim on a disposable shop."""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
from importlib import import_module
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
SKU = store.SHIRT
WORKBENCH = "/api/operator/store-workbench"
NOTICES = "/api/store/orders/notifications"
CLOSE = "close_unshipped"
NOTE = "已核实旧运单未交寄，仓库没有收到商品，保留原登记。"


def age_fixture(db_path, order_id, claim_id):
    """Set earlier dates only on the newly created disposable order and its original claim."""
    prior = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=8)).replace(
        hour=10, minute=0, second=0, microsecond=0)

    def stamp(minutes):
        return (prior + timedelta(minutes=minutes)).isoformat(timespec="microseconds")

    with closing(sqlite3.connect(db_path, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert db.execute("SELECT order_id FROM demo_returns WHERE id=?", (claim_id,)).fetchone() == (order_id,)
        db.execute("""UPDATE demo_orders SET created=?, shipped_at=?, out_for_delivery_at=?, received_at=?
                      WHERE order_id=?""", (stamp(0), stamp(5), stamp(10), stamp(15), order_id))
        db.execute("""UPDATE demo_shipment_events SET at=CASE action WHEN 'ship' THEN ? ELSE ? END
                      WHERE order_id=?""", (stamp(5), stamp(10), order_id))
        db.execute("UPDATE demo_returns SET created=? WHERE id=?", (stamp(20), claim_id))
        db.execute("""UPDATE demo_exchange_events SET at=CASE action WHEN 'approve' THEN ? ELSE ? END
                      WHERE claim_id=?""", (stamp(21), stamp(22), claim_id))
    return prior.date().isoformat()


def exercise(origin, key, db_path, merchant_engine, buyer_engine, width, kind, *, baseline):
    buyer = store.customer(origin, 1)
    other = store.customer(origin, 2)
    seller = {"X-ShopFAQ-Operator": key}
    order = store.order(origin, buyer, [(SKU, 3)], received=True, key=key)
    order_id = order["id"]
    buyer_path = f"/api/store/orders/detail?id={order_id}"
    claims_key = kind + "s"
    buyer_action = store.ORDERS + f"/{kind}"
    seller_path = f"/api/operator/store-{claims_key}/"
    label = "退货" if kind == "return" else "换货"

    def order_detail():
        return store.call(origin, buyer_path, headers=buyer)["order"]

    def apply(quantity, reason, *, expected=200):
        result = store.call(origin, buyer_action, {
            "order_id": order_id, "sku": SKU, "quantity": quantity, "reason": reason, "request": str(uuid4()),
        }, buyer, expected)
        if expected == 200:
            return next(record for record in result["order"][claims_key] if record["reason"] == reason)
        return result

    def update(record, action, expected=200, **fields):
        return store.call(origin, seller_path + record["id"] + "/transition", {
            "action": action, "expected_revision": record["revision"], "note": NOTE,
            "request_id": str(uuid4()), **fields,
        }, seller, expected).get("claim")

    def register(record, mode, **fields):
        response = store.call(origin, buyer_action + "-handoff", {
            "order_id": order_id, "claim_id": record["id"], "request": str(uuid4()),
            "expected_revision": record["revision"], "mode": mode, **fields,
        }, buyer)
        return next(row for row in response["order"][claims_key] if row["id"] == record["id"])

    def claimed(owner):
        return [item for item in store.call(origin, NOTICES, headers=owner)["notifications"] if item["order_id"] == order_id]

    def stock():
        return store.call(origin, "/api/store/availability", {"ids": [SKU]})["stock"][SKU]

    approval = {"quality_verified": True} if kind == "exchange" else {}
    target = apply(1, "登记错了交寄信息，实际还没有退回。")
    approved = update(target, "approve", **approval)
    old_waybill = "OLD-" + uuid4().hex[:10].upper()
    registered = register(approved, "courier", carrier="中通快递", tracking=old_waybill)
    earlier = age_fixture(db_path, order_id, target["id"])
    original = store.call(origin, seller_path + target["id"], headers=seller)["claim"]
    assert original["updated_at"].startswith(earlier) and original["return_handoff"]["tracking"] == old_waybill
    assert original["received_quantity"] == 0

    sibling = apply(2, "另外两件按实际入库分批处理。")
    approved_sibling = update(sibling, "approve", **approval)
    sibling_handoff = register(approved_sibling, "counter")
    partial = update(sibling_handoff, "receive", quantity_received=1)
    assert partial["status"] == "approved" and partial["reserved_quantity"] == 2
    assert CLOSE not in partial["allowed_actions"]
    update(partial, CLOSE, expected=400 if baseline else 409, return_not_handed_off=True)
    assert "剩余可申请数量为 0" in apply(1, "重新登记原先那件。", expected=409)["error"]
    store.call(origin, store.ORDERS + "/withdraw-return",
               {"order_id": order_id, "return_id": target["id"]}, buyer, 409)
    store.call(origin, buyer_path, headers=other, expected=404)

    transition = seller_path + target["id"] + "/transition"
    proposal = {"action": CLOSE, "expected_revision": registered["revision"], "note": NOTE,
                "request_id": str(uuid4()), "return_not_handed_off": True}
    with merchant_engine.launch() as managers, buyer_engine.launch() as customers:
        manager = managers.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        customer = customers.new_page(viewport={"width": 1440 if width == 320 else 320, "height": 900},
                                      reduced_motion="reduce")
        manager.goto(origin + "/operator", wait_until="networkidle")
        manager.locator("#operator-key").fill(key)
        manager.locator("#operator-unlock").click()
        manager.get_by_role("tab", name="待办与通知").click()
        merchant_task = manager.locator("#workbench-todos li").filter(has_text=target["id"][-8:])
        expect(merchant_task).to_contain_text("核对退回商品的交接")
        merchant_task.get_by_role("button").click()
        panel = manager.locator("#claim-editor")
        expect(panel.locator("#claim-detail")).to_contain_text(old_waybill)
        choices = panel.locator("#claim-action")
        close_option = choices.locator(f'option[value="{CLOSE}"]')
        customer.goto(origin + "/after-sales", wait_until="networkidle")
        customer.get_by_role("button", name="登录顾客一", exact=True).click()
        customer.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name=label + "服务", exact=True).click()
        record = customer.locator("#demo-store-service-" + target["id"])
        expect(record.locator(".return-state")).to_have_text("等待仓库核对")
        expect(record.locator(".exchange-handoff-record")).to_contain_text(old_waybill)
        expect(record.get_by_role("button", name="撤回申请")).to_have_count(0)
        if baseline:
            expect(close_option).to_have_count(0)
            store.call(origin, transition, proposal, seller, 400)
            assert "剩余可申请数量为 0" in apply(1, "重新登记原先那件。", expected=409)["error"]
            print(f"{kind}, {merchant_engine.name} {width}: day-eight stale handoff has no safe close or capacity release",
                  flush=True)
            return

        expect(close_option).to_have_count(1)
        store.call(origin, transition, proposal, buyer, 403)
        store.call(origin, transition, {**proposal, "return_not_handed_off": False}, seller, 400)
        previous_stock = stock()
        writes = []

        def lose_response(route):
            writes.append(route.request.post_data_json)
            if len(writes) == 1:
                assert route.fetch().ok
                route.abort()
            else:
                route.continue_()

        manager.route(origin + transition, lose_response)
        choices.select_option(CLOSE)
        panel.locator("#claim-unshipped").check()
        panel.locator("#claim-note").fill(NOTE)
        submit = panel.locator("#claim-submit")
        submit.click()
        expect(submit).to_have_text("按原操作重试")
        submit.click()
        expect(panel.locator("#claim-outcome")).to_contain_text("已更新申请")
        assert len(writes) == 2 and writes[0] == writes[1]
        latest = next(item for item in order_detail()[claims_key] if item["id"] == target["id"])
        assert latest["status"] == "cancelled" and latest["reserved_quantity"] == 0 and latest["received_quantity"] == 0
        assert latest["return_handoff"] == original["return_handoff"] and not latest.get("ledger")
        assert not latest.get("replacement_shipment") and stock() == previous_stock
        closing_events = [event for event in latest["timeline"] if event["action"] == CLOSE]
        assert len(closing_events) == 1 and closing_events[0]["actor"] == "operator" and closing_events[0]["note"] == NOTE
        assert next(item for item in order_detail()[claims_key] if item["id"] == sibling["id"])["reserved_quantity"] == 2
        assert apply(1, "重新登记原先那件。")["status"] == "submitted"
        assert not claimed(other)

        panel.get_by_role("button", name="关闭", exact=True).click()
        expect(merchant_task).to_have_count(0)
        expect(manager.locator("#workbench-todos li").filter(has_text=sibling["id"][-8:])).to_contain_text("核对尚未实收的商品")
        sync = customer.locator("#demo-detail-update")
        expect(sync).to_be_visible(timeout=26000)
        sync.click()
        expect(record.locator(".return-state")).to_have_text("商家已关闭")
        expect(record.locator(".exchange-handoff-record")).to_contain_text(old_waybill)
        expect(record).to_contain_text(NOTE)
        customer.locator("#close-demo-detail").click()
        customer.locator("#order-news summary").click()
        customer.locator("#refresh-order-news").click()
        notice = customer.locator("#order-news-list li").filter(has_text=target["id"][-8:]).filter(
            has_text="已核实未退回，申请已关闭")
        notice.get_by_role("button", name="查看详情", exact=True).click()
        expect(record).to_be_focused()
    print(f"{kind}, {merchant_engine.name} {width}: stale handoff closed once, partial sibling retained, buyer synchronized",
          flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    target = urlsplit(args.origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment):
        parser.error("This test writes orders. Use a disposable loopback store.")
    key = args.key_file.read_text(encoding="ascii").strip()
    db_path = (args.state_dir / "public-demo-store" / "store-orders.sqlite3").resolve(strict=True)
    with sync_playwright() as pw:
        for merchant, buyer, width, kind in ((pw.webkit, pw.firefox, 320, "return"),
                                             (pw.firefox, pw.webkit, 1440, "exchange")):
            exercise(args.origin, key, db_path, merchant, buyer, width, kind, baseline=args.baseline)
