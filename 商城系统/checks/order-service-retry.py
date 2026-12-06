"""Verify that interrupted customer service submissions resume with their original request."""

import argparse
from pathlib import Path
from runpy import run_path
from urllib.parse import urlsplit
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright


helpers = run_path(str(Path(__file__).with_name("after-sales-draft-recovery.py")))
api, received_order = (helpers[key] for key in ("api", "received_order"))
FIRST_SKU, SECOND_SKU = "SIM-TOTE-1", "SIM-ROLL-1"
LABELS = {"issue": "商品问题登记", "return": "退货申请", "exchange": "换货申请"}


def check(origin, engine, width, account, baseline):
    credential = api(origin, "demo-login", {"account": f"demo-0{account}"})["token"]
    order_id = received_order(origin, credential, [{"sku": FIRST_SKU, "quantity": 3}, {"sku": SECOND_SKU, "quantity": 2}])
    separate_id = received_order(origin, credential, [{"sku": SECOND_SKU, "quantity": 1}])

    def order(identity=order_id):
        return api(origin, "demo-orders/detail?id=" + identity, token=credential)["order"]

    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        login_name = "登录顾客" + ("一" if account == 1 else "二")
        dialog = page.locator("#demo-order-detail")
        status = dialog.locator("#demo-detail-status")
        detail_url = "**/demo-orders/detail?*"

        def open_order(identity, action="查看详情"):
            page.locator("#order-query").fill(identity)
            card = page.locator(f'[data-order-id="{identity}"]')
            if not dialog.is_visible():
                card.get_by_role("button", name=action, exact=True).click()
            expect(dialog.locator(".order-detail-overview")).to_contain_text(identity)

        def submit(kind, note, issue="shortage", add_to_queue=False):
            service = dialog.get_by_role("tab", name="售后办理", exact=True)
            if service.is_visible():
                service.click()
            if kind == "issue":
                section = dialog.locator(f'[id="demo-line-issue-{FIRST_SKU}"]')
                if section.get_attribute("open") is None:
                    section.locator("summary").click()
                section.get_by_label("遇到的问题").select_option(issue)
                section.locator("textarea").fill(note)
                section.get_by_role("button", name="确认登记").click()
            else:
                form = dialog.locator(".demo-" + kind + "-form")
                if not form.is_visible():
                    form.locator("..").locator("summary").click()
                form.get_by_label("选择商品").select_option(FIRST_SKU)
                form.locator("textarea").fill(note)
                if add_to_queue:
                    form.get_by_role("button", name="加入退货清单").click()
                    form.get_by_label("选择商品").select_option(SECOND_SKU)
                    form.locator("textarea").fill("套件退货的单独说明")
                    form.get_by_role("button", name="加入退货清单").click()
                    form.get_by_role("button", name="提交清单（2 项）").click()
                else:
                    form.get_by_role("button", name="提交" + LABELS[kind]).click()

        page.goto(origin + "/after-sales")
        page.get_by_role("button", name=login_name).click()
        for kind in (("issue", "return", "exchange") if not baseline else ("issue", "exchange")):
            route_url = "**/demo-orders/" + kind
            note = "缺少一件配件" if kind == "issue" else "包装内规格与订单不符"
            before = order()
            posts = []
            writes = "issues" if kind == "issue" else kind + "s"
            does_commit = kind != "exchange" or baseline

            def lose_reply(route):
                posts.append(route.request.post_data_json)
                if does_commit:
                    assert route.fetch().ok
                route.abort()

            def lose_detail(route):
                assert "check=" in route.request.url
                route.abort()

            page.route(route_url, lose_reply, times=1)
            open_order(order_id)
            page.route(detail_url, lose_detail)
            submit(kind, note, add_to_queue=kind == "return")
            expect(dialog.get_by_role("status").filter(has_text="暂时无法确认操作结果")).to_be_visible()
            page.unroute(detail_url, lose_detail)
            assert len(order()[writes]) == (0 if not does_commit else 2 if kind == "return" else 1)
            if kind == "return":
                dialog.locator("#close-demo-detail").click()
                open_order(order_id, "退货服务")
                expect(status).to_contain_text("已找回")
                assert {(row["sku"], row["quantity"], row["reason"]) for row in order()["returns"]} == {
                    (FIRST_SKU, 1, note), (SECOND_SKU, 1, "套件退货的单独说明"),
                }
                expect(dialog.get_by_role("button", name="按原内容重试退货申请")).to_have_count(0)
                assert not order(separate_id)["returns"]
                dialog.locator("#close-demo-detail").click()
                continue

            def stale_detail(route):
                if "id=" + order_id in route.request.url:
                    route.fulfill(json={"order": before})
                else:
                    route.continue_()

            page.route(detail_url, stale_detail)
            page.reload()
            if baseline:
                page.get_by_role("button", name=login_name).click()
                open_order(order_id)
            else:
                expect(page.locator("#customer")).to_contain_text(f"CUST00{account}")
                expect(dialog.locator(".order-detail-overview")).to_contain_text(order_id)
            page.unroute(detail_url, stale_detail)
            if baseline:
                submit(kind, note)
                expect(status).to_contain_text("已登记")
                assert len(order()[writes]) == 2
                print(f"{engine.name} {width}px old {kind}: {len(order()[writes])} records for one action", flush=True)
            else:
                resume = dialog.get_by_role("button", name="按原内容重试" + LABELS[kind])
                expect(resume).to_be_visible()
                dialog.locator("#close-demo-detail").click()
                open_order(separate_id)
                expect(resume).to_have_count(0)
                dialog.locator("#close-demo-detail").click()
                page.route(detail_url, stale_detail)
                open_order(order_id)
                service = dialog.get_by_role("tab", name="售后办理", exact=True)
                if service.get_attribute("aria-selected") != "true":
                    service.click()
                page.unroute(detail_url, stale_detail)
                if kind == "issue":
                    submit(kind, "在结果待确认时改写的原因")
                    expect(status).to_have_text("请先确认上一次提交的结果。")
                    assert len(order()["issues"]) == 1

                def observe_retry(route):
                    posts.append(route.request.post_data_json)
                    route.continue_()

                page.route(route_url, observe_retry, times=1)
                resume.click()
                expect(status).to_contain_text("已登记")
                expect(resume).to_have_count(0)
                assert len(posts) == 2 and posts[0] == posts[1], posts
                assert len(order()[writes]) == 1 and not order(separate_id)[writes]
                if kind == "issue":
                    submit(kind, "稍后核对出包装另一处破损", issue="damage")
                    expect(status).to_contain_text("已登记")
                    assert {row["issue"] for row in order()["issues"]} == {"shortage", "damage"}
            dialog.locator("#close-demo-detail").click()
    print(f"{engine.name} {width}px {'old version' if baseline else 'return, exchange and receipt report recovery'}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-origin", required=True)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    url = urlsplit(args.isolated_origin)
    if url.scheme != "http" or url.hostname != "127.0.0.1" or not url.port or url.port in (8761, 8768) or url.path or url.query or url.fragment:
        parser.error("Provide a disposable loopback store.")
    with sync_playwright() as pw:
        for engine, width, account in ((pw.webkit, 320, 1), (pw.firefox, 1440, 2)):
            check(args.isolated_origin, engine, width, account, args.baseline)
