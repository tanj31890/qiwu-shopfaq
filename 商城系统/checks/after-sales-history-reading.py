"""Keep consultation context, reading position and cited link focus."""

import argparse
from importlib import import_module
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


store = import_module("store-order-service")
LAMP = "RETAIL-pablo-52169678946584"
CONSULT_ROUTE = "**/api/store/orders/consult"


def open_consultation(page, order_id, button):
    page.locator(f'[data-order-id="{order_id}"]').get_by_role("button", name=button, exact=True).click()
    dialog = page.get_by_role("dialog", name="订单详情")
    expect(dialog).to_be_visible()
    return dialog


def ask(dialog, question):
    dialog.get_by_label("咨询这件商品").fill(question)
    dialog.get_by_role("button", name="咨询客服").click()


def answered(dialog, question, *, timeout=15000):
    expect(dialog.locator(".demo-consult-reply .demo-consult-asked")).to_contain_text(question, timeout=timeout)


def hold_answer(page, dialog, question):
    waiting = []
    page.route(CONSULT_ROUTE, lambda route: waiting.append(route), times=1)
    ask(dialog, question)
    expect(dialog.locator(".demo-consult-progress")).to_be_visible()
    assert len(waiting) == 1
    return waiting[0]


def read_history(page, order_id, origin):
    dialog = open_consultation(page, order_id, "售后与咨询")
    product = dialog.get_by_label("选择本单商品")
    product.select_option("L3")
    for question in ("把这单和商品说明归纳一下", "什么时候不能退货？", "核对成交规格"):
        ask(dialog, question)
        answered(dialog, question)

    question = "结合订单总结商品说明"
    route = hold_answer(page, dialog, question)
    history = dialog.locator(".demo-consult-history")
    history.locator("summary").press("Enter")
    older = history.locator(".demo-consult-response").first
    older.evaluate("element => element.scrollIntoView({block:'start'})")
    original = older.element_handle()
    top = older.bounding_box()["y"]
    route.continue_()
    answered(dialog, question)
    expect(history.locator("li")).to_have_count(3)
    assert original.evaluate("element => element.isConnected")
    assert abs(older.bounding_box()["y"] - top) <= 3
    assert dialog.locator("#demo-detail-content").evaluate("el => el.scrollWidth <= el.clientWidth")

    draft = "换一页回来继续这条未提交的问题"
    composer = dialog.get_by_label("咨询这件商品")
    composer.fill(draft)
    product.select_option("L2")
    expect(composer).to_have_value("")
    product.select_option("L3")
    expect(composer).to_have_value(draft)
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    page.get_by_role("navigation", name="主导航").get_by_role("link", name="商品对比").click()
    page.wait_for_url("**/compare*")
    expect(page.locator("#open-picker")).to_be_enabled()
    page.go_back()
    open_consultation(page, order_id, "售后与咨询")
    expect(product).to_have_value("L3")
    expect(composer).to_have_value(draft)
    answered(dialog, question)
    page.keyboard.press("Escape")


def retain_source_focus(page, order_id):
    dialog = open_consultation(page, order_id, "订单咨询")
    ask(dialog, "按说明要怎么充电")
    answered(dialog, "按说明要怎么充电")
    expect(dialog.locator(".demo-consult-reply")).to_contain_text("USB-C")
    ask(dialog, "核对成交规格")
    answered(dialog, "核对成交规格")
    question = "这一件原实付多少？"
    route = hold_answer(page, dialog, question)
    history = dialog.locator(".demo-consult-history")
    history.locator("summary").press("Enter")
    sources = history.locator(".demo-consult-source a")
    source = sources.first
    expect(source).to_have_attribute("href", re.compile(r"^https://pablodesigns.com/"))
    source.focus()
    expect(source).to_be_focused()
    route.continue_()
    answered(dialog, question)
    expect(source).to_be_focused()


