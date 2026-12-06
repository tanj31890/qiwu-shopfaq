"""Verify item links in a two-line return on a disposable ShopFAQ store."""

import argparse
from pathlib import Path
from runpy import run_path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


journey = run_path(str(Path(__file__).with_name("store-journey.py")))
api, SHIRT, KIT = (journey[key] for key in ("api", "SHIRT", "KIT"))


def check(origin, engine, width, account):
    token = api(origin, "demo-login", {"account": f"demo-0{account}"})["token"]
    items = [{"sku": SHIRT, "quantity": 2}, {"sku": KIT, "quantity": 1}]
    order = api(origin, "demo-orders", {"request": str(uuid4()), "lines": items}, token)["order"]
    order_id = order["id"]
    receive_order(origin, order_id, token)

    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        writes, errors = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: writes.append(req.post_data_json)
                if req.method == "POST" and req.url.endswith("/demo-orders/return") else None)
        page.goto(origin + "/after-sales", wait_until="networkidle")
        page.get_by_role("button", name="登录顾客" + ("一" if account == 1 else "二")).click()
        opener = page.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name="查看详情")
        opener.click()
        dialog = page.locator("#demo-order-detail")
        form = dialog.locator(".demo-return-form")
        choice = form.get_by_label("选择商品")
        count = form.get_by_role("spinbutton")
        reason = form.get_by_label("退货原因")
        review = form.get_by_role("region", name="本次退货清单")
        add = form.get_by_role("button", name="加入退货清单")
        shirt_link = dialog.locator(f'[data-line-sku="{SHIRT}"] .order-line-actions').get_by_role(
            "button", name="退货这件")
        kit_link = dialog.locator(f'[data-line-sku="{KIT}"] .order-line-actions').get_by_role(
            "button", name="退货这件")
        kit_exchange = dialog.locator(f'[data-line-sku="{KIT}"] .order-line-actions').get_by_role(
            "button", name="换货这件")
        shirt_note, kit_note = "只退这两件衬衫", "只退这份绘图套件"

        shirt_link.click()
        expect(choice).to_have_value(SHIRT)
        count.fill("2")
        reason.fill(shirt_note)
        add.click()
        shirt_entry = review.locator("li").filter(has_text=shirt_note)
        expect(shirt_entry).to_be_visible()
        edit = shirt_entry.get_by_role("button", name="修改", exact=False)

        kit_link.click()
        expect(choice).to_have_value(KIT)
        reason.fill(kit_note)
        shirt_link.click()
        expect(choice).to_have_value(KIT)
        expect(reason).to_have_value(kit_note)
        expect(edit).to_be_focused()
        expect(choice.locator(f'option[value="{SHIRT}"]')).to_have_attribute("disabled", "")
        assert not writes

        edit.press("Enter")
        expect(choice).to_have_value(SHIRT)
        expect(count).to_be_focused()
        expect(count).to_have_value("2")
        expect(reason).to_have_value(shirt_note)
        count.fill("1")
        add.click()
        kit_link.click()
        expect(choice).to_have_value(KIT)
        expect(choice).to_be_focused()
        expect(reason).to_have_value(kit_note)
        add.click()
        expect(review.locator("li")).to_have_count(2)
        kit_exchange.click()
        exchange_choice = dialog.locator(".demo-exchange-form").get_by_label("选择商品")
        expect(exchange_choice).to_have_value(KIT)
        expect(exchange_choice).to_be_focused()
        expect(review.locator("li")).to_have_count(2)
        assert not writes

        review.get_by_role("button", name="提交清单（2 项）").click()
        expect(dialog.locator("#demo-detail-status")).to_have_text("2 项退货申请已登记。")
        assert len(writes) == 1 and writes[0]["order_id"] == order_id, writes
        expected = sorted([(SHIRT, 1, shirt_note), (KIT, 1, kit_note)])
        assert sorted((row["sku"], row["quantity"], row["reason"]) for row in writes[0]["lines"]) == expected
        detail = api(origin, "demo-orders/detail?id=" + order_id, token=token)["order"]
        assert sorted((row["sku"], row["quantity"], row["reason"]) for row in detail["returns"]) == expected
        assert dialog.locator(".sheet-scroll").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        dialog.locator("#close-demo-detail").click()
        expect(opener).to_be_focused()
        assert not errors, errors
    print(f"{engine.name} {width}px: queued edit, independent drafts, exact persisted lines", flush=True)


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
