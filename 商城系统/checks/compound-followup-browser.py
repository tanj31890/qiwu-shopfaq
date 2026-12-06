"""Exercise clarification buttons and quantity continuity in the real storefront."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


spec = spec_from_file_location("compound_followup", Path(__file__).with_name("compound-followup.py"))
followup = module_from_spec(spec)
spec.loader.exec_module(followup)


def verify(origin, engine, width, offers, stocks, cases):
    errors, writes = [], []
    with sync_playwright() as pw, getattr(pw,engine).launch() as browser:
        page = browser.new_page(viewport={"width":width,"height":850},reduced_motion="reduce")
        page.route("https://**/*", lambda route: route.abort())
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda req: writes.append(req.url) if req.method=="POST" and "/api/store/demo-orders" in req.url else None)
        panel=page.locator("#product-consult")
        box=page.locator("#product-question-input")
        requests=[]

        def open_product(sku):
            page.goto(origin+"/#product/"+sku,wait_until="networkidle")
            expect(page.locator("#selected-scope")).to_have_attribute("data-sku",sku)
            page.locator("#ask-variant").click()

        def send(question, expected, sku, click=None):
            if click is None:
                box.fill(question)
            with page.expect_response(lambda resp:resp.url.endswith("/api/store/consult"),timeout=60000) as reply:
                if click is None:
                    box.press("Enter")
                else:
                    click.press("Enter")
            assert reply.value.ok, (question,reply.value.status)
            request=reply.value.request.post_data_json
            answer=reply.value.json()
            assert request["sku"]==sku and request["question"]==question,request
            assert not answer.get("model_preparing"),question
            check=followup.expect_reply(answer,expected,sku,offers[sku]["price_cents"],stocks[sku])
            assert not check,(question,check,answer)
            expect(page.locator("#product-status[data-searching]")).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            expect(page.locator("#product-quantity")).to_have_value("1")
            requests.append(request)

        for key in ("tea-choice","stock-or-price","package-or-price","label-is-unchanged"):
            case=cases[key]
            sku=case["sku"]
            open_product(sku)
            for i,(question,expected) in enumerate(case["turns"]):
                previous=case["turns"][i-1][1] if i else {}
                choice=panel.get_by_role("group",name="按新数量核对").get_by_role("button",name=question,exact=True) if "choices" in previous else None
                send(question,expected,sku,choice)
                if expected.get("choices"):
                    group=panel.get_by_role("group",name="按新数量核对")
                    expect(group.get_by_role("button")).to_have_count(len(expected["choices"]))
                    assert group.get_by_role("button").evaluate_all("buttons => buttons.every(b => b.getBoundingClientRect().height >= 44)")
                    expect(panel.locator("#consult-buying-facts")).to_have_count(0)
        case=cases["sku-change"]
        open_product(case["sku"])
        send(*case["turns"][0],case["sku"])
        question,expected=case["turns"][1]
        open_product(expected["sku"])
        send(question,expected,expected["sku"])
        assert requests[-1]["history"]==[] and requests[-1]["catalogue_context"] is None,requests[-1]
        assert not errors and not writes,(errors,writes)
    print(engine,width,len(requests),"turns, explicit choices and zero order writes",flush=True)
    return dict(browser=engine,width=width,turns=len(requests),order_writes=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    cases={case["id"]:case for case in followup.cases()}
    api=followup.shopper.api
    offers={v["id"]:v for p in api(args.origin,"catalogue")["products"] for v in p["variants"]}
    ids={expected.get("sku",case["sku"]) for case in cases.values() for _,expected in case["turns"]}
    stocks=api(args.origin,"availability",{"ids":sorted(ids)})["stock"]
    with ThreadPoolExecutor(2) as pool:
        futures=[pool.submit(verify,args.origin,engine,width,offers,stocks,cases) for engine,width in (("webkit",320),("firefox",1440))]
        rows=[future.result() for future in futures]
    args.output.write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding="utf8")


if __name__=="__main__":
    main()
