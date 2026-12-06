"""Exercise same-topic follow-ups and protect a new draft from a stale retry."""
import argparse
from importlib import import_module
import json
from pathlib import Path


PANEL = import_module("retail-restatement")
API = PANEL.shopper
RETAIL_DRESS = "RETAIL-primary-43821387907131"


def replay(base):
    cases = {}
    for name in ("cases", "transfer"):
        rows = json.loads(Path(__file__).with_name(f"retail-restatement-{name}.json").read_bytes())
        cases.update({row["id"]: row for row in rows})
    results = []

    def consult(label, case, question, history, context):
        answer = API.api(base, "consult", dict(sku=case["sku"], quantity=1, question=question,
                                               history=history, catalogue_context=context))
        results.append(dict(case=label, sku=case["sku"], answer=answer))
        return answer

    case = cases["ocean-marker-through"]
    cold = consult("cold_missing_test", case, case["question"], [], None)
    assert not cold.get("model_preparing") and not PANEL.evaluate(case, cold, {}), cold
    follow = consult("missing_same_topic", case, "刚才第二项呢？", [case["question"]], cold["catalogue_context"])
    assert follow["mode"] == "clarify" and "防渗效果" in follow["message"], follow

    case = cases["a5-page-repeat"]
    first = API.ask(base, case)
    assert not PANEL.evaluate(case, first, {}), first
    question = "刚才第二项呢？"
    follow = consult("same_topic_second_wording", case, question, [case["question"]], first["catalogue_context"])
    again = consult("same_topic_again_after_filler", case, "刚才那个再确认一下？",
                    [case["question"], question, "谢谢"], follow["catalogue_context"])
    for answer in (follow, again):
        assert answer["recommendation"]["fields"] == ["内页页数"] and not answer.get("questions"), answer
    third = consult("same_topic_outside_range", case, "刚才第三项呢？",
                    [case["question"]], first["catalogue_context"])
    assert third["mode"] == "reference_options" and len(third["history_options"]) == 1, third
    changed = consult("ignore_stale_topic_after_new_question", case, "刚才第二项呢？",
                      [case["question"], "另外想知道纸张克重是多少？"], first["catalogue_context"])
    assert "restated_turn" not in changed["catalogue_context"], changed

    case = cases["a5-pages-and-paper"]
    real_multi = API.ask(base, case)
    assert not PANEL.evaluate(case, real_multi, {}), real_multi
    follow = consult("genuine_second_topic", case, "刚才第二项呢？",
                     [case["question"]], real_multi["catalogue_context"])
    assert follow["recommendation"]["fields"] == ["纸张定量"], follow
    return results


