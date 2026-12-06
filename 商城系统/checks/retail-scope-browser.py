"""Verify a retail-panel subset through the actual consultation and evidence controls."""

import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright


checks = {
    "犬衣外层": "2000 毫米",
    "犬衣内层": "透气网布",
    "冰箱隔架外形": "7.87 × 17.91 × 4.96 英寸",
    "滑板架螺丝未知": "未列出所问的紧固件尺寸",
    "花果茶包装": "10",
    "涂色本作者": "Linda Bleck",
    "床单规格标签": "美式大号双人",
    "雨靴内长未知": "实测内长",
    "储物罐容量未知": "未列出标称容积",
}
origin = sys.argv[1]
panel = json.loads(Path(__file__).with_name("retail-scope-panel.json").read_bytes())
results = []
with sync_playwright() as pw:
    for engine, width in ((pw.webkit, 320), (pw.firefox, 1440)):
        with engine.launch() as browser:
            page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
            errors, writes = [], []
            page.route("https://**/*", lambda route: route.abort())
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda request: writes.append(request.url) if request.method == "POST"
                    and "/api/store/demo-orders" in request.url else None)
            for label, sku, question, field in panel:
                if label not in checks:
                    continue
                page.goto(origin + "/#product/" + sku, wait_until="networkidle")
                page.locator("#ask-variant").click()
                field_input = page.locator("#product-question-input")
                field_input.fill(question)
                with page.expect_response(lambda result: result.url.endswith("/api/store/consult"), timeout=90000) as reply:
                    field_input.press("Enter")
                answer = reply.value.json()
                assert not answer.get("model_preparing"), label
                consult = page.locator("#product-consult")
                shown = checks[label]
                recommendation = answer.get("recommendation", {}).get("fields", [])
                if field:
                    assert recommendation[:1] == [field], (label, answer)
                    consult.locator(f'button[data-field="{field}"]').click()
                    expect(consult.locator(".proof-value")).to_contain_text(shown, use_inner_text=True)
                else:
                    assert not recommendation, (label, answer)
                    expect(consult).to_contain_text(shown, use_inner_text=True)
                    expect(consult.locator("button[data-field]").first).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), label
                results.append(dict(engine=engine.name, width=width, label=label, field=field))
            assert not errors and not writes, (errors, writes)
            print(engine.name, width, "retail evidence and uncertainty passed", flush=True)
Path(sys.argv[2]).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
