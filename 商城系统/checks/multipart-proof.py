"""Follow two questions to the same original SKU record without losing either answer."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def verify(origin, engine, width, fixture, screenshot_dir):
    sku = "RETAIL-eaglecreek-48360523399305"
    questions = ["如果买两份一共几个", "如果买三份一共几个"]
    with sync_playwright() as playwright, getattr(playwright, engine).launch() as browser:
        page = browser.new_page(viewport={"width": width, "height": 844}, reduced_motion="reduce")
        page.goto(f"{origin}/#product/{sku}")
        panel = page.get_by_role("region", name="商品咨询")
        question = panel.get_by_role("textbox", name="按问题找资料")
        if fixture:
            # Isolate the renderer for older servers that cannot yet split two purchase scenarios.
            parts = [dict(question=q, basis="matched", fields=["内含物品"], measurement_choices=[],
                          message=f"按 {n} 份计算，共 {2*n} 个压缩整理包。") for n, q in enumerate(questions, 2)]
            page.route("**/api/store/consult", lambda route: route.fulfill(json={
                "mode": "multiple_fields", "brand_reference": True, "questions": parts, "fields": ["内含物品"],
            }), times=1)
        question.fill("？".join(questions) + "？")
        question.press("Enter")
        parts = panel.get_by_role("list", name="分项核对").get_by_role("listitem")
        expect(parts).to_have_count(2, timeout=60000)
        for n in range(2):
            part = parts.nth(n)
            expect(part).to_contain_text(questions[n])
            expect(part).to_contain_text(f"{4+2*n} 个")
            with page.expect_response(lambda r: r.url.endswith("/api/store/proof")) as response:
                part.get_by_role("button", name="内含物品", exact=True).click()
            assert response.value.json()["claim"]["citations"] == [sku]
        for n in range(2):
            part = parts.nth(n)
            expect(part.get_by_role("button", name="内含物品", exact=True)).to_have_attribute("aria-pressed", "true")
            expect(part.locator(".proof-value")).to_contain_text("S 号、M 号各 1 个")
            expect(part.get_by_role("link")).to_have_attribute("href", "https://www.eaglecreek.com/products/pack-it-reveal-compression-cube-set-sm")
            assert part.locator(".consult-part-options").bounding_box()["y"] < part.locator(".field-proof").bounding_box()["y"]
        assert page.evaluate("document.documentElement.scrollWidth") == width
        if screenshot_dir and width == 390:
            panel.get_by_role("list", name="分项核对").screenshot(path=screenshot_dir / "answers-390.png")
        page.goto(f"{origin}/#product/RETAIL-kikkerland-44878410874937")
        expect(panel.locator(".field-proof")).to_have_count(0)
        print(f"{engine} {width}px: both proofs retained and cleared on product change")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--fixture", action="store_true")
    parser.add_argument("--screenshot-dir", type=Path)
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=3) as workers:
        checks = [workers.submit(verify, args.origin.rstrip("/"), engine, width, args.fixture, args.screenshot_dir)
                  for engine, width in (("webkit", 320), ("chromium", 390), ("firefox", 1440))]
        for check in checks:
            check.result()
