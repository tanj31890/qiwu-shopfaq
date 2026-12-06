"""Exercise a two-line received order and its product-consult handoff on an isolated store."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from order_fixtures import receive_order


PENCILS = "RETAIL-eeboo-45853848371398"
KIT = "RETAIL-kikkerland-44878903476281"
CASES = [
    ("chromium", 390, "shortage", "我收到的绘图套件少了一个绘图齿轮，怎么补发？"),
    ("webkit", 320, "damage", "我收到的绘图套件外壳裂开了，商品破损怎么办？"),
    ("firefox", 1440, "wrong_item", "我收到的不是下单的这套绘图工具，发错商品了。"),
]


def api(origin, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(origin + "/api/store/" + path, json.dumps(body).encode() if body is not None else None, headers)
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def verify(origin, order_id, engine, width, issue, question, output):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        page.route("https://**/*", lambda r: r.abort())
        errors, writes = [], []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda r: writes.append(r.post_data_json) if r.url.endswith("/demo-orders/issue") else None)
        page.goto(origin + "/#product/" + KIT)
        page.locator("#ask-variant").click()
        field = page.locator("#product-question-input")
        field.fill(question)
        with page.expect_response(lambda r: r.url.endswith("/api/store/consult")) as response:
            field.press("Enter")
        assert response.value.json()["after_sales_service"] == issue
        page.locator("#question-order-link").click()
        page.get_by_role("button", name="登录顾客一").click()
        order = page.locator(f'[data-order-id="{order_id}"]')
        order.get_by_role("button", name="登记", exact=False).click()
        modal = page.locator("#demo-order-detail")
        kit = modal.locator(f'[data-line-sku="{KIT}"]')
        other = modal.locator(f'[data-line-sku="{PENCILS}"]')
        target = kit.locator(".line-issue-entry")
        expect(target.locator("select")).to_have_value(issue)
        expect(target.locator("textarea")).to_have_value(question)
        expect(target.locator("textarea")).to_be_visible()
        expect(other.locator(".line-issue-entry textarea")).to_have_value("")
        expect(other.locator(".line-issue-entry select")).to_have_value("")
        assert not writes
        if output:
            target.scroll_into_view_if_needed()
            page.screenshot(path=output / f"issue-draft-{width}.png", animations="disabled")
        assert modal.locator(".sheet-scroll").evaluate("x => x.scrollWidth <= x.clientWidth + 1")
        if issue == "shortage":
            # The server commits the report. Lose that response to exercise recovery by request ID.
            def interrupt_response(route):
                assert route.fetch().ok
                route.abort()
            page.route("**/demo-orders/issue", interrupt_response, times=1)
        target.get_by_role("button", name="确认登记").click()
        record = kit.locator(".line-issue-record").filter(has_text=question)
        expect(record).to_have_count(1, timeout=20000)
        expect(record).to_contain_text("待核实")
        expect(kit.get_by_role("heading", name="便携螺旋绘图套件 · 问题记录")).to_be_focused()
        expect(other.locator(".line-issue-record")).to_have_count(0)
        assert len(writes) == 1 and writes[0]["sku"] == KIT and writes[0]["order_id"] == order_id
        assert writes[0]["issue"] == issue and writes[0]["summary"] == question
        if output:
            record.scroll_into_view_if_needed()
            page.screenshot(path=output / f"issue-receipt-{width}.png", animations="disabled")
        assert not errors, errors
        return {"sku": KIT, "issue": issue, "summary": question, "request": writes[0]["request"], "engine": engine}


def verify_draft_boundaries(origin, order_id):
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        page = browser.new_page(viewport={"width":390,"height":844},reduced_motion="reduce")
        page.route("https://**/*",lambda r:r.abort())
        posts = []
        page.on("request",lambda r:posts.append(r.url) if r.url.endswith("/demo-orders/issue") else None)
        question = "我收到的绘图套件少了一个绘图齿轮，而且盒子也破损了。"
        page.goto(origin + "/#product/" + KIT)
        page.locator("#ask-variant").click()
        field = page.locator("#product-question-input")
        field.fill(question)
        with page.expect_response(lambda r:r.url.endswith("/api/store/consult")) as response:
            field.press("Enter")
        assert response.value.json().get("after_sales_service") == "receipt_issue"
        page.locator("#question-order-link").click()
        page.get_by_role("button", name="登录顾客一").click()
        row = page.locator(f'[data-order-id="{order_id}"]')
        row.get_by_role("button", name="登记商品问题", exact=True).click()
        target = page.locator("#demo-line-issue-" + KIT)
        expect(target.locator("textarea")).to_have_value(question)
        expect(target.locator("select")).to_have_value("")
        expect(target.get_by_role("button", name="确认登记")).to_be_disabled()
        target.locator("select").select_option("damage")
        expect(target.get_by_role("button", name="确认登记")).to_be_enabled()
        # The same URL and SKU with a different visit ticket must never reuse the previous draft.
        page.goto(origin + "/after-sales?sku=" + KIT + "&service=receipt_issue#consult-another-visit")
        page.reload()
        login = page.get_by_role("button",name="登录顾客一")
        login.or_(row).first.wait_for(state="visible")
        if login.is_visible():
            login.click()
        row.get_by_role("button",name="查看详情").click()
        target.locator("summary").click()
        expect(target.locator("textarea")).to_have_value("")
        expect(target.locator("select")).to_have_value("")
        expect(target.get_by_role("button", name="确认登记")).to_be_disabled()
        assert not posts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-origin",required=True,help="URL of a disposable local store for this test's order writes")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    origin = args.isolated_origin.rstrip("/")
    url = urlsplit(origin)
    if (url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"} or not url.port
            or url.port < 1024 or url.port in {8761,8768} or url.path or url.username or url.password or url.query or url.fragment):
        parser.error("Provide a disposable local port. The standard storefront ports are excluded.")
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    token = api(origin, "demo-login", {"account": "demo-01"})["token"]
    first = api(origin, "demo-orders", {"request": str(uuid4()), "destination_id": "north-home",
                "lines": [{"sku": PENCILS, "quantity": 1}, {"sku": KIT, "quantity": 1}]}, token)["order"]
    receive_order(origin, first["id"], token)
    stock = api(origin, "availability", {"ids": [PENCILS, KIT]})["stock"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(verify, origin, first["id"], *case, args.output) for case in CASES]
        results = [job.result() for job in jobs]
    verify_draft_boundaries(origin,first["id"])
    order = api(origin, "demo-orders/detail?id=" + first["id"], token=token)["order"]
    assert {r["request"] for r in order["issues"]} == {r["request"] for r in results}
    assert all(r["sku"] == KIT and r["status"] == "submitted" for r in order["issues"])
    assert not order["returns"] and not order["exchanges"] and order["lines"] == first["lines"]
    assert api(origin, "availability", {"ids": [PENCILS, KIT]})["stock"] == stock
    if args.output:
        (args.output / "receipt-issue-shopping.json").write_text(json.dumps(
            {"order": first["id"], "results": results, "receipts": order["issues"]}, ensure_ascii=False, indent=2), encoding="utf8")
    print("3 browser handoffs, 3 reports for the second item, no report for the first; mixed issue and mismatched ticket remained unsubmitted")


if __name__ == "__main__":
    main()
