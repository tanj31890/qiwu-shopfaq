"""Verify one consistent consult answer and real compound answers on both screen widths."""
import argparse
from hashlib import sha256
from importlib import import_module
import json
from pathlib import Path
from time import monotonic, sleep

from playwright.sync_api import expect, sync_playwright


PANEL = import_module("retail-restatement")
READ_POSTS = ("/api/store/consult", "/api/store/proof", "/api/store/availability")


def submit(page, question):
    query = page.locator("#product-question-input")
    query.fill(question)
    with page.expect_response(lambda response: response.url.endswith("/api/store/consult"), timeout=90000) as reply:
        query.press("Enter")
    answer = reply.value.json()
    end = monotonic() + 90
    while answer.get("model_preparing") and monotonic() < end:
        sleep(1)
        with page.expect_response(lambda response: response.url.endswith("/api/store/consult"), timeout=90000) as reply:
            page.locator("#retry-consult").click()
        answer = reply.value.json()
    assert not answer.get("model_preparing"), question
    return answer


def open_evidence(page, root, field, sku):
    control = root.locator(f'button[data-field="{field}"]')
    expect(control).to_be_visible()
    with page.expect_response(lambda r: r.url.endswith("/api/store/proof"), timeout=30000) as proof:
        control.click()
    claim = proof.value.json()["claim"]
    assert claim["status"] == "answered" and claim["citations"] == [sku], claim
    return claim["value"]


def verify(origin, cases):
    rows = []
    with sync_playwright() as api:
        for engine, width in ((api.webkit, 320), (api.firefox, 1440)):
            with engine.launch() as browser:
                page = browser.new_page(viewport={"width": width, "height": 850}, reduced_motion="reduce")
                errors, writes = [], []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("request", lambda request: writes.append(request.url)
                        if request.method == "POST" and not request.url.endswith(READ_POSTS) else None)
                page.route("https://**/*", lambda route: route.abort())
                last = None
                for case in cases:
                    sku = case["sku"]
                    if sku != last:
                        page.goto(origin + "/#product/" + sku, wait_until="networkidle")
                        page.locator("#ask-variant").click()
                        last = sku
                    answer = submit(page, case["question"])
                    assert not PANEL.evaluate(case, answer, {}), (case["id"], answer)
                    supplied = {}
                    parts = page.locator("#consult-question-parts")
                    if "parts" in case:
                        expect(parts.locator("li")).to_have_count(len(answer["questions"]))
                        for field in case["parts"]:
                            supplied[field] = open_evidence(page, parts, field, sku)
                            expect(parts.locator(".proof-value")).not_to_have_count(0)
                    else:
                        expect(parts).to_have_count(0)
                        if field := case.get("first"):
                            supplied[field] = open_evidence(page, page.locator("#product-fields"), field, sku)
                            expect(page.locator("#product-answer .proof-value")).to_be_visible()
                        if notice := case.get("notice"):
                            expect(page.locator("#product-status")).to_contain_text(notice)
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), case["id"]
                    rows.append(dict(case=case["id"], engine=engine.name, width=width, sku=sku,
                                     part_count=len(answer.get("questions", [])), evidence=supplied))
                assert not errors and not writes, (errors, writes)
                print(engine.name, width, len(cases), "restatement and split flows verified", flush=True)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("output", type=Path)
    parser.add_argument("cases", nargs="+")
    args = parser.parse_args()
    raw = Path(__file__).with_name("retail-restatement-cases.json").read_bytes()
    assert sha256(raw).hexdigest() == PANEL.PANEL_SHA256
    panel = {case["id"]: case for case in json.loads(raw)}
    result = verify(args.base.rstrip("/"), [panel[key] for key in args.cases])
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
