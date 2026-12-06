"""Shop by a quoted manufacturer part number in both catalogue and comparison."""
import argparse
import re
from urllib.parse import urlencode

from playwright.sync_api import expect, sync_playwright

SHIRT = "RETAIL-primary-43821397606459"
CASES = [
    ("ＵＡ２Ｗ０１Ｙ１３０４", [SHIRT]),
    ("Primary ua2w01y1304", [SHIRT]),
    ("货号：113087", ["RETAIL-stashtea-11316160323"]),
    ("BOLA SPH 4 BRA", ["RETAIL-pablo-52817758683416", "RETAIL-pablo-52255774638360"]),
    ("Pablo BOLA SPH 4 BRA", ["RETAIL-pablo-52817758683416", "RETAIL-pablo-52255774638360"]),
    ("货号：UA2W01Y130", []),
    ("品牌货号：HOLD", []),
    ("货号：color1=natural", []),
]

def verify(page, origin, baseline):
    page.goto(origin + "/?" + urlencode({"q": CASES[0][0]}), wait_until="networkidle")
    count = page.locator("#store-count")
    if baseline:
        expect(count).to_have_text("没有符合条件的商品。")
    else:
        expect(count).to_have_text("1 款商品，1 个规格")
        page.locator("#store-list .store-item").click()
        expect(page.locator("#selected-scope")).to_have_attribute("data-sku", SHIRT)
        expect(page.locator("#exact-variant")).to_have_value(SHIRT)
        page.go_back()
        expect(page.locator("#store-query")).to_have_value(CASES[0][0])
    page.goto(origin + "/compare", wait_until="networkidle")
    page.locator("#open-picker").click()
    field = page.locator("#picker-query")
    for query, expected in CASES:
        field.fill(query)
        results = page.locator(".picker-select select option")
        if baseline:
            actual = results.evaluate_all("xs => xs.map(x => x.value)")
            print(query, len(actual), "matching options, exact set:", sorted(actual) == sorted(expected))
        else:
            expect(results).to_have_count(len(expected))
            assert sorted(results.evaluate_all("xs => xs.map(x => x.value)")) == sorted(expected)
    if not baseline:
        field.fill("UA2W01Y1304")
        page.locator(".picker-product").get_by_role("button",name="加入对比").click()
        expect(page).to_have_url(re.compile(SHIRT))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as pw:
        for engine,width in ((pw.webkit,320),(pw.firefox,1440)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width":width,"height":840},reduced_motion="reduce")
                verify(page,args.origin.rstrip("/"),args.baseline)
                print(f"{engine.name} {width}: " + ("catalogue did not find the shirt code" if args.baseline else "catalogue, variant, comparison and ambiguous codes passed"),flush=True)
