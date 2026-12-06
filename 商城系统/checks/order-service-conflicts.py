"""Exercise stale return capacity and an interrupted whole-order cancellation."""

import argparse
from pathlib import Path
from runpy import run_path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


journey = run_path(str(Path(__file__).with_name("store-journey.py")))
api, SHIRT, KIT = (journey[key] for key in ("api", "SHIRT", "KIT"))


def check(origin, engine, width, account, scenario):
    token = api(origin, "demo-login", {"account": f"demo-0{account}"})["token"]

    def create(lines):
        body = {"request": str(uuid4()), "lines": lines}
        return api(origin, "demo-orders", body, token)["order"]["id"]

    def order(identity):
        return api(origin, "demo-orders/detail?id=" + identity, token=token)["order"]

    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        if scenario == "return":
            identity = create([{"sku": SHIRT, "quantity": 3}, {"sku": KIT, "quantity": 1}])
            receive_order(origin, identity, token)
        else:
            identity = create([{"sku": KIT, "quantity": 1}])
        page.goto(origin + "/after-sales")
        page.get_by_role("button", name="登录顾客" + ("一" if account == 1 else "二")).click()
        page.locator("#order-query").fill(identity)
        card = page.locator(f'[data-order-id="{identity}"]')

        if scenario == "return":
            card.get_by_role("button", name="退货服务").click()
            detail = page.locator("#demo-order-detail")
            form = detail.locator(".demo-return-form")
            choice = form.get_by_label("选择商品")
            quantity = form.get_by_role("spinbutton")
            reason = form.get_by_label("退货原因")
            add = form.get_by_role("button", name="加入退货清单")
            choice.select_option(KIT)
            reason.fill("保留在清单的套件")
            add.click()
            choice.select_option(SHIRT)
            quantity.fill("3")
            reason.fill("需要更正数量的衣物")
            add.click()
            api(origin, "demo-orders/exchange", {"order_id": identity, "request": str(uuid4()),
                "sku": SHIRT, "quantity": 2, "reason": "另一页面已申请换两件"}, token)
            form.get_by_role("button", name="提交清单（2 项）").click()
            expect(detail.locator("#demo-detail-status")).to_contain_text("剩余可申请数量为 1")
            expect(detail.locator(".demo-exchanges")).to_contain_text("另一页面已申请换两件")
            expect(form.get_by_role("region", name="本次退货清单")).to_contain_text("保留在清单的套件")
            expect(choice).to_have_value(SHIRT)
            expect(quantity).to_have_attribute("max", "1")
            expect(reason).to_have_value("需要更正数量的衣物")
            assert not order(identity)["returns"]
            quantity.fill("1")
            add.click()
            form.get_by_role("button", name="提交清单（2 项）").click()
            expect(detail.locator("#demo-detail-status")).to_have_text("2 项退货申请已登记。")
            assert {(line["sku"], line["quantity"]) for line in order(identity)["returns"]} == {(SHIRT, 1), (KIT, 1)}
        else:
            writes = []

            def drop_reply(route):
                writes.append(route.request.post_data_json)
                assert route.fetch().ok
                route.abort()

            page.route("**/demo-orders/cancel", drop_reply)
            card.get_by_role("button", name="取消整单", exact=True).click()
            card.get_by_role("button", name="确认取消整单").click()
            expect(card).to_have_attribute("data-stage", "cancelled")
            expect(card.get_by_role("button", name="查看详情")).to_be_focused()
            assert writes == [{"order_id": identity}] and order(identity)["stage"] == "cancelled"
    print(f"{engine.name} {width}px: {scenario}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-origin", required=True)
    parser.add_argument("--scenario", choices=("return", "cancel"))
    args = parser.parse_args()
    url = urlsplit(args.isolated_origin)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port or url.port in (8761, 8768) or url.path or url.query or url.fragment:
        parser.error("Provide a disposable loopback store.")
    with sync_playwright() as pw:
        for engine, width, account in ((pw.webkit, 320, 1), (pw.firefox, 1440, 2)):
            for scenario in (args.scenario,) if args.scenario else ("return", "cancel"):
                check(args.isolated_origin, engine, width, account, scenario)