def browser_retry(base):
    from playwright.sync_api import expect, sync_playwright

    rows = []
    with sync_playwright() as pw:
        for engine, width in ((pw.webkit, 320), (pw.firefox, 1440)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width":width,"height":840}, reduced_motion="reduce")
                page.goto(base+"/#product/"+RETAIL_DRESS,wait_until="networkidle")
                page.locator("#ask-variant").click()
                box=page.locator("#product-question-input")
                retry=page.locator("#retry-consult")
                older="这款尺码怎么核对？"
                newer="后领怎么打开？"
                page.route("**/api/store/consult", lambda route: route.fulfill(json={
                    "mode":"directory","fields":["尺码"],"model_preparing":True,"message":"模型正在准备。"}),times=1)
                box.fill(older)
                box.press("Enter")
                expect(retry).to_be_visible()
                box.fill(newer)
                expect(retry).to_be_hidden()
                box.fill(older)
                expect(retry).to_be_visible()
                page.route("**/api/store/consult", lambda route: route.abort("failed"),times=1)
                retry.click()
                expect(retry).to_have_text("重试查找")
                expect(retry).to_be_visible()
                box.fill(newer)
                expect(retry).to_be_hidden()
                with page.expect_request("**/api/store/consult") as sent:
                    box.press("Enter")
                body = sent.value.post_data_json
                assert body["sku"] == RETAIL_DRESS and body["question"] == newer and body["history"] == [], body
                expect(page.locator("#product-status")).to_contain_text("后领开口用纽扣和扣袢固定",timeout=90000)
                expect(retry).to_be_hidden()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                rows.append(dict(engine=engine.name,width=width,submitted=body["question"]))
                print(engine.name,width,"retry stayed scoped to the original draft",flush=True)
    return rows


def browser_resume(base, screenshots=None):
    from playwright.sync_api import expect, sync_playwright

    case = next(row for row in json.loads(Path(__file__).with_name("retail-restatement-cases.json").read_bytes())
                if row["id"] == "a5-pages-and-paper")
    sku, first = case["sku"], case["question"]
    follow = "刚才第二项呢？"
    rows = []

    def send(page, question):
        page.locator("#product-question-input").fill(question)
        with page.expect_response("**/api/store/consult", timeout=50000) as received:
            page.get_by_role("button", name="查找资料", exact=True).press("Enter")
        response = received.value
        expect(page.locator("#product-status")).not_to_have_text("正在查找相关资料…")
        data = response.json()
        assert response.ok and not data.get("model_preparing"), data
        return response.request.post_data_json, data

    def no_history(body):
        assert body["history"] == [] and body["catalogue_context"] is None and body["confirmation"] is None, body

    with sync_playwright() as pw:
        for engine, width, height in ((pw.webkit, 320, 420), (pw.chromium, 390, 844), (pw.firefox, 1440, 900)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
                page.goto(base+"/", wait_until="networkidle")
                expect(page.locator("#product-question-input")).to_be_hidden()
                page.locator("#store-query").fill(sku)
                page.locator("#store-query").press("Enter")
                page.locator(f'#store-list a[href="#product/{sku}"]').press("Enter")
                page.locator("#ask-variant").press("Enter")
                body, data = send(page, first)
                no_history(body)
                assert [question["fields"][0] for question in data["questions"]] == ["内页页数", "纸张定量"], data

                body, data = send(page, follow)
                assert body["history"] == [first] and data["recommendation"]["fields"] == ["纸张定量"], data
                page.get_by_role("navigation", name="主导航").get_by_role("link", name="商品对比").press("Enter")
                page.wait_for_url("**/compare*")
                if engine == pw.chromium:
                    page.locator("#compare-return").press("Enter")
                else:
                    page.go_back()
                expect(page.locator("#selected-scope")).to_have_attribute("data-sku", sku)
                page.locator("#ask-variant").press("Enter")
                expect(page.locator("#consult-record-label")).to_have_text("上次问题")
                expect(page.locator("#consult-question-text")).to_have_text(follow)
                body, data = send(page, follow)
                assert body["history"] == [first, follow] and body["catalogue_context"], body
                assert data["recommendation"]["fields"] == ["纸张定量"], data
                if screenshots:
                    page.screenshot(path=screenshots/f"{width}-consultation-return.png")

                page.reload(wait_until="networkidle")
                page.locator("#ask-variant").press("Enter")
                body, data = send(page, follow)
                assert body["history"] == [first, follow, follow] and body["catalogue_context"], body
                assert data["recommendation"]["fields"] == ["纸张定量"], data
                page.get_by_role("button", name="清空咨询", exact=True).press("Enter")
                page.reload(wait_until="networkidle")
                page.locator("#ask-variant").press("Enter")
                expect(page.locator("#consult-question-record")).to_be_hidden()
                no_history(send(page, first)[0])

                page.locator("#quantity-plus").press("Enter")
                page.locator("#ask-variant").press("Enter")
                body, _ = send(page, first)
                assert body["sku"] == sku and body["quantity"] == 2, body
                no_history(body)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

                if engine == pw.chromium:
                    product_url = page.url
                    page.locator("[data-account-login]").click()
                    page.get_by_role("button", name="登录顾客一").click()
                    expect(page.locator("#customer")).to_have_text("顾客一（CUST001）")
                    page.go_back()
                    expect(page).to_have_url(product_url)
                    page.locator("#ask-variant").press("Enter")
                    expect(page.locator("#consult-question-record")).to_be_hidden()
                    no_history(send(page, first)[0])
                    page.locator(".account-menu summary").click()
                    page.get_by_role("button", name="切换顾客").click()
                    page.get_by_role("button", name="登录顾客二").click()
                    expect(page.locator("#customer")).to_have_text("顾客二（CUST002）")
                    page.go_back()
                    expect(page).to_have_url(product_url)
                    page.locator("#ask-variant").press("Enter")
                    expect(page.locator("#consult-question-record")).to_be_hidden()
                    no_history(send(page, first)[0])
                    page.locator(".account-menu summary").click()
                    page.get_by_role("button", name="退出顾客账号").click()
                    expect(page.locator("#consult-question-record")).to_be_hidden()
                    no_history(send(page, first)[0])

                    page.goto(base+"/#product/RETAIL-primary-43821397606459", wait_until="networkidle")
                    page.locator("#ask-variant").press("Enter")
                    no_history(send(page, "这件是什么材质？")[0])
                    page.locator('#variant-options button[data-axis="尺码"][data-value="3"]').press("Enter")
                    page.locator("#ask-variant").press("Enter")
                    body, _ = send(page, "这件是什么材质？")
                    assert body["sku"] == "RETAIL-primary-43821397573691", body
                    no_history(body)
                rows.append(dict(engine=engine.name, width=width, height=height, followup="纸张定量"))
                print(engine.name, width, "consultation survived comparison and reload; scope and clearing stayed isolated", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("output", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    api = replay(args.base)
    print(len(api), "continuity and scope checks passed", flush=True)
    browser = browser_retry(args.base)
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    resume = browser_resume(args.base, args.screenshots)
    args.output.write_text(json.dumps(dict(api=api,browser=browser,resume=resume),ensure_ascii=False,indent=2)+"\n",encoding="utf8")


if __name__ == "__main__":
    main()
