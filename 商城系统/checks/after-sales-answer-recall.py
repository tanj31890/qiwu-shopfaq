"""Verify local answer replay via a disposable storefront."""

import argparse
from importlib import import_module
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


history = import_module("after-sales-history-reading")
store = history.store
ASK_LAST = "你上条发给我的话是什么？"
ASK_ALTERNATE = "刚才客服回复了什么？"
NO_HISTORY = "还没有可回看的客服回复"


def verify(engine, width, origin, order):
    with engine.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 840})
        page.goto(origin + "/after-sales", wait_until="networkidle")
        page.get_by_role("button", name="登录顾客一", exact=True).click()
        dialog = history.open_consultation(page, order["id"], "售后与咨询")
        selection = dialog.get_by_label("选择本单商品")
        selection.select_option(history.LAMP)
        output = dialog.locator(".demo-consult-reply .demo-consult-response")
        parts = output.locator(".demo-consult-part")

        def ask(question):
            with page.expect_response(
                lambda reply: reply.url.endswith("/api/store/orders/consult") and reply.status == 200,
                timeout=70_000,
            ) as captured:
                history.ask(dialog, question)
            history.answered(dialog, question)
            response = captured.value
            return response.json(), response.request.post_data_json

        no_history, request = ask(ASK_LAST)
        assert "history" not in request and "recall" not in no_history
        expect(output).to_contain_text(NO_HISTORY)
        ask("这盏台灯要怎么充电？")
        expect(output).to_contain_text("USB-C")
        original = parts.all_text_contents()
        sources = parts.locator("a").evaluate_all("(links) => links.map(link => link.href)")
        assert sources
        for wording in (ASK_LAST, ASK_ALTERNATE):
            response, request = ask(wording)
            assert response.get("recall") == "previous_answer" and response.get("method") == "model"
            allowed = {"question", "context_question", "followup"}
            assert all(turn.keys() <= allowed for turn in request["history"])
            expect(output).to_contain_text("上一轮客服原答")
            assert parts.all_text_contents() == original
            assert parts.locator("a").evaluate_all("(links) => links.map(link => link.href)") == sources

        response, request = ask("请把上一条我发给你的话原样念一遍")
        assert "recall" not in response and response.get("method") == "model"
        assert request["previous_question"] == "这盏台灯要怎么充电？"
        expect(output).to_contain_text(f"「{ASK_ALTERNATE}」")
        response, _ = ask("你刚才回复的灯罩现在是什么颜色？")
        assert "recall" not in response
        expect(output).to_contain_text("陶土色")
        expect(output).to_contain_text("商城订单成交记录")
        selection.select_option(store.KIT)
        ask(ASK_LAST)
        expect(output).to_contain_text(NO_HISTORY)
    print(f"{engine.name} {width}px PASS: verbatim answer and source URLs, reverse roles, "
          "fresh business evidence, no history, SKU isolation", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    target = urlsplit(origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment
            or target.username or target.password):
        parser.error("Use a disposable loopback preview.")
    auth = store.customer(origin, 1)
    key = args.key_file.read_text(encoding="ascii").strip()
    order = store.order(origin, auth, [(history.LAMP, 1), (store.KIT, 1)], received=True, key=key)
    with sync_playwright() as playwright:
        verify(playwright.webkit, 320, origin, order)
        verify(playwright.firefox, 1440, origin, order)


if __name__ == "__main__":
    main()
