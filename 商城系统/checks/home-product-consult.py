"""Verify the public product consultation and visible brand references."""

import re
import sys
import time

from playwright.sync_api import expect, sync_playwright


VASE = "RETAIL-kikkerland-50622179344441"
MAT = "RETAIL-kikkerland-45582168096825"
STRAWS = (
    "RETAIL-gir-31226427768921",
    "RETAIL-gir-31226427801689",
    "RETAIL-gir-31226427834457",
    "RETAIL-gir-31226427867225",
    "RETAIL-gir-31226427932761",
)
VASE_SOURCE = "https://kikkerland.com/products/pasta-bud-vases"
MAT_SOURCE = "https://kikkerland.com/products/fish-coir-doormat"
STRAW_SOURCE = "https://gir.co/products/kids-straw"
SINGLE_QUESTIONS = (
    (VASE, "这种小花瓶是瓷做的吗？", r"材质是瓷", VASE_SOURCE),
    (VASE, "拍一份会给我几个小瓶？", r"每套有 4 只小花瓶", VASE_SOURCE),
    (VASE, "立在窗台上得留多高，底下有多宽？", r"直径约 2\.5 厘米、高约 6 厘米", VASE_SOURCE),
    (MAT, "下雨会淋着，能铺在没顶棚的门外吗？", r"有遮挡.*避开会淋雨", MAT_SOURCE),
    (MAT, "有泥了能用水管冲一冲吗？", r"抖掉.*不要用水冲洗", MAT_SOURCE),
    (STRAWS[0], "喝完牛奶直接扔洗碗机里行么？", r"可用洗碗机清洗", STRAW_SOURCE),
)
MULTIPLE_QUESTION = "花瓶是啥材质？一盒里有几只？还想知道大概多高。"
STRAW_TOTAL_QUESTION = "买两份一共有多少根吸管？"


def ask_api(request, sku, question, quantity=1):
    data = {
        "sku": sku, "question": question, "quantity": quantity, "catalogue_context": None,
    }
    deadline = time.monotonic() + 60
    while True:
        response = request.post("/api/store/consult", data=data)
        assert response.ok, response.text()
        answer = response.json()
        if not answer.get("model_preparing"):
            return answer
        assert time.monotonic() < deadline, answer
        time.sleep(1)


def verify_api(request):
    for sku, question, pattern, _ in SINGLE_QUESTIONS:
        response = ask_api(request, sku, question)
        messages = [response.get("message", ""), *(part["message"] for part in response.get("questions", []))]
        assert response["brand_reference"] and any(re.search(pattern, message) for message in messages), response
    for sku in STRAWS:
        response = ask_api(request, sku, "这根能进洗碗机吗？", quantity=0)
        assert response["brand_reference"] and "可用洗碗机清洗" in response["message"], response
        per_pack = ask_api(request, sku, "一包里装几根？", quantity=0)
        assert per_pack["recommendation"] == {"basis": "matched", "fields": ["尺寸"]}, per_pack
    total = ask_api(request, STRAWS[0], STRAW_TOTAL_QUESTION)
    assert total["recommendation"] == {"basis": "matched", "fields": ["尺寸"]}, total
    assert "买 2 份一共 4 根" in total["qualification"], total
    delivery = ask_api(request, STRAWS[0], "我想买两份，一共能拿到几根吸管？")
    assert "买 2 份一共 4 根" in delivery["qualification"], delivery
    hypothetical = ask_api(request, STRAWS[3], "如果我买两份，一共几根？", quantity=0)
    assert "买 2 份一共 10 根" in hypothetical["qualification"], hypothetical
    for question in ("不是买两份，一共几根？", "买两份还是三份，一共几根？", "两款各买两份一共几根？"):
        ambiguous = ask_api(request, STRAWS[0], question)
        assert not re.search(r"买 \d+ 份一共", ambiguous.get("qualification", "")), ambiguous
    length = ask_api(request, STRAWS[0], "这根吸管有几厘米长？")
    assert "未列出吸管的实测尺寸" in length["message"] and not length.get("recommendation"), length

    composite = ask_api(request, VASE, MULTIPLE_QUESTION)
    assert composite["brand_reference"] and composite["mode"] == "multiple_fields", composite
    for part, (_, _, pattern, _) in zip(composite["questions"], SINGLE_QUESTIONS[:3], strict=True):
        assert re.search(pattern, part["message"]), part
    buying = ask_api(request, VASE, "多少钱？还有这款多高？")
    assert buying["buying"]["sku"] == VASE and buying["brand_reference"], buying
    assert "高约 6 厘米" in buying["questions"][0]["message"], buying

    for sku, question, expected in (
        (VASE, "瓶口有多大？", "品牌没有单列"),
        (STRAWS[0], "能放洗碗机下层开消毒吗？", "未写明"),
    ):
        response = ask_api(request, sku, question)
        assert expected in response["message"], response
    for sku, question in (
        (VASE, "一套有几个颜色？"),
        (MAT, "这款能放进洗碗机吗？"),
        (STRAWS[0], "开口有多大？"),
        ("RETAIL-kleankanteen-54303866159476", "这个喝完牛奶直接扔洗碗机里行么？"),
    ):
        response = ask_api(request, sku, question)
        assert not response.get("brand_reference"), response

    model = ask_api(request, "RETAIL-taylorstitch-42836033503309",
                    "洗这件时用凉水还是热水，品牌护理标签上怎么写？")
    assert model["recommendation"] == {"basis": "model", "fields": ["护理"]}, model


