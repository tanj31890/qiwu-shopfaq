"""Check startup recovery and separate drafts for purchased product consultations."""

import argparse
from time import monotonic, sleep
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
import requests


MODEL = "/api/commerce/field-suggestions"
CONSULT = "/api/store/orders/consult"
ORDER = "CO-1101"
QUESTION = "原单什么时候签收的，这件晾衣架折起来多厚？"
FOLLOW_UP_DRAFT = "补问一下，这个能承受多重？"
OTHER_DRAFT = "这件具体是什么材质？"


def wait_for_model(origin):
    deadline = monotonic() + 90
    while monotonic() < deadline:
        try:
            status = requests.get(origin + MODEL, timeout=5).json()
            if status.get("ready"):
                return
        except (requests.RequestException, ValueError):
            pass
        sleep(1)
    raise AssertionError("The model did not finish loading")


def browser_check(origin, browser_type, width):
    with browser_type.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 820}, reduced_motion="reduce")
        page.goto(origin + "/after-sales", wait_until="networkidle")
        page.get_by_role("button", name="登录顾客一", exact=True).click()
        card = page.locator(f'[data-order-id="{ORDER}"]')
        card.get_by_role("button", name="售后与咨询", exact=True).click()
        dialog = page.get_by_role("dialog", name="订单详情")
        selection = dialog.get_by_label("选择本单商品")
        selection.select_option("L2")
        question = dialog.get_by_label("咨询这件商品")
        reply = dialog.locator(".demo-consult-reply")
        bodies = []
        polls = []

        def consult_after_loading(route):
            bodies.append(route.request.post_data_json)
            if len(bodies) == 1:
                route.fulfill(status=503, json={
                    "code": "consultation_model_loading", "error": "商品模型正在加载，请稍后重试。"
                })
            else:
                route.continue_()

        def readiness(route):
            polls.append(True)
            if len(polls) == 1:
                route.fulfill(status=503, json={"error": "暂时无法读取模型状态。"})
            else:
                route.fulfill(json={"enabled": True, "ready": len(polls) > 2})

        page.route(origin + CONSULT, consult_after_loading)
        page.route(origin + MODEL, readiness)
        question.fill(QUESTION)
        dialog.get_by_role("button", name="咨询客服", exact=True).click()
        expect(reply).to_contain_text("正在加载商品模型")
        expect(dialog.get_by_role("button", name="核对成交规格", exact=True)).to_be_disabled()
        question.fill(FOLLOW_UP_DRAFT)
        with page.expect_response(lambda response: response.url == origin + CONSULT and response.ok):
            selection.select_option("L3")
            question.fill(OTHER_DRAFT)
            expect(reply).not_to_contain_text("正在加载商品模型")
        expect(question).to_have_value(OTHER_DRAFT)
        expect(reply).not_to_contain_text("78")
        selection.select_option("L2")
        expect(reply).to_contain_text("78")
        expect(reply).to_contain_text("签收日期")
        expect(question).to_have_value(FOLLOW_UP_DRAFT)
        expect(dialog.get_by_role("button", name="核对成交规格", exact=True)).to_be_enabled()
        assert len(bodies) == 2 and bodies[0] == bodies[1]
        assert bodies[0] == {"order_id": ORDER, "sku": "L2", "question": QUESTION}
        assert len(polls) == 3
        selection.select_option("L3")
        expect(question).to_have_value(OTHER_DRAFT)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(f"{browser_type.name} {width}: model just-in-time retry and per-product draft isolation passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    target = urlsplit(args.origin)
    if target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port or target.port in (8761, 8768):
        parser.error("Use a disposable loopback preview")
    wait_for_model(args.origin)
    with sync_playwright() as session:
        browser_check(args.origin, session.webkit, 320)
        browser_check(args.origin, session.firefox, 1440)