def consult_composer(page):
    dialog = open_consultation(page, "CO-1101", "售后与咨询")
    dialog.get_by_label("选择本单商品").select_option("L2")
    prompts = dialog.locator(".demo-consult-prompts")
    expect(prompts.get_by_role("button", name="核对成交规格")).not_to_be_visible()
    prompts.locator("summary").press("Enter")
    expect(prompts.get_by_role("button", name="核对成交规格")).to_be_visible()
    prompts.locator("summary").press("Enter")
    composer = dialog.get_by_label("咨询这件商品")
    question = "这件成交价多少，折叠外厚和折叠总高各是多少？"
    composer.fill(question)
    page.reload(wait_until="networkidle")
    expect(composer).to_have_value(question)
    composer.press("Control+Enter")
    answered(dialog, question, timeout=35000)
    parts = dialog.locator(".demo-consult-reply .demo-consult-part")
    expect(parts).to_have_count(3)
    for i, value in enumerate(("119.00", "78 毫米", "111 厘米")):
        expect(parts.nth(i)).to_contain_text(value)
    expect(composer).to_have_value("")
    dialog.get_by_role("button", name="继续提问", exact=True).click()
    expect(composer).to_be_focused()
    asked = "筛沙用的这一盒有几把小铲子？请查 CO-1103"
    ask(dialog, asked)
    answered(dialog, asked)
    dialog.get_by_role("button", name="回到商品选择", exact=True).click()
    expect(dialog.get_by_label("选择本单商品")).to_be_focused()
    assert dialog.locator("#demo-detail-content").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.keyboard.press("Escape")


def recall_last_question(page, order_id):
    dialog = open_consultation(page, order_id, "订单咨询")
    reply = dialog.locator(".demo-consult-reply .demo-consult-response")
    ordinal = "第四个问题是什么"
    fourth = "你知道什么"
    for question in ("按说明要怎么充电", "核对成交规格", "这一件原实付多少？", fourth, ordinal):
        ask(dialog, question)
        answered(dialog, question)
    expect(reply).to_contain_text(f"「{fourth}」")

    def check_original(question, previous):
        with page.expect_response(lambda response: response.url.endswith("/api/store/orders/consult")) as response:
            ask(dialog, question)
        answered(dialog, question)
        result = response.value.json()
        assert result.get("method") == "model" and result.get("source") == "本商品咨询记录", result
        history = response.value.request.post_data_json["history"]
        assert history[-1]["question"] == previous, history
        expect(reply).to_contain_text(f"「{previous}」")
        return history[-1]["context_question"]

    context = check_original("上个问题是什么", ordinal)
    assert context == fourth, context
    for previous, paraphrase in (
        ("这盏灯充满大约要多久？", "我刚刚打的那句话原样念一下"),
        ("这件灯买的是哪种木头？", "紧挨这句之前发出去的那句，你读一遍。"),
        ("这个灯的触摸开关在哪里？", "我上一条发的啥？"),
        ("这单成交时总共付了多少？", "挨着这句前头我打的那句话，能给我照念吗？"),
        ("灯的颜色可以调节吗？", "请把上一条我发给你的话原样念一遍"),
        ("这灯配的是哪种充电线？", "复读一下你接到的那条我写的话吧"),
    ):
        ask(dialog, previous)
        answered(dialog, previous)
        check_original(paraphrase, previous)

    previous = "这盏灯充电需要多久？"
    ask(dialog, previous)
    answered(dialog, previous)
    assistant_wording = "请把上一条你发给我的话原样念一遍"
    ask(dialog, assistant_wording)
    answered(dialog, assistant_wording, timeout=35000)
    expect(reply).not_to_contain_text(f"「{previous}」")

    product_question = "上个问题先放着，这灯的灯罩什么颜色？"
    ask(dialog, product_question)
    answered(dialog, product_question)
    expect(reply).to_contain_text("陶土色")
    expect(reply).to_contain_text("商城订单成交记录")


