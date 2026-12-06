"""Validate the browser's comparison against the matching model and saved panel."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

VERDICTS = ("correct", "wrong_answer", "explicit_abstain", "implicit_abstain", "scope_error", "misrouted")
PACKAGE_VERDICTS = ("correct", "object_specific_unpublished", "generic_clarification", "wrong_answer",
                    "misrouted", "wrong_service_route", "scope_error")

project = Path(__file__).resolve().parents[1]
runtime = project / "work/v169-runtime"
report = json.loads((runtime / "purchased-model-results.json").read_bytes())
package_path = runtime / "purchased-package-results.json"
package = json.loads(package_path.read_bytes()) if package_path.is_file() else None
blind = package.get("blind") if package else None


def verify_fingerprints(directory, record):
    for name, pin in record["source_sha256"].items():
        with (directory / name).open("rb") as stream:
            assert file_digest(stream, "sha256").hexdigest() == pin, name


verify_fingerprints(project, package or report)
if blind:
    verify_fingerprints(project / "checks/package-blind", blind)


def verify_package_panel(block, runs, key, title, groups):
    panel = block.locator(f'[data-panel="{key}"]')
    expect(panel.get_by_role("heading", name=title, exact=True)).to_be_visible()
    expect(panel.locator(".question-review")).to_have_count(sum(groups.values()))
    arms = ("previous", "tuned")
    for index, (group, count) in enumerate(groups.items()):
        stats = [runs[arm]["summary"][group] for arm in arms]
        assert all(row["total"] == count for row in stats)
        expect(panel.locator(".group-totals tbody tr").nth(index).locator("td")).to_have_text(
            [f"{row['acceptable']}/{row['total']}" for row in stats]
        )
    for index, verdict in enumerate(PACKAGE_VERDICTS):
        expected = [str(runs[arm]["summary"]["all"]["by_verdict"].get(verdict, 0)) for arm in arms]
        expect(panel.locator(".first-verdicts tbody tr").nth(index).locator("td")).to_have_text(expected)
    group = panel.locator(".question-group").first
    group.locator(":scope > summary").click()
    example = group.locator(".question-review").first
    example.locator("summary").press("Enter")
    expect(example.locator("dl")).to_be_visible()
    expect(example.locator("dt")).to_have_text(["上版运行包", "本版运行包"])
    return panel


def verify_package_report(block, screenshots, suffix):
    if blind:
        regression = block.locator(".purchased-package-regression")
        expect(regression.locator('[data-panel="package"]')).to_be_hidden()
        primary = "consult-release" if "consult_release" in package else "scope-audit" if "scope_audit" in package else "scope-transfer" if "scope_transfer" in package else "package-blind"
        expect(block.locator(".purchased-panel").first).to_have_attribute("data-panel", primary)
        if primary == "consult-release":
            independent = block.locator('[data-panel="consult-release"]')
            expect(independent.locator(".question-review")).to_have_count(len(package["consult_release"]["tuned"]["rows"]))
        if "scope_audit" in package:
            audit = block.locator('[data-panel="scope-audit"]')
            expect(audit.locator(".question-review")).to_have_count(22)
            for i, group in enumerate(("listed_package","unlisted_package","capacity","usage","order_service")):
                values = [package["scope_audit"][arm]["summary"][group] for arm in ("previous","tuned")]
                expect(audit.locator(".group-totals tbody tr").nth(i).locator("td")).to_have_text(
                    [f"{v['acceptable']}/{v['total']}" for v in values])
        if "scope_transfer" in package:
            new_panel = block.locator('[data-panel="scope-transfer"]')
            expect(new_panel.locator(".question-review")).to_have_count(len(package["scope_transfer"]["tuned"]["rows"]))
        principal = verify_package_panel(block, blind, "package-blind", "包装数量与随附内容 · 回归复查",
                                         {"packaged_contents": 6, "unspecified_contents": 6, "control": 6})
        if screenshots:
            principal.screenshot(path=str(screenshots / f"package-blind-report-{suffix}.png"))
        regression.locator(":scope > summary").click()
    panel = verify_package_panel(block, package, "package", "包装问答 · 问题诊断回归",
                                 {"screenshot": 1, "packaged_contents": 10, "unspecified_contents": 12, "control": 8})
    if screenshots:
        panel.screenshot(path=str(screenshots / f"package-report-{suffix}.png"))
    history = block.locator(".purchased-history")
    expect(history.locator('[data-panel="generalization"]')).to_be_hidden()
    history.locator(":scope > summary").click()
    expect(history).to_contain_text("分数对应当时的运行包")


def verify_screenshot_consultation(page, origin, screenshots, suffix):
    row = next(row for row in package["tuned"]["rows"] if row["case"]["group"] == "screenshot")
    case = row["case"]
    login = {"demo-01": "登录顾客一", "demo-02": "登录顾客二"}[case["account"]]
    page.goto(origin + "/after-sales?view=service-records", wait_until="domcontentloaded")
    page.get_by_role("button", name=login, exact=True).click()
    page.locator("#orders").select_option(case["order"])
    page.locator("#lines").select_option(case["line"])
    guide = page.locator("#service-guide")
    guide.locator(":scope > summary").click()
    guide.locator("#service-question").fill(case["question"])
    with page.expect_response("**/after-sales/service-guide") as response:
        guide.locator("#service-suggest").click()
    assert response.value.ok
    reply = response.value.json()
    assert reply["scope"] == {"order_id": case["order"], "line_id": case["line"]}
    answer = reply["product_answer"]
    assert answer == row["response"]["product_answer"]
    assert answer["understanding"]["model"] == "package_parser"
    expect(guide.locator("#service-guide-source")).to_contain_text(
        "提问识别" if answer.get("interpretation_source") == "syntax" else "模型理解")
    expect(guide.locator("#service-guide-answer")).to_have_text(answer["text"])
    assert guide.evaluate("e=>e.scrollWidth<=e.clientWidth+1 && e.getBoundingClientRect().right<=innerWidth+1")
    guide.screenshot(path=str(screenshots / f"package-consult-{suffix}.png"))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("origin")
parser.add_argument("--screenshots", type=Path)
args = parser.parse_args()
origin = args.origin.rstrip("/")
if args.screenshots:
    args.screenshots.mkdir(parents=True, exist_ok=True)

with sync_playwright() as pw:
    for engine, width in ((pw.webkit,320), (pw.firefox,1440)):
        with engine.launch() as browser:
            page = browser.new_page(viewport={"width":width,"height":850}, reduced_motion="reduce")
            errors = []
            page.on("pageerror",lambda error: errors.append(str(error)))
            page.goto(origin + "/index.html#results")
            block = page.get_by_role("region",name="已购商品问答",exact=True)
            expect(block).to_be_visible()
            suffix = f"{engine.name}-{width}"
            if package:
                verify_package_report(block, args.screenshots, suffix)
            regressions = block.locator(".purchased-regressions")
            expect(regressions).not_to_have_attribute("open", "")
            expect(regressions.locator(".purchased-panel").first).to_be_hidden()
            panels = {"generalization": ("previous", "tuned"), "validation": ("previous", "tuned"),
                      "coverage": ("previous", "tuned"),
                      "transfer": ("off", "base", "tuned"), "runs": ("off", "base", "tuned")}
            for panel, arms in panels.items():
                if panel == "validation":
                    regressions.locator(":scope > summary").click()
                runs = report[panel]
                section = block.locator(f'[data-panel="{panel}"]')
                expect(section).to_be_visible()
                expect(section.locator(".question-review")).to_have_count(len(runs["tuned"]["rows"]))
                groups = [group for group in ("paraphrase", "unsupported", "control") if group in runs["tuned"]["summary"]]
                for index, group in enumerate(groups):
                    expected = []
                    for arm in arms:
                        stats = runs[arm]["summary"][group]
                        expected.append(f"{stats['acceptable']}/{stats['total']}")
                    expect(section.locator(".group-totals tbody tr").nth(index).locator("td")).to_have_text(expected)
                section.locator(".question-group > summary").first.click()
                item = section.locator(".question-review").first
                item.locator("summary").press("Enter")
                expect(item.locator("dl")).to_be_visible()
                labels = ["上版课程微调", "本版课程微调"] if len(arms) == 2 else ["目录查询", "原始基座", "课程微调"]
                expect(item.locator("dt")).to_have_text(labels)
                if len(arms) == 2:
                    title, counts = {"generalization": ("留出商品迁移", (20, 10)),
                                     "validation": ("回归 · 同商品跨问法", (36, 12)),
                                     "coverage": ("回归 · 规格覆盖", (48, 16))}[panel]
                    expect(section.get_by_role("heading", name=title, exact=True)).to_be_visible()
                    assert len(runs["tuned"]["rows"]) == sum(counts)
                    assert tuple(runs["tuned"]["summary"][group]["total"] for group in groups) == counts
                    if panel == "generalization":
                        assert len({row["case"]["order"] for row in runs["tuned"]["rows"]}) == 10
                        first_case = next(row["case"] for row in runs["tuned"]["rows"] if row["case"]["group"] == groups[0])
                        expect(item.locator("p")).to_contain_text(first_case["product"])
                    for index, verdict in enumerate(VERDICTS):
                        expected = [str(runs[arm]["summary"]["all"]["by_verdict"].get(verdict, 0)) for arm in arms]
                        expect(section.locator(".first-verdicts tbody tr").nth(index).locator("td")).to_have_text(expected)
                else:
                    expect(section.get_by_role("heading")).to_contain_text("回归")
            assert block.evaluate("e=>e.scrollWidth<=e.clientWidth+1 && e.getBoundingClientRect().right<=innerWidth+1")
            if package and args.screenshots:
                verify_screenshot_consultation(page, origin, args.screenshots, suffix)
            assert not errors, errors
            print(f"{engine.name} {width}: stored scores, source fingerprints and per-case review passed")
