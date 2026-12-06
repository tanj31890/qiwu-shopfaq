"""Exercise the editable clearance question from the storefront directory."""

import argparse
import re

from playwright.sync_api import expect, sync_playwright


FISH_SKU = "RETAIL-kikkerland-45582168096825"
FISH_SOURCE = "https://kikkerland.com/products/fish-coir-doormat"
FISH = "鱼形椰棕门垫"
BATH_MAT = "牛角包棉质浴室地垫"
QUESTION = "门缝 1 厘米，这块垫子会挡门吗？"


def verify_thresholds(request):
    cases = [
        (FISH_SKU, "开门只有一厘米的缝，铺得下吗？", "容易卡门"),
        (FISH_SKU, "门底净空14毫米，铺得下吗？", "临界"),
        (FISH_SKU, "门底净空一公分半，铺得下吗？", "没有余量"),
        (FISH_SKU, "门底净空2厘米，铺得下吗？", "约余 5 毫米"),
        ("RETAIL-kikkerland-45582167867449", "门底净空6毫米，会卡吗？", "临界"),
        ("RETAIL-kikkerland-45582167998521", "门底净空7毫米，开门呢？", "约余 0.65 毫米"),
        ("RETAIL-brooklinen-42332046196826", "门底净空2厘米，会挡门吗？", "未列出"),
    ]
    for sku, question, expected in cases:
        response = request.post("/api/store/consult", data={
            "sku": sku, "question": question, "quantity": 1, "catalogue_context": None,
        })
        assert response.ok, response.text()
        answer = response.json()
        assert expected in answer.get("message", "") and answer.get("brand_reference"), answer


def open_product(page, category, name):
    page.get_by_role("button", name="全部类目", exact=True).click()
    directory = page.get_by_role("dialog", name="全部购物类目")
    directory.get_by_role("searchbox", name="搜索类目").fill(category)
    directory.locator(f'button[data-category="{category}"]').click()
    page.locator("#store-list .store-item").filter(has_text=name).first.click()
    expect(page.locator("#selected-title")).to_have_text(name)
    page.get_by_role("button", name="咨询所选规格", exact=True).click()
    expect(page.locator("#product-question-input")).to_be_focused()


def verify(browser_type, width, origin, expect_clearance_answer):
    with browser_type.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
        page.set_default_timeout(20000)
        page.route("https://**/*", lambda route: route.abort())
        requests = []
        page.on("request", lambda request: requests.append(request) if request.url.endswith("/api/store/consult") else None)
        page.goto(origin, wait_until="domcontentloaded")
        consult = page.get_by_role("region", name="商品咨询")
        scope = consult.locator("#selected-scope")
        question = consult.get_by_role("textbox", name="按问题找资料")
        example = consult.locator("#mat-clearance-example")
        record = consult.locator("#consult-question-record")
        status = consult.locator("#product-status")

        open_product(page, "门垫", FISH)
        expect(scope).to_contain_text(FISH)
        expect(scope.locator("img")).to_have_attribute("src", re.compile(r"/store-thumbs/fish-doormat-full\.webp$"))
        for caption, src in (
            ("品牌目录 · 门垫全貌", r"/store-thumbs/fish-doormat-full\.webp$"),
            ("品牌目录 · 玄关铺放", r"/store-thumbs/fish-doormat-entry\.webp$"),
            ("品牌商品标签 · 尺寸与养护", r"/catalogue-details/[a-f0-9]+\.webp$"),
        ):
            expect(page.locator("#photo-caption")).to_have_text(caption)
            expect(page.locator("#product-photo img")).to_have_attribute("src", re.compile(src))
            page.locator("#gallery-next").click()
        expect(question).to_have_attribute("placeholder", "例如：这块垫子有多厚")
        expect(example).to_be_visible()
        bounds = example.bounding_box()
        assert bounds["height"] >= 44 and bounds["x"] + bounds["width"] <= width, bounds
        question.fill("这个有多厚？")
        expect(example).to_be_hidden()
        expect(question).to_have_value("这个有多厚？")
        question.fill("")
        expect(example).to_be_visible()
        example.click()
        expect(question).to_be_focused()
        expect(question).to_have_value(QUESTION)
        assert question.evaluate("(input) => input.value.slice(input.selectionStart, input.selectionEnd)") == "1"
        assert not requests
        expect(example).to_be_hidden()

        question.press("2")
        revised = QUESTION.replace("1", "2")
        expect(question).to_have_value(revised)
        with page.expect_response(lambda response: response.url.endswith("/api/store/consult")) as consult_response:
            consult.get_by_role("button", name="查找资料").click()
        assert consult_response.value.ok, consult_response.value.text()
        payload = consult_response.value.request.post_data_json
        assert (payload["sku"], payload["question"], payload["history"]) == (FISH_SKU, revised, [])
        expect(record).to_contain_text(revised)
        expect(example).to_be_visible()
        if expect_clearance_answer:
            expect(consult).to_contain_text(re.compile(r"1\.5\s*厘米|15\s*毫米"))
            expect(consult.locator(f'a[href="{FISH_SOURCE}"]').first).to_be_visible()

        question.fill("我想继续问这个门垫")
        expect(example).to_be_hidden()
        page.get_by_role("link", name=re.compile("返回商品目录")).click()
        open_product(page, "浴室地垫", BATH_MAT)
        expect(scope).to_contain_text(BATH_MAT)
        bath_sku = scope.get_attribute("data-sku")
        assert bath_sku and bath_sku != FISH_SKU
        expect(question).to_have_value("")
        expect(record).to_be_hidden()
        expect(status).to_be_empty()
        expect(example).to_be_visible()
        example.click()
        expect(question).to_have_value(QUESTION)
        with page.expect_response(lambda response: response.url.endswith("/api/store/consult")) as consult_response:
            consult.get_by_role("button", name="查找资料").click()
        assert consult_response.value.ok, consult_response.value.text()
        payload = consult_response.value.request.post_data_json
        assert (payload["sku"], payload["question"], payload["history"]) == (bath_sku, QUESTION, [])
        expect(record).to_contain_text(QUESTION)
        expect(example).to_be_visible()
        if expect_clearance_answer:
            expect(consult).not_to_contain_text(re.compile(r"1\.5\s*厘米|15\s*毫米"))

        page.get_by_role("link", name=re.compile("返回商品目录")).click()
        open_product(page, "花瓶", "意面造型迷你瓷花瓶")
        expect(example).to_be_hidden()
        expect(question).to_have_attribute("placeholder", "想了解这款商品的哪些信息？")
        expect(record).to_be_hidden()
        expect(question).to_have_value("")
        print(f"{browser_type.name} {width}px: editable clearance example, submitted SKUs and isolated consultations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--verify-answer", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        if args.verify_answer:
            request = playwright.request.new_context(base_url=args.origin)
            try:
                verify_thresholds(request)
            finally:
                request.dispose()
        for engine, width in ((playwright.webkit, 320), (playwright.chromium, 390), (playwright.firefox, 1280)):
            verify(engine, width, args.origin.rstrip("/"), args.verify_answer)
