"""Verify that unsubmitted issue reports survive order updates in the correct product scope."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
FIRST, SECOND = store.SHIRT, store.KIT
FIRST_NOTE = "里边缺少随包装的配件，正在核对具体数量。"
SECOND_NOTE = "另一个商品外盒有压痕，想核对处理方式。"
EXTERNAL_NOTE = "已补拍第二个商品外包装照片，确认有凹痕。"


def exercise(origin, key, browser_type, width, account):
    customer = store.customer(origin, account)
    order = store.order(origin, customer, [(FIRST, 1), (SECOND, 1)], received=True, key=key)
    identity = order["id"]
    detail = f"/api/store/orders/detail?id={identity}"
    with browser_type.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 820}, reduced_motion="reduce")
        page.goto(origin + "/after-sales", wait_until="networkidle")
        login = page.get_by_role("button", name="登录顾客" + ("一" if account == 1 else "二"), exact=True)
        login.click()
        card = page.locator(f'[data-order-id="{identity}"]')
        opener = card.get_by_role("button", name="售后与咨询", exact=True)
        dialog = page.get_by_role("dialog", name="订单详情")
        close = dialog.get_by_role("button", name="关闭", exact=True)

        def form_for(sku):
            dialog.get_by_role("tab", name="商品咨询", exact=True).click()
            dialog.get_by_label("选择本单商品").select_option(sku)
            dialog.get_by_role("button", name="登记收货问题", exact=True).click()
            entry = dialog.locator(f'[id="demo-line-issue-{sku}"]')
            return entry, entry.get_by_label("遇到的问题"), entry.get_by_label("问题说明")

        opener.click()
        _, issue, description = form_for(FIRST)
        issue.select_option("shortage")
        description.fill(FIRST_NOTE)
        close.click()
        expect(opener).to_be_focused()
        opener.click()
        _, issue, description = form_for(FIRST)
        expect(issue).to_have_value("shortage")
        expect(description).to_have_value(FIRST_NOTE)

        _, alternate, alternate_note = form_for(SECOND)
        expect(alternate_note).to_have_value("")
        alternate.select_option("damage")
        alternate_note.fill(SECOND_NOTE)
        store.call(origin, store.ORDERS + "/issue", {
            "order_id": identity, "sku": SECOND, "request": str(uuid4()),
            "issue": "damage", "summary": EXTERNAL_NOTE,
        }, customer)
        update = dialog.get_by_role("button", name="订单有更新，查看最新进度")
        expect(update).to_be_visible(timeout=26000)
        update.click()
        expect(dialog.get_by_text(EXTERNAL_NOTE, exact=True)).to_be_visible()
        _, alternate, alternate_note = form_for(SECOND)
        expect(alternate).to_have_value("damage")
        expect(alternate_note).to_have_value(SECOND_NOTE)
        entry, issue, description = form_for(FIRST)
        expect(issue).to_have_value("shortage")
        expect(description).to_have_value(FIRST_NOTE)
        entry.get_by_role("button", name="确认登记", exact=True).click()
        expect(dialog.get_by_text(FIRST_NOTE, exact=True)).to_be_visible()
        _, issue, description = form_for(FIRST)
        expect(issue).to_have_value("")
        expect(description).to_have_value("")
        _, _, alternate_note = form_for(SECOND)
        expect(alternate_note).to_have_value(SECOND_NOTE)
        close.click()

        page.locator("#disconnect").click()
        other = page.get_by_role("button", name="登录顾客" + ("二" if account == 1 else "一"), exact=True)
        other.click()
        expect(page.locator("#order-query")).to_be_visible()
        expect(card).to_have_count(0)
        page.locator("#disconnect").click()
        login.click()
        opener.click()
        _, _, alternate_note = form_for(SECOND)
        expect(alternate_note).to_have_value("")
        issues = store.call(origin, detail, headers=customer)["order"]["issues"]
        assert {entry["summary"] for entry in issues} == {FIRST_NOTE, EXTERNAL_NOTE}
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(f"{browser_type.name} {width}: draft scope, live order refresh, submission and account switch", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    url = urlsplit(origin)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port or url.port in (8761, 8768):
        parser.error("Use a disposable loopback store")
    key = args.key_file.read_text("ascii").strip()
    with sync_playwright() as test:
        exercise(origin, key, test.webkit, 320, 1)
        exercise(origin, key, test.firefox, 1440, 2)
