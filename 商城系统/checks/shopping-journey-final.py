"""Verify search recovery, stock follow-ups and repair through the checkout draft."""
import argparse
from importlib import import_module
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlencode, urlparse

from playwright.sync_api import expect, sync_playwright


api = import_module("compound-shopper").api
ORIGINAL = "RETAIL-primary-43821397540923"
ALTERNATE = "RETAIL-primary-43821397835835"
INITIAL = "同尺码还有其他颜色能买12件吗？"
FILTERS = dict(dept="wear",category="服饰",q="儿童格纹法兰绒长袖衬衫",brand="Primary",
               axis="尺码",option="2",axis2="颜色",option2="lollipop-multi-plaid")


def stock_followups(base):
    history, context, rows = [], None, []
    for question, count, eligible in (
        (INITIAL,12,True),("那20件呢？",20,False),("那多少钱？",20,False),
        ("改成六件呢？",6,True),("六件还有吗？",6,True),("那多少钱？",6,True),
    ):
        answer = api(base,"consult",dict(sku=ORIGINAL,quantity=0,question=question,
                                         history=history,catalogue_context=context))
        result = answer["stock_options"]
        assert (result["axis"],result["requested_quantity"],result["other_only"]) == ("颜色",count,True), answer
        assert [choice["sku"] for choice in result["choices"]] == ([ALTERNATE] if eligible else []), answer
        assert not answer.get("buying") and not answer.get("after_sales"), answer
        if question == "那多少钱？":
            assert ("选择" if eligible else "暂无有货备选") in answer["message"], answer
        context = answer["catalogue_context"]
        history.append(question)
        rows.append(dict(question=question,minimum=count,eligible=eligible))
    current = api(base,"consult",dict(sku=ORIGINAL,quantity=0,question="现在所选规格的单价是多少？",
                                     history=history,catalogue_context=context))
    assert current["buying"]["sku"] == ORIGINAL and not current.get("stock_options"), current
    switched = api(base,"consult",dict(sku=ALTERNATE,quantity=1,question="那六件呢？",
                                      history=[],catalogue_context=None))
    assert not switched.get("stock_options"), switched
    print(len(rows)+2, "stock follow-up and explicit scope controls passed", flush=True)
    return rows


def verify_journey(page, base):
    captured = []
    page.on("request",lambda sent: captured.append(sent.url)
            if sent.method == "POST" and "/demo-orders" in sent.url else None)
    page.goto(base+"/?"+urlencode({**FILTERS,"stock":"1"}),wait_until="networkidle")
    empty = page.locator("#no-results")
    expect(page.locator("#store-count")).to_contain_text("没有符合条件")
    recover = empty.get_by_role("button",name="查看缺货规格",exact=True)
    recover.click()
    expect(empty).to_be_hidden()
    assert parse_qs(urlparse(page.url).query) == {key:[value] for key,value in FILTERS.items()}
    page.go_back()
    expect(recover).to_be_visible()
    assert parse_qs(urlparse(page.url).query)["stock"] == ["1"]
    recover.click()
    page.locator('#store-list a[href="#product/'+ORIGINAL+'"]').click()
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku",ORIGINAL)
    page.locator("#ask-variant").click()
    entry = page.locator("#product-question-input")
    result = page.locator("#consult-stock-options")

    def ask(question):
        entry.fill(question)
        entry.press("Enter")

    ask(INITIAL)
    expect(result).to_contain_text("按所问 12 件筛选")
    ask("那20件呢？")
    expect(result).to_contain_text("按所问 20 件筛选")
    expect(result.get_by_role("button")).to_have_count(0)
    ask("改成六件呢？")
    expect(result).to_contain_text("按所问 6 件筛选")
    with page.expect_response(lambda response: response.url.endswith("/api/store/consult")) as reply:
        ask("这些备选按刚才的数量各多少钱？")
    offers = reply.value.json()["stock_options"]
    assert offers["quote_quantity"] == 6
    choice, = offers["choices"]
    assert choice["sku"] == ALTERNATE and choice["subtotal_cents"] == choice["unit_price_cents"] * 6
    def price(count):
        return f"¥{choice['unit_price_cents'] * count / 100:,.2f}"
    expect(result.locator(".consult-stock-quote")).to_contain_text(price(6))
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku",ORIGINAL)
    switch = result.get_by_role("button",name=re.compile("选此规格 · 6 件"))
    expect(switch).to_have_attribute("data-target-sku",ALTERNATE)
    switch.click()
    expect(page.locator("#product-quantity")).to_have_value("6")
    page.locator("#save-selection").click()
    expect(page.locator("#view-saved-after-add")).to_be_visible()
    page.route("**/api/store/availability",
               lambda route: route.fulfill(json={"stock":{ALTERNATE:4}}),times=1)
    page.locator("#view-saved-after-add").click()
    row = page.locator(f'#saved-items [data-line="{ALTERNATE}"]')
    qty = row.locator("input[type=number]")
    repair = row.get_by_role("button",name="改为 4 件",exact=True)
    expect(qty).to_have_value("6")
    expect(row.locator("[data-checkout]")).to_be_disabled()
    expect(page.locator(".basket-excluded")).to_contain_text("1 个规格库存不足，未计入结算")
    assert page.locator("#saved-dialog").evaluate("dialog => dialog.scrollWidth <= dialog.clientWidth + 1")
    repair.click()
    expect(qty).to_have_value("4")
    expect(row.locator(".basket-line-total")).to_contain_text(price(4))
    expect(page.locator(".basket-total strong")).to_contain_text(price(4))
    expect(qty).to_be_focused()
    expect(page.locator(".basket-excluded")).to_have_count(0)
    expect(row.locator("[data-checkout]")).to_be_checked()
    persisted = page.evaluate("JSON.parse(localStorage.getItem('shopfaq:shopping:v1')).saved")
    assert persisted == [{"id":ALTERNATE,"count":4}], persisted
    page.locator("#begin-checkout").click()
    page.wait_for_url("**/after-sales?checkout=1")
    draft = page.evaluate("JSON.parse(sessionStorage.getItem('shopfaq:checkout:v1'))")
    assert draft["lines"] == [{"sku":ALTERNATE,"quantity":4}] and not captured, draft


def verify_refinements(page, base):
    for key, value, label in (("price","under100","取消价格限制"),("brand","Keychron","查看其他品牌")):
        chosen = {**FILTERS,key:value}
        page.goto(base+"/?"+urlencode(chosen),wait_until="networkidle")
        empty = page.locator("#no-results")
        empty.get_by_role("button",name=label,exact=True).click()
        expect(empty).to_be_hidden()
        del chosen[key]
        assert parse_qs(urlparse(page.url).query) == {name:[setting] for name,setting in chosen.items()}
        expect(page.locator('#store-list a[href="#product/'+ORIGINAL+'"]')).to_be_visible()


def browser_checks(base):
    rows = []
    with sync_playwright() as pw:
        for engine,width in ((pw.webkit,320),(pw.firefox,1440)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width":width,"height":840},reduced_motion="reduce")
                verify_refinements(page,base)
                verify_journey(page,base)
                rows.append(dict(engine=engine.name,width=width,recoveries=["stock","price","brand"],checkout_quantity=4))
                print(engine.name,width,"search, consult, cart recovery and checkout draft passed",flush=True)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    report = dict(api=stock_followups(args.base),browser=browser_checks(args.base))
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
