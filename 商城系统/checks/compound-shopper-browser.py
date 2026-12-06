"""Verify independent quantity, inventory, source and variant actions in both browsers."""

import argparse
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


spec = spec_from_file_location("compound_shopper", Path(__file__).with_name("compound-shopper.py"))
shopper = module_from_spec(spec)
spec.loader.exec_module(shopper)


def amount(cents):
    return f"¥{cents//100}.{cents%100:02d}"


def verify(origin, engine, width, offers, cases):
    errors, writes = [], []
    with engine.launch() as browser:
        page = browser.new_page(viewport={"width":width,"height":850},reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: writes.append(req.url) if req.method=="POST" and "/api/store/demo-orders" in req.url else None)
        panel=page.locator("#product-consult")

        def show(key):
            case=cases[key]
            page.goto(origin+"/#product/"+case["sku"],wait_until="networkidle")
            expect(page.locator("#selected-scope")).to_have_attribute("data-sku",case["sku"])
            page.locator("#ask-variant").click()
            field=page.locator("#product-question-input")
            field.fill(case["question"])
            with page.expect_response(lambda resp:resp.url.endswith("/api/store/consult"),timeout=60000) as reply:
                field.press("Enter")
            assert not reply.value.json().get("model_preparing"), key
            return case

        def verify_proof(field,sku):
            part=panel.locator("#consult-question-parts .consult-question-part").filter(has=page.locator(f'button[data-field="{field}"]'))
            with page.expect_response(lambda resp:resp.url.endswith("/api/store/proof")) as proof:
                part.locator(f'button[data-field="{field}"]').click()
            claim=proof.value.json()["claim"]
            assert claim["status"]=="answered" and claim["citations"]==[sku],claim
            expect(part.locator(".proof-value")).to_be_visible()

        tea=show("tea-quantity-separation")
        expect(panel.locator("#consult-question-parts")).to_contain_text("30 个茶包")
        expect(panel.locator("#consult-buying-facts")).to_contain_text(amount(offers[tea["sku"]]["price_cents"]*2))
        expect(page.locator("#product-quantity")).to_have_value("1")
        verify_proof("包装规格",tea["sku"])
        panel.locator(".consult-apply-quote").click()
        expect(page.locator("#product-quantity")).to_have_value("2")

        coat=show("four-subtasks")
        expect(panel.locator("#consult-question-parts .consult-question-part")).to_have_count(2)
        verify_proof("外层防水标示",coat["sku"])
        verify_proof("内层",coat["sku"])
        expect(panel.locator("#consult-buying-facts")).to_contain_text("可买 3 件")
        expect(panel.locator("#consult-buying-facts")).to_contain_text(amount(offers[coat["sku"]]["price_cents"]*2))

        shelf=show("price-for-other-color")
        verify_proof("长 × 宽 × 高",shelf["sku"])
        expect(panel.locator("#consult-buying-facts")).to_have_count(0)
        with page.expect_response(lambda resp:resp.url.endswith("/api/store/consult"),timeout=60000) as reply:
            panel.locator("#consult-offer-switch").click()
        payload=reply.value.request.post_data_json
        assert payload["sku"]==shelf["switch_sku"] and "长宽高" not in payload["question"],payload
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku",shelf["switch_sku"])
        expect(panel.locator("#consult-question-parts .proof-value")).to_have_count(0)
        expect(panel.locator("#consult-buying-facts")).to_contain_text(amount(offers[shelf["switch_sku"]]["price_cents"]*2))

        shirt=show("unspecified-other-variant")
        verify_proof("品牌页标示成分",shirt["sku"])
        expect(panel.locator("#consult-buying-facts, #consult-offer-switch")).to_have_count(0)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors and not writes,(errors,writes)
    print(engine.name,width,"four independent purchase and evidence flows passed",flush=True)
    return dict(browser=engine.name,width=width,flows=4,writes=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    offers={v["id"]:v for p in shopper.api(args.origin,"catalogue")["products"] for v in p["variants"]}
    cases={case["id"]:case for case in shopper.load_cases()}
    with sync_playwright() as pw:
        results=[verify(args.origin,engine,width,offers,cases) for engine,width in ((pw.webkit,320),(pw.firefox,1440))]
    args.output.write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding="utf8")


if __name__=="__main__":
    main()
