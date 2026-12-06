"""Verify return and exchange drafts on a disposable ShopFAQ store."""

import argparse
from pathlib import Path
from runpy import run_path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


journey = run_path(str(Path(__file__).with_name("store-journey.py")))
api, SHIRT, KIT = (journey[key] for key in ("api", "SHIRT", "KIT"))


def received_order(origin, token, items):
    order = api(origin, "demo-orders", {"request": str(uuid4()), "lines": items}, token)["order"]
    receive_order(origin, order["id"], token)
    return order["id"]


def check(origin, engine, width, account):
    token = api(origin, "demo-login", {"account": f"demo-0{account}"})["token"]
    order_id = received_order(origin, token, [{"sku": SHIRT, "quantity": 3}, {"sku": KIT, "quantity": 1}])
    other_id = received_order(origin, token, [{"sku": KIT, "quantity": 1}])
    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        writes, errors = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: writes.append(req.post_data_json)
                if req.method == "POST" and urlsplit(req.url).path in {
                    "/api/store/demo-orders/return", "/api/store/demo-orders/exchange"
                } else None)
        page.goto(origin + "/after-sales", wait_until="networkidle")
        login = page.get_by_role("button", name="登录顾客" + ("一" if account == 1 else "二"))
        login.click()

        def order_action(identity, action):
            return page.locator(f'[data-order-id="{identity}"]').get_by_role("button", name=action, exact=True)

        dialog = page.locator("#demo-order-detail")
        close = dialog.locator("#close-demo-detail")
        returns = dialog.locator(".demo-return-form")
        exchanges = dialog.locator(".demo-exchange-form")
        returned_sku = returns.get_by_label("选择商品")
        returned_quantity = returns.get_by_role("spinbutton")
        returned_reason = returns.get_by_label("退货原因")
        exchange_sku = exchanges.get_by_label("选择商品")
        exchange_reason = exchanges.get_by_label("换货原因")
        queue = returns.get_by_role("region", name="本次退货清单")
        add = returns.get_by_role("button", name="加入退货清单")
        return_link = order_action(order_id, "退货服务")
        exchange_link = order_action(order_id, "换货服务")
        shirt_note, kit_note, exchange_note = "退回一件衬衫", "套件的退货说明", "套件的换货说明"

        return_link.click()
        returned_sku.select_option(SHIRT)
        returned_quantity.fill("1")
        returned_reason.fill(shirt_note)
        add.click()
        returned_sku.select_option(KIT)
        returned_reason.fill(kit_note)
        dialog.press("Escape")
        expect(return_link).to_be_focused()

        order_action(other_id, "退货服务").click()
        expect(returned_reason).to_have_value("")
        expect(queue).to_be_hidden()
        close.click()

        return_link.click()
        expect(queue).to_contain_text(shirt_note)
        expect(returned_sku).to_have_value(KIT)
        expect(returned_reason).to_have_value(kit_note)
        close.click()
        expect(return_link).to_be_focused()

        exchange_link.click()
        exchange_sku.select_option(KIT)
        expect(exchange_reason).to_have_value("")
        exchange_reason.fill(exchange_note)
        close.click()
        exchange_link.click()
        expect(exchange_reason).to_have_value(exchange_note)
        assert not writes, writes

        queue.get_by_role("button", name="提交清单（1 项）").click()
        expect(dialog.locator("#demo-detail-status")).to_have_text("退货申请已登记。")
        expect(queue).to_be_hidden()
        expect(returned_reason).to_have_value(kit_note)
        expect(exchange_reason).to_have_value(exchange_note)
        close.click()
        exchange_link.click()
        expect(exchange_reason).to_have_value(exchange_note)

        returned_sku.select_option(SHIRT)
        returned_quantity.fill("2")
        returned_reason.fill("等核对的衬衫数量")
        add.click()
        close.click()
        api(origin, "demo-orders/return",
            {"order_id": order_id, "request": str(uuid4()), "sku": SHIRT, "quantity": 1, "reason": "另一处退回衬衫"}, token)
        return_link.click()
        expect(queue).to_be_hidden()
        expect(returned_sku).to_have_value(SHIRT)
        expect(returned_quantity).to_have_value("2")
        assert not returned_quantity.evaluate("input => input.validity.valid")
        expect(returned_reason).to_have_value("等核对的衬衫数量")
        expect(returns.locator(".detail-inline-status")).to_contain_text("可退数量已变更")

        api(origin, "demo-orders/return",
            {"order_id": order_id, "request": str(uuid4()), "sku": KIT, "quantity": 1, "reason": "另一处已申请"}, token)
        close.click()
        exchange_link.click()
        expect(exchange_sku.locator(f'option[value="{KIT}"]')).to_have_count(0)
        expect(exchange_reason).to_have_value("")
        exchange_sku.select_option(SHIRT)
        exchange_reason.fill("退出时应清除的草稿")
        close.click()
        page.locator("#disconnect").click()
        login.click()
        exchange_link.click()
        expect(exchange_reason).to_have_value("")

        assert len(writes) == 1 and writes[0]["order_id"] == order_id, writes
        assert writes[0]["lines"] == [{"sku": SHIRT, "quantity": 1, "reason": shirt_note}], writes
        records = api(origin, "demo-orders/detail?id=" + order_id, token=token)["order"]["returns"]
        assert sum(record["reason"] == shirt_note and record["sku"] == SHIRT and record["quantity"] == 1
                   for record in records) == 1
        assert not errors, errors
    print(f"{engine.name} {width}px: dismissal, order and service isolation, commit cleanup, changed capacity, logout", flush=True)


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
