"""Check variant consultation handoffs, evidence and comparison on both viewports."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from urllib.parse import unquote

from playwright.sync_api import expect, sync_playwright


spec=spec_from_file_location("variant_document", Path(__file__).with_name("variant-document.py"))
panel=module_from_spec(spec)
spec.loader.exec_module(panel)


def run(origin, engine, width, cases):
    errors,writes=[],[]
    with sync_playwright() as pw, getattr(pw,engine).launch() as browser:
        page=browser.new_page(viewport={"width":width,"height":850},reduced_motion="reduce")
        page.route("https://**/*",lambda route:route.abort())
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.on("request",lambda req:writes.append(req.url) if req.method=="POST" and "/api/store/demo-orders" in req.url else None)
        consult=page.locator("#product-consult")
        price=page.locator("#consult-buying-facts")

        def with_query(name):
            _,sku,question,expected=cases[name]
            page.goto(origin+"/#product/"+sku,wait_until="networkidle")
            page.locator("#ask-variant").click()
            field=page.locator("#product-question-input")
            field.fill(question)
            with page.expect_response(lambda r:r.url.endswith("/api/store/consult"),timeout=60000) as reply:
                field.press("Enter")
            assert reply.value.ok and panel.verify(expected,reply.value.json(),question), (name,reply.value.json())
            expect(page.locator("#selected-scope")).to_have_attribute("data-sku",sku)
            expect(price).to_have_count(0)
            return sku, expected

        for name, field, sold_out in (("different-colour","长 × 宽 × 高",False),
                                       ("out-of-stock-specification","品牌页标示成分",True)):
            sku,target=with_query(name)
            switch=consult.locator("#consult-offer-switch")
            expect(switch).to_be_visible()
            expect(consult.locator(".proof-value")).to_have_count(0)
            with page.expect_response(lambda r:r.url.endswith("/api/store/consult"),timeout=60000) as request:
                switch.press("Enter")
            assert request.value.request.post_data_json["sku"]==target
            assert request.value.request.post_data_json["history"]==[]
            expect(page.locator("#selected-scope")).to_have_attribute("data-sku",target)
            if sold_out:
                expect(page.locator("#buy-selected")).to_be_disabled()
            control=consult.locator(f'button[data-field="{field}"]').first
            with page.expect_response(lambda r:r.url.endswith("/api/store/proof")) as proof:
                control.click()
            claim=proof.value.json()["claim"]
            assert claim["status"]=="answered" and claim["citations"]==[target], (name,claim)
            expect(consult.locator(".proof-value")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        sku,_=with_query("absent-colour")
        expect(consult.locator("#consult-offer-switch, #consult-offer-compare, .proof-value")).to_have_count(0)
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku",sku)

        _,targets=with_query("two-specifications")
        compare=consult.locator("#consult-offer-compare")
        expect(compare).to_be_visible()
        href=unquote(compare.get_attribute("href"))
        assert all(sku in href for sku in targets), href
        compare.press("Enter")
        page.wait_for_url(lambda url:all(sku in unquote(url) for sku in targets), timeout=10000)
        assert not errors and not writes, (errors,writes)
    print(engine,width,"4 flows, exact evidence SKU and zero order writes", flush=True)
    return dict(browser=engine,width=width,flows=4,order_writes=0)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("origin")
    ap.add_argument("output",type=Path)
    args=ap.parse_args()
    cases={row[0]:row for row in panel.cases()}
    with ThreadPoolExecutor(2) as workers:
        tasks=[workers.submit(run,args.origin,engine,width,cases) for engine,width in (("webkit",320),("firefox",1440))]
        evidence=[task.result() for task in tasks]
    args.output.write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
