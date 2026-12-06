"""Exercise warm-up and user interruption without submitting the shopper's question twice."""
import argparse
from importlib import import_module
from playwright.sync_api import expect, sync_playwright

fixtures = import_module("catalogue-source-followup")
CONSULT = "**/api/store/consult"
STATUS = "**/api/commerce/field-suggestions"


def verify(page, origin, baseline):
    bodies = []
    page.on("request", lambda req: bodies.append(req.post_data_json) if req.method == "POST" and req.url.endswith("/api/store/consult") else None)
    entry = page.locator("#product-question-input")
    retry = page.locator("#retry-consult")
    question = fixtures.ARTIST
    def open_book():
        page.goto(origin + "/#product/" + fixtures.BOOK)
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku", fixtures.BOOK)
        page.locator("#ask-variant").click()

    def cold():
        page.route(CONSULT, lambda route: route.fulfill(json={
            "mode":"directory", "fields":["品牌","插画作者"], "model_preparing":True,
            "message":"模型正在准备。可先点选想核对的资料。",
        }), times=1)
        entry.fill(question)
        entry.press("Enter")
        expect(retry).to_be_visible()

    open_book()
    if baseline:
        cold()
        page.wait_for_timeout(3600)
        expect(retry).to_be_visible()
        assert len(bodies) == 1
        return

    # A loading server is cheap to poll. Only the final product answer uses real inference.
    page.route(STATUS, lambda route: route.fulfill(json={"enabled":True,"ready":False}), times=1)
    cold()
    with page.expect_response(lambda r: r.url.endswith("/api/store/consult"), timeout=60000) as resumed:
        expect(page.locator("#product-status")).to_contain_text("自动继续")
    reply = resumed.value.json()
    assert reply["recommendation"] == {"basis":"model","fields":["插画作者"]}, reply
    expect(entry).to_have_value("")
    assert len(bodies) == 2 and bodies[0] == bodies[1]
    with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as followup:
        entry.fill("这个信息是哪里写的？")
        entry.press("Enter")
    assert followup.value.request.post_data_json["history"] == [question]
    assert followup.value.json()["recommendation"]["fields"] == ["插画作者"]

    page.goto(origin + "/")
    open_book()
    cold()
    count = len(bodies)
    entry.fill("我想改问纸张。")
    page.wait_for_timeout(1900)
    assert len(bodies) == count
    expect(entry).to_have_value("我想改问纸张。")
    cold()
    count = len(bodies)
    with page.expect_response(lambda r: r.url.endswith("/api/store/proof")) as chosen:
        page.locator('#product-fields button[data-field="品牌"]').click()
    assert chosen.value.json()["claim"]["citations"] == [fixtures.BOOK]
    page.wait_for_timeout(1900)
    assert len(bodies) == count
    expect(page.locator(".field-proof .proof-value")).to_be_visible()

    page.goto(origin + "/")
    open_book()
    cold()
    count = len(bodies)
    retry.click()
    expect(entry).to_have_value("",timeout=60000)
    page.wait_for_timeout(1900)
    assert len(bodies) == count + 1
    cold()
    count = len(bodies)
    page.evaluate("(sku) => { location.hash = 'product/' + sku; }",fixtures.LAMP)
    expect(page.locator("#selected-scope")).to_have_attribute("data-sku", fixtures.LAMP)
    page.wait_for_timeout(1900)
    assert len(bodies) == count


def startup(origin):
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        page = browser.new_page(viewport={"width":390,"height":844})
        def consult(response):
            return response.url.endswith("/api/store/consult")
        page.goto(origin + "/#product/" + fixtures.BOOK)
        page.locator("#ask-variant").click()
        entry = page.locator("#product-question-input")
        entry.fill(fixtures.ARTIST)
        with page.expect_response(consult, timeout=60000) as first:
            entry.press("Enter")
        reply = first.value.json()
        preparing = bool(reply.get("model_preparing"))
        if preparing:
            with page.expect_response(consult, timeout=80000) as resumed:
                expect(page.locator("#retry-consult")).to_be_visible()
            reply = resumed.value.json()
        expect(entry).to_have_value("", timeout=80000)
        assert reply.get("recommendation") == {"basis":"model","fields":["插画作者"]}, reply
        print("One submit, actual model answer; initial preparing:",preparing)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--startup", action="store_true")
    args = parser.parse_args()
    if args.startup:
        return startup(args.origin.rstrip("/"))
    with sync_playwright() as pw:
        for engine, width in [(pw.webkit,320),(pw.firefox,1440)]:
            with engine.launch() as browser:
                page=browser.new_page(viewport=dict(width=width,height=850))
                verify(page,args.origin.rstrip("/"),args.baseline)
            print(engine.name,width,"requires manual resubmit" if args.baseline else "automatic answer, draft edits, proof choice, manual retry and history passed",flush=True)


if __name__ == "__main__":
    main()
