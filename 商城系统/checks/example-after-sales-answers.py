"""Check direct answers and quotes against a warmed, model-enabled example-order server."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


ORDER = "CO-1103"
AFTER_SALES_WRITE = re.compile(
    r"/after-sales/(?:claims|recover)|/support/order-line-tickets|/api/store/demo-orders"
)


def verify(origin, engine, width, scenario):
    writes, errors = [], []
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page.set_default_timeout(15000)
        page.on("pageerror", lambda error: errors.append(str(error)))

        def guard(route):
            request = route.request
            path = urlsplit(request.url).path
            if request.method in {"POST", "PUT", "PATCH", "DELETE"} and AFTER_SALES_WRITE.search(path):
                writes.append(path)
                route.abort()
            else:
                route.continue_()

        page.route("**/api/**", guard)
        page.goto(f"{origin}/after-sales?view=service-records", wait_until="domcontentloaded")
        page.get_by_role("button", name="登录顾客一", exact=True).click()
        page.locator("#orders").select_option(ORDER)
        page.locator("#lines").select_option("L1")

        scenario(page)

        assert not writes, writes
        assert not errors, errors
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        print(f"{engine} {width}: {scenario.__name__} passed", flush=True)


def consultation(page):
    guide = page.locator("#service-guide")
    scope = guide.locator("#service-guide-scope")
    question = guide.locator("#service-question")
    answer = guide.locator("#service-guide-answer")
    source = guide.locator("#service-guide-source")
    history = guide.locator("#service-guide-history")

    def ask(text, line="L1"):
        question.fill(text)
        with page.expect_response("**/after-sales/service-guide") as pending:
            guide.locator("#service-suggest").click()
        assert pending.value.ok
        response = pending.value.json()
        assert response["scope"] == {"order_id": ORDER, "line_id": line}
        return response

    guide.locator(":scope > summary").click()
    expect(scope).to_contain_text(f"{ORDER} · 商品行 L1 · 游隼沙滩筛具")
    ask("这个可以干什么")
    expect(answer).to_be_visible()
    expect(answer).to_contain_text(re.compile("筛沙|沙子|沙粒"))
    expect(source).to_have_text("成交商品资料 · 商品用途")
    ask("一盒有几件？")
    expect(answer).to_contain_text(re.compile(r"5\s*件"))
    ask("我买了几盒")
    expect(answer).to_contain_text(re.compile(r"2\s*盒"))
    expect(source).to_have_text("订单记录 · 已购数量")
    age = ask("几岁的孩子适合玩？")
    assert age.get("product_answer", {}).get("field") == "标签适用年龄", age
    assert age["product_answer"]["method"] == "model", age
    expect(answer).to_contain_text("六岁以上")
    expect(answer).to_contain_text("内含小零件")
    expect(source).to_have_text("模型匹配 · 标签适用年龄")
    if age["product_answer"].get("evidence"):
        expect(guide.locator("#service-guide-evidence")).to_have_text(age["product_answer"]["evidence"])
    history.locator("summary").click()
    expect(history.locator("li strong")).to_have_text(["我买了几盒", "一盒有几件？", "这个可以干什么"])
    history.locator("summary").click()

    fields = guide.locator("#service-guide-fields")
    ask("今天天气怎么样？")
    expect(answer).to_contain_text("游隼沙滩筛具")
    expect(guide.locator("#service-guide-actions button")).to_have_count(3)
    expect(fields).to_be_visible()
    question.fill("我量的实物有多宽？")
    expect(fields).to_be_hidden()
    unresolved = ask("我量的实物有多宽？")
    assert unresolved.get("product_answer", {}).get("method") == "clarify", unresolved
    expect(source).not_to_contain_text("模型")
    fields.locator("summary").click()
    with page.expect_response("**/after-sales/service-guide") as pending:
        fields.get_by_role("button", name="标签适用年龄", exact=True).click()
    manual = pending.value.json()
    assert manual["scope"] == {"order_id": ORDER, "line_id": "L1"}, manual
    assert manual["product_answer"]["method"] == "direct", manual
    expect(source).to_have_text("成交商品资料 · 标签适用年龄")
    expect(answer).to_contain_text("六岁以上")
    expect(fields).to_be_hidden()

    ask("少了一件怎么办？")
    expect(answer).to_contain_text("少发或缺件")
    expect(source).to_have_text("办理指引")
    guide.get_by_role("button", name="选择遇到的问题").click()
    expect(page.locator("#issue")).to_be_focused()
    ask("这件商品的退款金额是多少")
    expect(answer).to_contain_text(re.compile(r"¥\s*0\.00"))
    expect(source).to_have_text("订单记录")
    ask("这个包裹的运单显示到哪了？")
    expect(answer).to_contain_text("DEMO-O1103-1")
    expect(answer).to_contain_text("DEMO-O1103-2")
    expect(answer).not_to_contain_text(re.compile(r"¥\s*0\.00"))

    ask("查一下这件的退款金额和包裹到哪了")
    cards = guide.locator(".service-task")
    expect(cards.locator("h3")).to_have_text(["退款记录", "包裹进度"])
    expect(cards.locator(".service-task-scope")).to_have_text([f"{ORDER} · 商品行 L1"] * 2)
    cards.first.get_by_role("button", name="查看本商品行的退款").click()
    expect(cards.first.locator(".service-task-answer")).to_contain_text("已记账退款 ¥0.00")
    cards.last.get_by_role("button", name="查看本商品行的包裹记录").click()
    expect(cards.last.locator(".service-task-answer")).to_contain_text("DEMO-O1103-2")
    expect(cards.first.locator(".service-task-answer")).to_be_visible()

    page.locator("#lines").select_option("L2")
    expect(question).to_have_value("")
    expect(answer).to_be_hidden()
    expect(fields).to_be_hidden()
    expect(history).to_be_hidden()
    expect(history.locator("li")).to_have_count(0)
    expect(cards).to_have_count(0)
    guide.locator(":scope > summary").click()
    expect(scope).to_contain_text(f"{ORDER} · 商品行 L2 · 木岬声光模型船")
    ask("这个可以干什么", line="L2")
    expect(answer).to_be_visible()
    expect(answer).to_contain_text(re.compile("声光|声音|灯光|模型船"))
    expect(answer).not_to_contain_text(re.compile("筛沙|DEMO-O1103-2"))
    battery = ask("要装几节几号电池？", line="L2")
    assert battery.get("product_answer", {}).get("field") == "电池规格", battery
    assert battery["product_answer"]["method"] == "model", battery
    expect(answer).to_contain_text("两节七号电池")
    expect(answer).not_to_contain_text("六岁以上")
    expect(source).to_have_text("模型匹配 · 电池规格")


def cold_model_resume(page):
    guide = page.locator("#service-guide")
    input_box = guide.locator("#service-question")
    draft = "几岁的孩子适合玩？"
    questions = []
    ready = False

    def guide_response(route):
        payload = route.request.post_data_json
        questions.append((payload["question"], payload["line_id"]))
        if len(questions) == 2:
            route.fulfill(json={"scope": {"order_id": ORDER, "line_id": "L1"},
                                "product_answer": {"field": "标签适用年龄", "method": "model", "text": "六岁以上。"}})
        else:
            route.fulfill(json={"scope": {"order_id": ORDER, "line_id": payload["line_id"]},
                                "product_model_preparing": True})

    page.route("**/after-sales/service-guide", guide_response)
    page.route("**/api/commerce/field-suggestions", lambda route: route.fulfill(json={"enabled": True, "ready": ready}))
    guide.locator(":scope > summary").click()
    input_box.fill(draft)
    guide.locator("#service-suggest").click()
    expect(guide.locator("#service-guide-status")).to_contain_text("正在加载商品模型")
    expect(page.locator("#lines")).to_be_enabled()
    ready = True
    expect(guide.locator("#service-guide-answer")).to_contain_text("六岁以上")
    expect(guide.locator("#service-guide-source")).to_have_text("模型匹配 · 标签适用年龄")
    assert questions == [(draft, "L1"), (draft, "L1")], questions

    ready = False
    guide.locator("#service-suggest").click()
    expect(guide.locator("#service-guide-status")).to_contain_text("正在加载商品模型")
    page.locator("#lines").select_option("L2")
    ready = True
    expect(guide.locator("#service-guide-status")).to_be_hidden()
    expect(input_box).to_have_value("")
    page.wait_for_timeout(1200)  # Allow the previous line's scheduled readiness check to elapse.
    assert questions == [(draft, "L1")] * 3, questions


def contextual_consultation_fallback(page):
    guide = page.locator("#service-guide")
    question = guide.locator("#service-question")
    answer = guide.locator("#service-guide-answer")
    source = guide.locator("#service-guide-source")
    actions = guide.locator("#service-guide-actions")
    confirm = guide.locator("#service-guide-confirm")
    mode = "fields"

    def stub(route):
        scope = {"order_id": ORDER, "line_id": "L1"}
        result = {"scope": scope, "intent": None}
        if route.request.post_data_json["question"] == "标签适用年龄":
            result["product_answer"] = {"method": "direct", "field": "标签适用年龄", "text": "包装标注适合六岁以上。"}
        elif mode == "fields":
            result["consultation_followup"] = {
                "subject": "游隼沙滩筛具", "text": "可点选这件游隼沙滩筛具的下列规格。",
                "fields": [{"name": "未记录的字段"}, {"name": "标签适用年龄"}],
            }
        elif mode == "unclear":
            result["product_answer"] = {"method": "clarify", "text": "请再确认你问的是备用铲吗？",
                                        "understanding": {"model": "package_parser", "kind": "included", "object": "备用铲"}}
        elif mode == "failure":
            route.fulfill(status=503, json={"error": "unavailable"})
            return
        else:
            result["scope_confirmation_required"] = True
        route.fulfill(json=result)

    def ask(text):
        question.fill(text)
        with page.expect_response("**/after-sales/service-guide"):
            guide.locator("#service-suggest").click()

    page.route("**/after-sales/service-guide", stub)
    guide.locator(":scope > summary").click()
    ask("我想核对包装上的东西")
    expect(answer).to_have_text("可点选这件游隼沙滩筛具的下列规格。")
    expect(source).to_have_text("核对提示")
    expect(actions.get_by_role("button").first).to_have_text("标签适用年龄")
    expect(actions.get_by_role("button", name="未记录的字段")).to_have_count(0)
    with page.expect_response("**/after-sales/service-guide") as selected:
        actions.get_by_role("button", name="标签适用年龄", exact=True).click()
    assert selected.value.request.post_data_json["question"] == "标签适用年龄"
    expect(answer).to_contain_text("六岁以上")
    expect(source).to_have_text("成交商品资料 · 标签适用年龄")

    mode = "unclear"
    ask("有配备用件吗？")
    expect(answer).to_contain_text("备用铲")
    confirm.get_by_text("更正物品或核对数量", exact=True).click()
    expect(confirm.locator("#service-confirm-kind")).to_have_value("included")
    expect(confirm.locator("#service-confirm-object")).to_have_value("备用铲")

    mode = "failure"
    ask("我还要核对另一项规格")
    expect(answer).to_contain_text("暂时无法读取答案")
    expect(source).to_have_text("连接提示")
    expect(confirm).to_be_hidden()

    mode = "scope"
    ask("查其他订单")
    expect(guide.locator("#service-guide-status")).to_contain_text("与当前选择无法核对")
    expect(confirm).to_be_hidden()


def manual_product_confirmation(page):
    guide = page.locator("#service-guide")
    question = guide.locator("#service-question")
    confirm = guide.locator("#service-guide-confirm")
    kind = confirm.locator("#service-confirm-kind")
    item = confirm.locator("#service-confirm-object")
    source = guide.locator("#service-guide-source")
    answer = guide.locator("#service-guide-answer")
    original = "我量的实物有多宽？"

    def ask(text):
        question.fill(text)
        with page.expect_response("**/after-sales/service-guide") as response:
            guide.locator("#service-suggest").click()
        assert response.value.ok

    guide.locator(":scope > summary").click()
    ask("一盒有几件？")
    expect(answer).to_be_visible()
    expect(confirm).to_be_hidden()
    ask(original)
    expect(confirm).to_be_visible()
    confirm.locator("summary").click()
    kind.select_option("count")
    confirm.locator("#service-confirm-submit").click()
    expect(item).to_be_focused()
    item.fill("筛具")
    with page.expect_response("**/after-sales/service-guide") as response:
        item.press("Enter")
    assert response.value.ok
    payload = response.value.request.post_data_json
    assert payload["question"] == original and payload["confirmed_product_query"] == {"kind": "count", "object": "筛具"}
    assert response.value.json()["product_answer"]["confirmed_scope"] is True
    expect(question).to_have_value(original)
    expect(guide.locator("#service-guide-reply")).to_be_focused()
    expect(source).to_have_text("手动核对 · 成交商品资料")
    expect(answer).to_contain_text(re.compile(r"5\s*件"))

    ask(original)
    confirm.locator("summary").click()
    kind.select_option("included")
    item.fill("替换螺丝")
    with page.expect_response("**/after-sales/service-guide") as response:
        confirm.locator("#service-confirm-submit").click()
    unavailable = response.value.json()["product_answer"]
    assert unavailable["confirmed_scope"] and unavailable["method"] == "clarify", unavailable
    expect(answer).to_contain_text("替换螺丝")
    expect(source).to_have_text("手动核对 · 成交商品资料")

    ask(original)
    confirm.locator("summary").click()
    kind.select_option("included")
    item.fill("备用铲")
    page.locator("#orders").select_option("CO-1105")
    expect(confirm).to_be_hidden()
    expect(item).to_have_value("")
    expect(kind).to_have_value("")
    expect(question).to_have_value("")


def manual_issue_and_quote(page):
    issue = page.locator("#issue")
    kind, opened, quantity = (page.locator(f"#{field}") for field in ("kind", "opened", "quantity"))
    quote = page.locator("#quote-result")
    ticket = page.locator("#ticket-form")
    issue_region = page.locator("#issue-handling")

    expect(kind).to_be_enabled()
    kind.select_option("return")
    opened.select_option("false")

    with page.expect_response("**/after-sales/quote") as pending:
        page.locator("#quote").click()
    assert pending.value.ok
    payload = pending.value.request.post_data_json
    assert payload == dict(order_id=ORDER, line_id="L1", kind="return", quantity=1, opened=False), payload
    expect(quote.locator(".quote-outcome-amount")).to_contain_text("¥41.90")
    issue.select_option("multiple")
    expect(ticket).to_be_visible()
    expect(ticket.locator("#ticket-scope")).to_contain_text(f"{ORDER} · 游隼沙滩筛具")
    expect(quote.locator(".quote-outcome-amount")).to_be_visible()
    expect(quote.locator(".quote-outcome-amount")).to_contain_text("¥41.90")
    expect(kind).to_have_value("return")
    expect(opened).to_have_value("false")
    expect(quantity).to_have_value("1")
    expect(issue_region.locator("#ticket-form")).to_be_visible()
    expect(issue_region.locator("#quote-result, #create-form")).to_have_count(0)

    page.locator("#lines").select_option("L2")
    expect(quote).to_be_hidden()
    expect(ticket).to_be_hidden()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?", default=os.getenv("BASE"))
    args = parser.parse_args()
    if not args.origin:
        parser.error("Provide an origin or set BASE.")
    scenarios = (consultation, cold_model_resume, contextual_consultation_fallback,
                 manual_product_confirmation, manual_issue_and_quote)
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(verify, args.origin.rstrip("/"), engine, width, scenario)
                for engine, width in (("webkit", 320), ("firefox", 1440)) for scenario in scenarios]
        failures = []
        for job in jobs:
            try:
                job.result()
            except Exception as error:
                failures.append(error)
        if failures:
            raise ExceptionGroup("Example after-sales browser checks failed", failures)


if __name__ == "__main__":
    main()
