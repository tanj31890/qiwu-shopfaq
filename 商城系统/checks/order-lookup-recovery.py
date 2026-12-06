"""Check order lookup across reload and browser Back on a disposable store."""

import argparse
from pathlib import Path
from runpy import run_path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


journey = run_path(str(Path(__file__).with_name("store-journey.py")))
api, KIT = journey["api"], journey["KIT"]


def check(origin, engine, width, account):
    other = 3 - account
    token = api(origin, "demo-login", {"account": f"demo-0{account}"})["token"]
    order_id = api(origin, "demo-orders", {
        "request": str(uuid4()), "lines": [{"sku": KIT, "quantity": 1}],
    }, token)["order"]["id"]
    try:
        with engine.launch() as browser:
            page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
            page.route("https://**/*", lambda route: route.abort())
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin + "/after-sales", wait_until="networkidle")
            search = page.get_by_role("searchbox", name="搜索订单")
            stage = page.get_by_label("订单状态")
            dialog = page.locator("#demo-order-detail")
            order = page.locator(f'[data-order-id="{order_id}"]')
            opener = order.get_by_role("button", name="查看详情")
            logout = page.locator("#disconnect")

            def login(as_account):
                page.get_by_role("button", name="登录顾客" + ("一" if as_account == 1 else "二")).click()
                expect(page.locator("#demo-shop-orders")).to_be_visible()

            def recover():
                expect(logout).to_be_visible()
                expect(search).to_have_value(order_id.lower())
                expect(stage).to_have_value("pending")
                expect(page.locator("#order-result-count")).to_have_text("共 1 笔订单")

            login(account)
            expect(opener).to_be_visible()
            search.fill(order_id.lower())
            stage.select_option("pending")
            page.get_by_role("navigation", name="主导航").get_by_role("link", name="逛商品").click()
            page.wait_for_url(origin + "/")
            page.go_back(wait_until="networkidle")
            recover()
            expect(dialog).to_be_hidden()

            opener.click()
            expect(dialog.locator("#demo-detail-content")).to_contain_text(order_id)
            page.reload(wait_until="networkidle")
            recover()
            expect(dialog).to_be_visible()
            expect(dialog.locator("#demo-detail-content")).to_contain_text(order_id)
            page.locator("#close-demo-detail").click()
            expect(opener).to_be_focused()
            page.reload(wait_until="networkidle")
            recover()
            expect(dialog).to_be_hidden()

            opener.click()
            expect(dialog).to_be_visible()
            page.reload(wait_until="networkidle")
            expect(dialog).to_be_visible()
            page.locator("#close-demo-detail").click()
            page.locator(".account-menu summary").click()
            page.get_by_role("button", name="切换顾客").click()
            login(other)
            expect(page.locator("#order-query")).to_have_value("")
            expect(page.locator("#order-stage")).to_have_value("")
            expect(dialog).to_be_hidden()
            expect(order).to_have_count(0)

            logout.click()
            login(account)
            expect(opener).to_be_visible()
            expect(search).to_have_value("")
            expect(stage).to_have_value("")
            expect(dialog).to_be_hidden()
            search.fill(order_id.lower())
            stage.select_option("pending")
            logout.click()
            login(account)
            expect(search).to_have_value("")
            expect(stage).to_have_value("")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
    finally:
        api(origin, "demo-orders/cancel", {"order_id": order_id}, token)
    print(f"{engine.name} {width}px: Back, reload, order detail and customer isolation", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-origin", required=True)
    args = parser.parse_args()
    origin = args.isolated_origin.rstrip("/")
    url = urlsplit(origin)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port or url.port in (8761, 8768) or url.path or url.query or url.fragment:
        parser.error("Provide a disposable loopback store.")
    with sync_playwright() as playwright:
        check(origin, playwright.webkit, 320, 1)
        check(origin, playwright.firefox, 1440, 2)
