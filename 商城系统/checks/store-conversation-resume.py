"""Verify purchase consultation across navigation and account changes."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
LAMP = "RETAIL-pablo-52169678946584"
DRAFT = "哪里写的？"


def verify(origin, key, engine, width):
    customer = store.customer(origin, 1)
    first = store.order(origin, customer, [(LAMP, 1), (store.KIT, 1)], received=True, key=key)
    second = store.order(origin, customer, [(LAMP, 1)], received=True, key=key)

    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 840}, reduced_motion="reduce")
        page.goto(origin + "/after-sales", wait_until="networkidle")
        login = page.get_by_role("button", name="登录顾客一", exact=True)
        login.click()
        dialog = page.get_by_role("dialog", name="订单详情")
        close = dialog.get_by_role("button", name="关闭", exact=True)
        selection = dialog.get_by_label("选择本单商品")
        field = dialog.get_by_label("咨询这件商品")
        reply = dialog.locator(".demo-consult-reply")

        def open_order(order):
            page.locator(f'[data-order-id="{order["id"]}"]').get_by_role(
                "button", name="售后与咨询", exact=True).click()

        def submit(value):
            field.fill(value)
            dialog.get_by_role("button", name="咨询客服", exact=True).click()

        open_order(first)
        selection.select_option(LAMP)
        submit("这盏台灯要怎么充电？")
        expect(reply).to_contain_text("USB-C", timeout=24000)
        field.fill(DRAFT)
        close.click()

        open_order(second)
        expect(selection).to_have_value(LAMP)
        expect(field).to_have_value("")
        expect(reply).to_be_empty()
        close.click()

        header = page.get_by_role("navigation", name="主导航")
        header.get_by_role("link", name="逛商品", exact=True).click()
        page.wait_for_url(origin + "/")
        header.get_by_role("link", name="我的订单与售后", exact=True).click()
        page.wait_for_url(origin + "/after-sales")
        open_order(first)
        expect(selection).to_have_value(LAMP)
        expect(field).to_have_value(DRAFT)
        expect(reply).to_contain_text("上次回复")
        expect(reply).to_contain_text("USB-C")
        with page.expect_request(lambda req: req.url.endswith("/api/store/orders/consult")) as capture:
            dialog.get_by_role("button", name="咨询客服", exact=True).click()
        payload = capture.value.post_data_json
        assert payload["order_id"] == first["id"] and payload["sku"] == LAMP
        assert "充电" in payload["previous_question"]
        expect(dialog.locator(".demo-consult-history")).to_be_visible()
        expect(reply).to_contain_text("USB-C")
        close.click()

        header.get_by_role("link", name="逛商品", exact=True).click()
        page.wait_for_url(origin + "/")
        page.locator(".account-menu summary").click()
        page.get_by_role("button", name="退出顾客账号", exact=True).click()
        assert not page.evaluate("sessionStorage.getItem('shopfaq:order-consultations:v1')")
        header.get_by_role("link", name="我的订单与售后", exact=True).click()
        page.get_by_role("button", name="登录顾客二", exact=True).click()
        expect(page.locator("#order-query")).to_be_visible()
        expect(page.locator(f'[data-order-id="{first["id"]}"]')).to_have_count(0)
        page.locator("#disconnect").click()
        login.click()
        open_order(first)
        selection.select_option(LAMP)
        expect(field).to_have_value("")
        expect(reply).to_be_empty()
        assert not page.evaluate("sessionStorage.getItem('shopfaq:order-consultations:v1')")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(f"{engine.name} {width}: cross-page dialogue, same-SKU order scope and account isolation", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    target = urlsplit(origin)
    if target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port or target.port in (8761, 8768):
        parser.error("Use a disposable loopback preview")
    key = args.key_file.read_text("ascii").strip()
    with sync_playwright() as tools:
        verify(origin, key, tools.webkit, 320)
        verify(origin, key, tools.firefox, 1440)