def verify_browser(browser_type, origin, width):
    with browser_type.launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        region = page.get_by_role("region", name="商品咨询")
        question_box = region.get_by_role("textbox", name="按问题找资料")
        status = region.locator("#product-status")
        checks = (*SINGLE_QUESTIONS, (VASE, MULTIPLE_QUESTION, r"高约 6 厘米", VASE_SOURCE))
        for sku, question, pattern, source in checks:
            page.goto(origin + "/#product/" + sku, wait_until="domcontentloaded")
            expect(page.locator("#selected-title")).to_have_text(re.compile(r"\S"))
            question_box.fill(question)
            with page.expect_response(lambda response: response.url.endswith("/api/store/consult")) as response:
                question_box.press("Enter")
            assert response.value.ok, response.value.text()
            expect(status.get_by_role("link")).to_have_attribute("href", source)
            expect(region).to_contain_text(re.compile(pattern))
        page.goto(origin + "/#product/" + STRAWS[0], wait_until="domcontentloaded")
        expect(page.locator("#product-quantity")).to_have_value("1")
        question_box.fill(STRAW_TOTAL_QUESTION)
        question_box.press("Enter")
        expect(status).to_contain_text("买 2 份一共 4 根")
        expect(page.locator("#product-quantity")).to_have_value("1")
        with page.expect_response(lambda response: response.url.endswith("/api/store/proof")) as proof:
            region.locator(".consult-suggestions").get_by_role("button", name="包装规格", exact=True).click()
        assert proof.value.ok, proof.value.text()
        payload = proof.value.request.post_data_json
        assert (payload["sku"], payload["quantity"], payload["field"]) == (STRAWS[0], 1, "尺寸"), payload
        expect(region.locator(".consult-pack-total")).to_contain_text("合计 2 根吸管")
        page.locator("#quantity-plus").click()
        expect(page.locator("#product-quantity")).to_have_value("2")
        question_box.fill(STRAW_TOTAL_QUESTION)
        question_box.press("Enter")
        expect(status).to_contain_text("买 2 份一共 4 根")
        with page.expect_response(lambda response: response.url.endswith("/api/store/proof")) as proof:
            region.locator(".consult-suggestions").get_by_role("button", name="包装规格", exact=True).click()
        assert proof.value.ok, proof.value.text()
        assert proof.value.request.post_data_json["quantity"] == 2
        expect(region.locator(".consult-pack-total")).to_contain_text("合计 4 根吸管")
        print(f"{browser_type.name} {width}px: {len(checks)} visible answers, brand links and straw totals")


if __name__ == "__main__":
    origin = sys.argv[1]
    with sync_playwright() as playwright:
        request = playwright.request.new_context(base_url=origin)
        if "--api" in sys.argv:
            verify_api(request)
            print("Product consultation API checks passed")
        else:
            for engine, width in ((playwright.webkit, 320), (playwright.chromium, 390), (playwright.firefox, 1280)):
                verify_browser(engine, origin, width)
        request.dispose()