def recall_earlier_topic(page):
    dialog = open_consultation(page, "CO-1101", "售后与咨询")
    product = dialog.get_by_label("选择本单商品")
    reply = dialog.locator(".demo-consult-reply")
    product.select_option("L2")
    first = "折叠总高和折叠外厚分别是多少？"
    second = "这件成交单价是多少？"
    repeat = "你刚说的是多少来着？"
    recall = "最开始那条问题的第二项再说一次。"
    source = "依据是什么？"
    for question, terms in ((first, ("111 厘米", "78 毫米")), (second, ("¥119.00",)), (repeat, ("¥119.00",))):
        ask(dialog, question)
        answered(dialog, question)
        for term in terms:
            expect(reply).to_contain_text(term)

    with page.expect_request(lambda req: req.url.endswith("/api/store/orders/consult")) as request:
        ask(dialog, recall)
    answered(dialog, recall)
    expect(reply).to_contain_text("78 毫米")
    expect(reply).to_contain_text("成交商品资料")
    expect(reply).not_to_contain_text("111 厘米")
    expect(reply).not_to_contain_text("¥119.00")
    posted = request.value.post_data_json
    assert posted["sku"] == "L2"
    assert posted["previous_question"] == second
    assert [turn["question"] for turn in posted["history"]] == [first, second, repeat]
    assert all(turn.keys() == {"question", "context_question"} for turn in posted["history"])

    page.reload()
    expect(product).to_have_value("L2")
    ask(dialog, source)
    answered(dialog, source)
    expect(reply).to_contain_text("78 毫米")
    expect(reply).to_contain_text("成交商品资料")
    expect(reply).not_to_contain_text("111 厘米")
    product.select_option("L3")
    with page.expect_request(lambda req: req.url.endswith("/api/store/orders/consult")) as switched:
        ask(dialog, "核对成交规格")
    answered(dialog, "核对成交规格")
    expect(reply).to_contain_text("映枫儿童雨衣")
    assert switched.value.post_data_json["sku"] == "L3"
    assert all(turn["question"] not in {first, second, repeat, recall, source}
               for turn in switched.value.post_data_json.get("history", []))
    page.keyboard.press("Escape")


def follow_offered_fields(page):
    dialog = open_consultation(page, "CO-1103", "售后与咨询")
    dialog.get_by_label("选择本单商品").select_option("L1")
    reply = dialog.locator(".demo-consult-reply")
    first = "这个大概多大"
    ask(dialog, first)
    answered(dialog, first)
    expect(reply).to_contain_text(re.compile(r"尺寸|大小"))
    expect(reply).to_contain_text(re.compile(r"未列|没有|未查"))
    offer = dialog.get_by_role("group", name="继续核对", exact=True)
    fields = ("标签适用年龄", "小零件警示", "每盒筛具数")
    for field in fields:
        expect(offer.get_by_role("button", name=field, exact=True)).to_be_visible()
    expect(offer.get_by_role("button", name="查看全部", exact=True)).to_be_visible()

    with page.expect_request(lambda req: req.url.endswith("/api/store/orders/consult")) as request:
        ask(dialog, "都显示")
    answered(dialog, "都显示")
    sent = request.value.post_data_json["history"][-1]["followup"]
    assert sent["kind"] == "purchase_fields" and set(sent["fields"]) == set(fields), sent
    for text in ("六岁以上", "内含小零件", re.compile(r"5\s*件"), "成交商品资料"):
        expect(reply).to_contain_text(text)

    question = "算了重复一下第一个问题是什么"
    ask(dialog, question)
    answered(dialog, question)
    expect(reply.locator(".demo-consult-response")).to_contain_text(first)

    previous_menu = "第一轮列的选项，都显示"
    ask(dialog, previous_menu)
    answered(dialog, previous_menu)
    expect(reply).to_contain_text("六岁以上")
    expect(reply).to_contain_text("内含小零件")
    expect(reply).to_contain_text(re.compile(r"5\s*件"))
    page.keyboard.press("Escape")


