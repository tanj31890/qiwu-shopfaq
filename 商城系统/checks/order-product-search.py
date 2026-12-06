"""Verify search and status filtering on a disposable ShopFAQ store."""

import argparse
from pathlib import Path
from runpy import run_path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


journey = run_path(str(Path(__file__).with_name("store-journey.py")))
api = journey["api"]
SHIRT = "RETAIL-primary-43821387972667"
SHIRT_SIZE_14 = "RETAIL-primary-43821397803067"
SHIRT_SIZE_RANGE = "RETAIL-primary-43821397671995"
HALF_SIZE_SHOES = ("RETAIL-allbirds-41314103656528", "RETAIL-allbirds-41315559833680")
TOTE = "SIM-TOTE-3"
LAMP = "SIM-LAMP-1"


def check(origin, engine, width, account):
    token = api(origin, "demo-login", {"account": f"demo-0{account}"})["token"]

    def place(*skus):
        lines = [{"sku": sku, "quantity": 1} for sku in skus]
        return api(origin, "demo-orders", {"request": str(uuid4()), "lines": lines}, token)["order"]

    target = place(LAMP, TOTE, SHIRT)
    arrived = place(SHIRT)
    other_size = place(SHIRT_SIZE_14)
    range_size = place(SHIRT_SIZE_RANGE)
    half_size = place(HALF_SIZE_SHOES[account - 1])
    receive_order(origin, arrived["id"], token)

    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(origin + "/after-sales", wait_until="networkidle")
        page.get_by_role("button", name="登录顾客" + ("一" if account == 1 else "二")).click()
        search = page.get_by_role("searchbox", name="搜索订单")
        stage = page.get_by_label("订单状态")
        count = page.locator("#order-result-count")
        target_card = page.locator(f'[data-order-id="{target["id"]}"]')
        arrived_card = page.locator(f'[data-order-id="{arrived["id"]}"]')
        other_card = page.locator(f'[data-order-id="{other_size["id"]}"]')
        range_card = page.locator(f'[data-order-id="{range_size["id"]}"]')
        half_card = page.locator(f'[data-order-id="{half_size["id"]}"]')
        expect(target_card).to_be_visible()
        expect(arrived_card).to_be_visible()
        expect(other_card).to_be_visible()
        expect(target_card.locator(".order-card-lines li").first).to_contain_text("桌夹灯")

        search.fill("法兰绒　糖果红格纹  尺码 ４")
        expect(target_card).to_be_visible()
        expect(arrived_card).to_be_visible()
        expect(other_card).to_be_hidden()
        expect(target_card.locator(".order-card-lines li").first).to_contain_text("法兰绒")
        expect(target_card.locator(".order-card-lines li").first).to_contain_text("尺码 4")
        pending_count = page.locator('.demo-order[data-stage="pending"]').count()
        received_count = page.locator('.demo-order[data-stage="received"]').count()
        expect(stage.locator('option[value="pending"]')).to_have_text(f"待发货（{pending_count}）")
        expect(stage.locator('option[value="received"]')).to_have_text(f"已收货（{received_count}）")
        stage.select_option("received")
        expect(count).to_have_text(f"共 {received_count} 笔订单")
        expect(target_card).to_be_hidden()
        expect(arrived_card).to_be_visible()

        stage.select_option("")
        for spelling in ("尺码４", "４码", "4 码"):
            search.fill(f"法兰绒 {spelling}")
            expect(target_card).to_be_visible()
            expect(other_card).to_be_hidden()
        search.fill("法兰绒 尺码14")
        expect(other_card).to_be_visible()
        expect(target_card).to_be_hidden()
        search.fill("法兰绒 ６码")
        expect(range_card).to_be_hidden()
        search.fill("法兰绒 尺码 6 至 7")
        expect(range_card).to_be_visible()
        search.fill("休闲鞋 尺码８")
        expect(half_card).to_be_hidden()
        search.fill("休闲鞋 ８．５码")
        expect(half_card).to_be_visible()
        search.fill("桌夹灯 尺码4")
        expect(target_card).to_be_hidden()
        search.fill("桌夹灯 糖果红格纹")
        expect(count).to_have_text("没有符合条件的订单。")
        search.fill(SHIRT.lower())
        expect(target_card).to_be_visible()
        expect(other_card).to_be_hidden()
        search.fill(target["id"].lower())
        expect(count).to_have_text("共 1 笔订单")
        expect(target_card.locator(".order-card-lines li").first).to_contain_text("桌夹灯")

        opener = target_card.get_by_role("button", name="查看详情")
        opener.click()
        expect(page.locator("#demo-order-detail")).to_be_visible()
        page.locator("#close-demo-detail").click()
        expect(opener).to_be_focused()
        expect(search).to_have_value(target["id"].lower())
        page.get_by_role("button", name="清除筛选").click()
        expect(search).to_be_focused()
        expect(search).to_have_value("")
        expect(other_card).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
    for order in (target, other_size, range_size, half_size):
        api(origin, "demo-orders/cancel", {"order_id": order["id"]}, token)
    print(f"{engine.name} {width}px: variant search, matching preview, stage totals and detail focus", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-origin", required=True)
    args = parser.parse_args()
    origin = args.isolated_origin.rstrip("/")
    url = urlsplit(origin)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port or url.port in (8761, 8768) or url.path or url.query or url.fragment:
        parser.error("Provide a disposable loopback store.")
    with sync_playwright() as pw:
        check(origin, pw.webkit, 320, 1)
        check(origin, pw.firefox, 1440, 2)


if __name__ == "__main__":
    main()
