"""Black-box paired-question tests using only live shopper-visible answers and public API results."""

import argparse
import json
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


# Freeze factual targets before measuring either release. Only look at answer copy, never question headings.
CASES = [
    ("two_fields", "eaglecreek-48360523399305",
     "收紧这些衣服用不用带个抽气泵？另外小号摊开长宽多少？",
     (("拉链", "无需抽气泵"), ("25×18",))),
    ("unknown_capacity", "eaglecreek-42545709056137",
     "这只压扁以后有多厚？还能确定装得下几条成人牛仔裤吗？",
     (("2.5",), ("取决于|未.*(?:列出|注明|公布)|没有.*固定数量|无法.*(?:确定|确认)",))),
    ("duplicate_contents", "kikkerland-44878911963193",
     "按一份算，收到多少只耳塞？假如我要两份，一共多少只耳塞和几个收纳盒？",
     (("4只",), ("8只", "2个.*盒"))),
    ("different_operations", "eaglecreek-42545708073097",
     "这套会不会给折衣板？那个用来理衬衫的夹子本身有多大？",
     (("折衣板",), ("43×30",))),
    ("no_unpublished_measure", "kikkerland-44878911963193",
     "一盒打开是几对耳塞？品牌有没有公布具体能降多少分贝？",
     (("2对|两对",), ("未.*(?:注明|标注|公布|列出)|不足以核实|没有.*(?:标|公布|列出)|待核实",))),
]

RESERVE = [
    ("pump_and_size", "eaglecreek-42545709056137",
     "压衣服我得自己另外找气泵吗？压完之后厚几厘米？",
     (("无需抽气泵|不.*泵",), ("2.5",))),
    ("accessory_and_capacity", "kikkerland-44878410874937",
     "我给香水分装时用的小漏斗也附带吗？容量具体多少毫升？",
     (("漏斗",), ("未.*(?:列出|注明|公布)|不足以核实|没有.*(?:标|公布|列出)|待核实",))),
]


def matches(text, targets):
    compact = re.sub(r"\s+", "", text).replace("x", "×")
    return all(re.search(pattern, compact) for pattern in targets)


def grade(texts, targets):
    if len(texts) == 2:
        return [matches(text, target) for text, target in zip(texts, targets)]
    combined = " ".join(texts)
    return [matches(combined, target) for target in targets]


def run(browser, origin, case):
    name, sku, question, targets = case
    page = browser.new_page(viewport={"width":390,"height":844}, reduced_motion="reduce")
    try:
        page.goto(f"{origin}/#product/RETAIL-{sku}")
        area = page.get_by_role("region", name="商品咨询")
        box = area.get_by_role("textbox", name="按问题找资料")
        box.fill(question)
        with page.expect_response(lambda r:r.url.endswith("/api/store/consult"), timeout=90000) as received:
            box.press("Enter")
        response = received.value.json()
        for _ in range(30):
            if not response.get("model_preparing"):
                break
            retry = area.get_by_role("button", name="继续查找", exact=True)
            retry.wait_for()
            page.wait_for_timeout(1000)
            with page.expect_response(lambda r:r.url.endswith("/api/store/consult"), timeout=90000) as received:
                retry.click()
            response = received.value.json()
        assert not response.get("model_preparing")
        sections = response.get("questions", [])
        if sections:
            parts = area.locator(".consult-question-part")
            expect(parts).to_have_count(len(sections))
            ui_texts = [" ".join(part.locator(":scope > p:visible").all_inner_texts())
                        for part in parts.all()]
            api_texts = [s.get("message", "") for s in sections]
            bases = [s.get("basis") or None for s in sections]
        else:
            api_texts = [response.get("qualification") or response.get("message") or ""]
            status = area.locator("#product-status")
            if api_texts[0]:
                expect(status).to_contain_text(api_texts[0])
            ui_texts = [status.inner_text()]
            bases = [response.get("recommendation", {}).get("basis")]
        return dict(name=name, question=question, sku=sku, basis=bases,
                    api_pass=grade(api_texts, targets), visible_pass=grade(ui_texts, targets),
                    visible=ui_texts, response=response)
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--record", type=Path)
    parser.add_argument("--reserve", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        rows = [run(browser,args.origin.rstrip("/"),case) for case in (RESERVE if args.reserve else CASES)]
    if args.record:
        args.record.write_text(json.dumps(rows,ensure_ascii=False,indent=2), encoding="utf8")
    for r in rows:
        print(r["name"],r["api_pass"],r["visible_pass"],r["basis"])
    return int(any(not all(r["visible_pass"]) or not all(r["api_pass"]) for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