def retain_long_conversation(page):
    dialog = open_consultation(page, "CO-1103", "售后与咨询")
    composer = dialog.get_by_label("咨询这件商品")
    for question in ("这件的成交单价是多少？", "本订单这盒筛具买了几件？") * 7:
        ask(dialog, question)
        expect(composer).to_have_value("", timeout=15000)
        answered(dialog, question)
    page.reload(wait_until="networkidle")
    expect(dialog).to_be_visible()
    expect(dialog.get_by_label("选择本单商品")).to_have_value("L1")
    history = dialog.locator(".demo-consult-history")
    history.locator("summary").click()
    expect(history.locator("li")).to_have_count(17)
    expect(history.locator("li").first).to_contain_text("这个大概多大")
    first = "我在第一轮是怎么问的？"
    with page.expect_request(lambda req: req.url.endswith("/api/store/orders/consult")) as request:
        ask(dialog, first)
    sent = request.value.post_data_json
    assert sent["history_start"] == 1 and len(sent["history"]) == 18, sent
    answered(dialog, first)
    expect(dialog.locator(".demo-consult-reply .demo-consult-response")).to_contain_text("这个大概多大")

    # Reopen a session saved by the preceding version, which kept up to 12 turns
    # but did not record whether any earlier turns had already been discarded.
    page.add_init_script("""(() => {
      const key = 'shopfaq:order-consultations:v1';
      if (sessionStorage.getItem('fixture:old-consultation-loaded')) return;
      const saved = JSON.parse(sessionStorage.getItem(key));
      const order = saved.orders.find(item => item.id === 'CO-1103');
      const turn = order.turns.find(([sku]) => sku === 'L1')[1];
      turn.history = turn.history.slice(-12);
      delete turn.firstRound;
      sessionStorage.setItem(key, JSON.stringify(saved));
      sessionStorage.setItem('fixture:old-consultation-loaded', '1');
    })()""")
    page.reload(wait_until="networkidle")
    expect(dialog).to_be_visible()
    with page.expect_request(lambda req: req.url.endswith("/api/store/orders/consult")) as request:
        ask(dialog, first)
    sent = request.value.post_data_json
    assert sent["history_start"] == 0 and len(sent["history"]) == 12, sent
    answered(dialog, first)
    reply = dialog.locator(".demo-consult-reply .demo-consult-response")
    expect(reply).to_contain_text(re.compile(r"轮次|旧记录|起点|哪一轮|最近"))
    expect(reply).not_to_contain_text("你当时的原话是")
    page.keyboard.press("Escape")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    target = urlsplit(origin)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or target.port in (8761, 8768) or target.path or target.query or target.fragment):
        parser.error("Use an isolated local store.")
    auth = store.customer(origin, 1)
    lamp_order = store.order(origin, auth, [(LAMP, 1)])["id"]
    with sync_playwright() as pw:
        for engine, width, height in ((pw.webkit, 320, 420), (pw.firefox, 1440, 1000)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(origin + "/after-sales", wait_until="networkidle")
                page.get_by_role("button", name="登录顾客一", exact=True).click()
                read_history(page, "CO-1101", origin)
                recall_earlier_topic(page)
                follow_offered_fields(page)
                retain_long_conversation(page)
                retain_source_focus(page, lamp_order)
                with browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce") as context:
                    fresh = context.new_page()
                    fresh.on("pageerror", lambda error: errors.append(str(error)))
                    fresh.goto(origin + "/after-sales", wait_until="networkidle")
                    fresh.get_by_role("button", name="登录顾客一", exact=True).click()
                    recall_last_question(fresh, lamp_order)
                with browser.new_context(viewport={"width": width, "height": height}) as context:
                    fresh = context.new_page()
                    fresh.on("pageerror", lambda error: errors.append(str(error)))
                    fresh.goto(origin + "/after-sales", wait_until="networkidle")
                    fresh.get_by_role("button", name="登录顾客一", exact=True).click()
                    consult_composer(fresh)
                assert not errors, errors
                print(f"{engine.name} {width}×{height}: offered fields, upgraded history, verbatim recall, refresh and model-based last question passed",
                      flush=True)


if __name__ == "__main__":
    main()
