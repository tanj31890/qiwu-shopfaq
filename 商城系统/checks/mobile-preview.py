"""Exercise the desktop phone preview with the running store."""
import argparse
import re

from playwright.sync_api import expect, sync_playwright


def check(browser, origin):
    page = browser.new_page(viewport={"width": 1440, "height": 960})
    page.goto(origin)
    page.get_by_role("link", name="手机预览").click()
    frame = page.frame_locator('iframe[title="手机版商城"]')
    search = frame.locator("#store-query")
    expect(search).to_be_visible()
    search.fill("台灯")
    for width in (320, 430, 390):
        page.get_by_text(f"{width} px", exact=True).click()
        assert frame.locator("html").evaluate("el => el.ownerDocument.defaultView.innerWidth") == width
        expect(search).to_have_value("台灯")
        expect(frame.get_by_role("link", name="手机预览")).to_be_hidden()
    frame.get_by_role("link", name="我的订单与售后").click()
    frame.get_by_role("button", name="登录顾客一", exact=True).click()
    order = frame.locator('[data-order-id="CO-1101"]')
    expect(order).to_be_visible()
    page.get_by_role("link", name="返回电脑版").click()
    expect(page).to_have_url(re.compile(r"/after-sales(?:[?#].*)?$"))
    expect(page.locator('[data-order-id="CO-1101"]')).to_be_visible()
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    with sync_playwright() as engines:
        origin = parser.parse_args().origin.rstrip("/")
        for engine in (engines.chromium, engines.webkit, engines.firefox):
            with engine.launch() as browser:
                check(browser, origin)
                print(engine.name, "320/390/430 px, shared customer and order")
