"""Check filtered catalogue history, detail selection and product-specific drafts."""
import argparse
from urllib.parse import parse_qs, urlencode, urlparse

from playwright.sync_api import expect, sync_playwright


FILTERS = {"dept": "wear", "q": "primary", "stock": "1", "view": "list"}


def verify(page, base):
    page.goto(base + "/?" + urlencode(FILTERS), wait_until="networkidle")
    results = page.locator("#store-count")
    cards = page.locator("#store-list .store-item")
    page_number = page.locator("#store-page")
    next_page = page.locator("#store-next")
    previous_page = page.locator("#store-prev")
    query = page.locator("#store-query")
    draft = page.locator("#product-question-input")
    scope = page.locator("#selected-scope")
    title = page.locator("#selected-title")

    def assert_catalogue(number):
        parameters = {key: [value] for key, value in FILTERS.items()}
        if number > 1:
            parameters["page"] = [str(number)]
        expect(page_number).to_contain_text(f"{number} /")
        assert parse_qs(urlparse(page.url).query) == parameters, page.url
        expect(query).to_have_value(FILTERS["q"])
        expect(page.locator("#store-list")).to_have_attribute("data-view", "list")

    assert_catalogue(1)
    next_page.click()
    assert_catalogue(2)
    expect(results).to_be_focused()
    page.go_back()
    assert_catalogue(1)
    expect(next_page).to_be_focused()
    page.go_forward()
    assert_catalogue(2)
    expect(results).to_be_focused()

    card = cards.nth(13)
    card.scroll_into_view_if_needed()
    card.focus()
    position = card.bounding_box()["y"]
    card.press("Enter")
    expect(title).to_be_focused()
    page.locator("#quantity-plus").click()
    expect(page.locator("#product-quantity")).to_have_value("2")
    first_sku = scope.get_attribute("data-sku")
    draft.fill("What is the fabric of this item?")
    page.locator("#related-list a").first.click()
    expect(title).to_be_focused()
    expect(scope).not_to_have_attribute("data-sku", first_sku)
    expect(draft).to_have_value("")
    draft.fill("How do I wash this other item?")

    page.go_back()
    expect(scope).to_have_attribute("data-sku", first_sku)
    expect(page.locator("#product-quantity")).to_have_value("2")
    expect(draft).to_have_value("What is the fabric of this item?")
    page.go_forward()
    expect(draft).to_have_value("How do I wash this other item?")
    page.go_back()
    expect(scope).to_have_attribute("data-sku", first_sku)
    page.locator(".product-breadcrumb .back-link").click()
    assert_catalogue(2)
    expect(card).to_be_focused()
    page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    assert abs(card.bounding_box()["y"] - position) <= 2
    page.go_forward()
    expect(scope).to_have_attribute("data-sku", first_sku)
    expect(draft).to_have_value("What is the fabric of this item?")
    page.go_back()
    expect(card).to_be_focused()

    previous_page.click()
    assert_catalogue(1)
    page.go_back()
    assert_catalogue(2)
    expect(previous_page).to_be_focused()
    print(page.context.browser.browser_type.name, page.viewport_size["width"],
          "search, stock, list and pagination history, card position, exact SKU, quantity and isolated drafts",
          flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    args = parser.parse_args()
    with sync_playwright() as playwright:
        for engine, width, height in ((playwright.webkit, 320, 720), (playwright.firefox, 1440, 900)):
            browser = engine.launch()
            try:
                verify(browser.new_page(viewport={"width": width, "height": height}), args.base.rstrip("/"))
            finally:
                browser.close()
