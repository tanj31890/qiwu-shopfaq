"""Exercise bundle quantities and prices from product selection through the checkout quote."""
import argparse
import re
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import expect, sync_playwright

BUNDLE = "RETAIL-eaglecreek-48360523399305"
SINGLE = "RETAIL-eaglecreek-42545709056137"

def verify(origin, engine, width):
    with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
        page = browser.new_page(viewport={"width":width,"height":850})
        writes = []
        def protect(route):
            if route.request.method == "POST" and route.request.url.endswith("/api/store/demo-orders"):
                writes.append(route.request.url)
                return route.abort()
            route.continue_()
        page.route("**/api/store/demo-orders**", protect)
        for sku, count in ((SINGLE, 1), (BUNDLE, 2)):
            page.goto(f"{origin}/#product/{sku}?quantity={count}")
            page.locator("#save-selection").click()
        page.locator("#open-selection").click()
        basket = page.locator("#saved-dialog")
        line = basket.locator(f'[data-line="{BUNDLE}"]')
        expect(line.locator(".basket-pack-count")).to_contain_text("4 个压缩整理包")
        expect(basket.locator(".basket-total")).to_contain_text("1 件、2 份")
        line.locator('[data-quantity="plus"]').click()
        expect(line.locator(".basket-pack-count")).to_contain_text("各 3 个")
        expect(line.locator(".basket-line-total")).to_have_text("小计 ¥258.00")
        line.locator('[data-quantity="minus"]').click()
        expect(line.locator(".basket-line-total")).to_have_text("小计 ¥172.00")
        expect(basket.locator(f'[data-line="{SINGLE}"] .basket-pack-count')).to_have_count(0)
        assert basket.evaluate("el=>el.scrollWidth <= el.clientWidth + 1")
        page.locator("#begin-checkout").click()
        page.get_by_role("button",name="登录顾客一").click()
        checkout = page.locator("#checkout-lines")
        checked = checkout.locator("li").filter(has_text="S/M")
        expect(checked).to_contain_text("2 份 · 共 4 个压缩整理包（S 号、M 号各 2 个）")
        expect(checked).to_contain_text(re.compile(r"每份\s*[¥￥]86\.00\s*·\s*小计\s*[¥￥]172\.00"))
        expect(checkout.locator("li")).to_have_count(2)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not writes
        print(engine,width,"mixed cart, quantity steps, bundle contents, checkout quote and viewport passed")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    origin = parser.parse_args().origin.rstrip("/")
    with ThreadPoolExecutor(max_workers=3) as workers:
        tasks = [workers.submit(verify, origin, engine, width) for engine,width in
                 (("webkit",320),("chromium",390),("firefox",1440))]
        for task in tasks:
            task.result()
