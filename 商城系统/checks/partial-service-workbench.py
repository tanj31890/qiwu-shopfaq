"""Verify that partial warehouse receipts keep the right task and customer notice."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


service = import_module("store-order-service")
WORKBENCH = "/api/operator/store-workbench"
NOTICES = "/api/store/orders/notifications"
SKU = service.SHIRT


def for_claim(rows, claim_id):
    return [row for row in rows if row.get("record_id") == claim_id]


def run_service(origin, key, browsers, kind, *, baseline=False):
    customer = service.customer(origin, 1)
    other = service.customer(origin, 2)
    operator = {"X-ShopFAQ-Operator": key}
    order = service.order(origin, customer, [(SKU, 2)], received=True, key=key)
    order_id = order["id"]
    claim = service.call(origin, service.ORDERS + f"/{kind}", {
        "order_id": order_id, "sku": SKU, "quantity": 2, "reason": "分批退回，先当面交回一件。",
        "request": str(uuid4()),
    }, customer)["order"][kind + "s"][0]
    path = f"/api/operator/store-{kind}s/{claim['id']}/transition"

    def action(name, **fields):
        nonlocal claim
        body = {"action": name, "expected_revision": claim["revision"], "request_id": str(uuid4()),
                "note": "已核对实物和件数。", **fields}
        claim = service.call(origin, path, body, operator)["claim"]
        return body

    def workbench():
        return service.call(origin, WORKBENCH, headers=operator)

    def notices(auth):
        return service.call(origin, NOTICES, headers=auth)["notifications"]

    claim_id = claim["id"]
    action("approve", **({"quality_verified": True} if kind == "exchange" else {}))
    assert not for_claim(workbench()["todos"], claim_id)
    assert "审核通过" in for_claim(notices(customer), claim_id)[0]["title"]
    receipt = action("receive", quantity_received=1)
    assert claim["status"] == "approved" and claim["received_quantity"] == 1 and not claim.get("return_handoff")
    todo = for_claim(workbench()["todos"], claim_id)
    notice = for_claim(notices(customer), claim_id)
    if baseline:
        assert not todo and "审核通过，可交回商品" in notice[0]["title"], (kind, todo, notice)
        print(f"{kind}: reproduced missing merchant task and inaccurate customer notice", flush=True)
        return
    assert len(todo) == 1 and todo[0]["title"] == "核对尚未实收的商品"
    assert len(notice) == 1 and "已部分实收" in notice[0]["title"]
    assert "1" in todo[0]["message"] and "仓库累计实收 1 / 2" in notice[0]["message"]
    assert not for_claim(notices(other), claim_id)
    service.call(origin, WORKBENCH, headers=customer, expected=403)
    service.call(origin, path, receipt, operator)
    assert todo == for_claim(workbench()["todos"], claim_id)
    assert notice == for_claim(notices(customer), claim_id)

    desktop = kind == "return"
    manager_engine = browsers.firefox if desktop else browsers.webkit
    buyer_engine = browsers.webkit if desktop else browsers.firefox
    with manager_engine.launch() as manager_browser, buyer_engine.launch() as buyer_browser:
        manager = manager_browser.new_page(viewport={"width": 1440 if desktop else 320, "height": 900})
        buyer = buyer_browser.new_page(viewport={"width": 320 if desktop else 1440, "height": 900})
        manager.goto(origin + "/operator", wait_until="networkidle")
        manager.locator("#operator-key").fill(key)
        manager.locator("#operator-unlock").click()
        manager.get_by_role("tab", name="待办与通知").click()
        task = manager.locator("#workbench-todos li").filter(has_text=order_id).filter(has_text=todo[0]["title"])
        task.get_by_role("button").click()
        panel = manager.locator("#claim-editor")
        expect(panel).to_contain_text(order_id)
        expect(panel).to_contain_text("仓库累计实收 1 / 2")

        buyer.goto(origin + "/after-sales", wait_until="networkidle")
        buyer.get_by_role("button", name="登录顾客一", exact=True).click()
        buyer.locator("#order-news summary").click()
        row = buyer.locator("#order-news-list li").filter(has_text=order_id).filter(has_text=notice[0]["title"])
        row.get_by_role("button", name="查看详情", exact=True).click()
        record = buyer.locator("#demo-store-service-" + claim_id)
        expect(record).to_be_focused()
        expect(record.locator(".return-state")).to_have_text("部分实收")
        expect(record).to_contain_text("仓库实收")
        expect(record.get_by_text("登记退件交接", exact=True)).to_have_count(0)

        panel.locator("#claim-action").select_option("finalize_receipt")
        panel.locator("#claim-remaining").check()
        panel.locator("#claim-note").fill("已核实另外一件不在本申请中退回。")
        panel.locator("#claim-submit").click()
        expect(panel.locator("#claim-outcome")).to_contain_text("已更新申请")
        next_status = "记录模拟退款" if kind == "return" else "登记换发商品"
        final_tasks = for_claim(workbench()["todos"], claim_id)
        assert len(final_tasks) == 1 and final_tasks[0]["title"] == next_status
        expect(panel.locator("#claim-action")).to_contain_text("记录模拟结算" if kind == "return" else "登记模拟换发")
        assert manager.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert buyer.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(f"{kind}: {manager_engine.name} merchant, {buyer_engine.name} buyer, partial and finalized receipts passed", flush=True)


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
    with sync_playwright() as browsers:
        for kind in ("return", "exchange"):
            run_service(args.origin, key, browsers, kind, baseline=args.baseline)
