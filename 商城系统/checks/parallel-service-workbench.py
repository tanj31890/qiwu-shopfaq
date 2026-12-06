"""Verify that the merchant can distinguish and process parallel claims from one order."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


service = import_module("store-order-service")
NOTICES = "/api/store/orders/notifications"


def exercise(origin, key, engine, width, account, *, baseline, screenshots):
    buyer = service.customer(origin, account)
    order = service.order(origin, buyer, [(service.SHIRT, 3)], received=True, key=key)
    order_id = order["id"]
    line = order["lines"][0]

    def apply(kind, reason):
        updated = service.call(origin, service.ORDERS + "/" + kind, {
            "order_id": order_id, "sku": line["sku"], "quantity": 1, "reason": reason, "request": str(uuid4()),
        }, buyer)["order"]
        return next(record for record in updated[kind + "s"] if record["reason"] == reason)

    first = apply("return", "第一次申请，商品未拆封。")
    second = apply("return", "第二次申请，尺寸不合适。")
    exchange = apply("exchange", "换货申请，袖口有质量问题。")

    def notices(auth):
        return {item.get("record_id"): item for item in service.call(origin, NOTICES, headers=auth)["notifications"]
                if item["order_id"] == order_id}

    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        page.goto(origin + "/operator", wait_until="networkidle")
        page.locator("#operator-key").fill(key)
        page.locator("#operator-unlock").click()
        tab = page.get_by_role("tab", name="待办与通知")
        tab.click()
        tasks = page.locator("#workbench-todos li").filter(has_text=order_id)
        expect(tasks).to_have_count(3)
        claim_details = page.locator("#claim-detail")
        panel = page.locator("#claim-editor")
        if baseline:
            generic = tasks.filter(has=page.get_by_role("button", name="查看退货", exact=True))
            expect(generic).to_have_count(2)
            for row in generic.all():
                expect(row).to_contain_text("审核申请")
                expect(row).not_to_contain_text(first["id"][-8:])
                expect(row).not_to_contain_text(second["id"][-8:])
                expect(row).not_to_contain_text(line["name"])
            generic.first.get_by_role("button").click()
            expect(panel).to_be_visible()
            expect(tab).to_have_attribute("aria-selected", "false")
            print(f"{engine.name} {width}: merchant list hid the claim identity and left the task panel", flush=True)
            return

        def task(record):
            return tasks.filter(has_text="申请尾号 " + record["id"][-8:])

        if screenshots:
            task(second).evaluate("row => row.scrollIntoView({block:'start', behavior:'instant'})")
            page.screenshot(path=screenshots / f"parallel-service-workbench-{width}.png", animations="disabled")

        for kind, record in (("return", first), ("return", second), ("exchange", exchange)):
            row = task(record)
            expect(row).to_have_count(1)
            context = row.locator(".workbench-claim-context")
            expect(context).to_contain_text(line["name"])
            expect(context).to_contain_text("糖果红格纹")
            expect(context).not_to_contain_text("lollipop-multi-plaid")
            expect(context).to_contain_text("退货 1 件" if kind == "return" else "换货 1 件")
            link = row.get_by_role("button")
            assert link.get_attribute("aria-describedby")
            link.click()
            expect(claim_details).to_contain_text(record["id"])
            expect(claim_details).to_contain_text(record["reason"])
            expect(claim_details).to_contain_text("糖果红格纹")
            panel.get_by_role("button", name="关闭", exact=True).click()
            expect(link).to_be_focused()
            expect(tab).to_have_attribute("aria-selected", "true")

        task(first).get_by_role("button").click()
        expect(claim_details).to_contain_text(first["id"])
        panel.locator("#claim-action").select_option("approve")
        panel.locator("#claim-note").fill("只批准第一次申请。")
        panel.locator("#claim-submit").click()
        expect(panel.locator("#claim-outcome")).to_contain_text("已更新申请")
        panel.get_by_role("button", name="关闭", exact=True).click()
        expect(task(first)).to_have_count(0)
        expect(task(second)).to_be_visible()
        expect(task(exchange)).to_be_visible()
        expect(tab).to_have_attribute("aria-selected", "true")
        updates = page.locator("#workbench-notifications li").filter(has_text=first["id"][-8:])
        expect(updates).to_contain_text("审核通过")
        updates.get_by_role("button").click()
        expect(claim_details).to_contain_text("只批准第一次申请。")
        if screenshots:
            page.screenshot(path=screenshots / f"parallel-service-details-{width}.png", animations="disabled")
        panel.get_by_role("button", name="关闭", exact=True).click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    published = notices(buyer)
    assert "审核通过" in published[first["id"]]["title"]
    assert "等待审核" in published[second["id"]]["title"]
    assert "等待审核" in published[exchange["id"]]["title"]
    for record in (first, second, exchange):
        entry = published[record["id"]]
        assert entry["purchase"]["name"] == line["name"] and entry["quantity"] == 1
        assert entry["purchase"]["attributes"] == line["attributes"]
    assert not notices(service.customer(origin, 3 - account))
    print(f"{engine.name} {width}: identified each claim, processed one and kept the others actionable", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    target = urlsplit(args.origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment):
        parser.error("This test writes orders. Use a disposable loopback store.")
    key = args.key_file.read_text(encoding="ascii").strip()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        for engine, width, account in ((pw.webkit, 320, 1), (pw.firefox, 1440, 2)):
            exercise(args.origin, key, engine, width, account, baseline=args.baseline, screenshots=args.screenshots)
