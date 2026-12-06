"""Verify live return and exchange approvals without interrupting buyer drafts."""

import argparse
import importlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


store = importlib.import_module("store-order-service")
BOUGHT = "CO-1105"


def prepare(origin, key):
    auth = store.customer(origin, 1)
    purchased = store.call(origin, f"{store.ORDERS}/detail?id={BOUGHT}", headers=auth)["order"]
    existing = {line["sku"]: line for line in purchased["lines"]}
    cases = []
    for kind, sku in (("return", "L1"), ("exchange", "L2")):
        line = existing[sku]
        assert line["service"][kind]["eligible"], line
        cases.append(("initial", kind, BOUGHT, sku, 1, line["unit"], line["name"], "L3" if kind == "exchange" else None))
    for kind in ("return", "exchange"):
        bought = store.order(origin, auth, [(store.SHIRT, 2), (store.KIT, 1)], received=True, key=key)
        line = next(line for line in bought["lines"] if line["sku"] == store.SHIRT)
        cases.append(("new", kind, bought["id"], store.SHIRT, 2, "件", line["name"], store.KIT if kind == "return" else None))
    return cases, auth


def detail_status(dialog, record, order, state, label, amount, note=None):
    expect(dialog.locator(".order-detail-overview")).to_contain_text(order)
    expect(dialog.get_by_role("tab", name="售后办理", exact=True)).to_have_attribute("aria-selected", "true")
    expect(record).to_be_visible()
    expect(record.locator(".return-state")).to_have_text(state)
    expect(record.locator('[id^="return-variant-"]')).to_contain_text(f"{label} {amount}")
    handoff = record.locator(".exchange-handoff")
    if note:
        expect(record).to_contain_text(note)
        expect(handoff.get_by_text("登记退件交接", exact=True)).to_be_visible()
    else:
        expect(handoff).to_have_count(0)


def run_case(origin, buyer, admin, scenario, auth, screenshots):
    source, kind, order, sku, quantity, unit, name, draft_sku = scenario
    slug = f"{source}-{kind}"
    label = "退货" if kind == "return" else "换货"
    record_status = "已提交" if kind == "return" else "待核实"
    approved = "退货已批准" if kind == "return" else "换货已批准，待退回"
    amount = f"{quantity} {unit}"
    request_reason = f"验收{label}：" + ("外盒未开启，申请退回。" if kind == "return" else "卡扣无法闭合，申请同款换发。")
    note = f"已审核{label}，确认 {amount}，请登记交回原商品。"
    buyer.locator("#order-query").fill(order)
    card = buyer.locator(f'[data-order-id="{order}"]')
    card.get_by_role("button", name=label+"服务", exact=True).click()
    dialog = buyer.get_by_role("dialog", name="订单详情")
    entry = dialog.locator(f"#demo-{kind}-entry")
    if entry.get_attribute("open") is None:
        entry.locator("summary").click()
    entry.get_by_label("选择商品").select_option(sku)
    entry.locator(f"#demo-{kind}-quantity").fill(str(quantity))
    if source == "initial":
        entry.get_by_label("商品包装状态").select_option("false" if kind == "return" else "true")
    entry.get_by_label(label + "原因").fill(request_reason)
    with buyer.expect_response(re.compile(rf"/api/store/demo-orders/{kind}$")) as creation:
        entry.get_by_role("button", name=f"提交{label}申请", exact=True).click()
    response = creation.value
    assert response.ok, response.text()
    new_row = response.json()["order"]
    item = next(row for row in new_row[kind+"s"] if row["reason"] == request_reason and row["sku"] == sku)
    claim = item["id"]
    assert item["quantity"] == quantity, item
    record = dialog.locator("#demo-store-service-" + claim)
    record_label = "退货" if kind == "return" else "申请换货"
    detail_status(dialog, record, order, record_status, record_label, amount)
    field = entry.get_by_label(label+"原因")
    draft = "另一件的"+label+"说明还在编辑，请保留。"
    empty_form = draft_sku and source == "initial"
    if draft_sku:
        if entry.get_attribute("open") is None:
            entry.locator("summary").click()
        if empty_form:
            entry.locator("summary").focus()
            expect(field).to_have_value("")
        else:
            entry.get_by_label("选择商品").select_option(draft_sku)
            field.fill(draft)
            field.focus()
    else:
        expect(entry).not_to_have_attribute("open", "")

    admin.get_by_role("tab", name="待办与通知", exact=True).click()
    admin.locator("#workbench-refresh").click()
    task = admin.locator("#workbench-todos li").filter(has_text=order).filter(has_text="审核申请")
    task.get_by_role("button").click()
    panel = admin.locator("#claim-editor")
    expect(panel).to_contain_text(order)
    expect(panel).to_contain_text(claim)
    expect(panel).to_contain_text(name)
    admin.locator("#claim-action").select_option("approve")
    if kind == "exchange":
        admin.locator("#claim-quality").check()
    admin.locator("#claim-note").fill(note)
    with admin.expect_response(re.compile(rf"/{claim}/transition$")) as approval:
        admin.locator("#claim-submit").click()
    result = approval.value
    assert result.ok and result.json()["claim"]["status"] == "approved", result.text()
    expect(admin.locator("#claim-outcome")).to_contain_text("已更新申请")
    if screenshots:
        admin.screenshot(path=screenshots/f"{slug}-admin.png")
    admin.locator("#claim-close").click()

    buyer.bring_to_front()
    refresh = dialog.locator("#demo-detail-update")
    if draft_sku:
        expect(refresh).to_have_text(re.compile(label+r"已批准.*查看最新进度"), timeout=30000)
        detail_status(dialog, record, order, record_status, record_label, amount)
        expect(entry).to_have_attribute("open", "")
        if empty_form:
            expect(entry.locator("summary")).to_be_focused()
            expect(field).to_have_value("")
            entry.get_by_label("选择商品").select_option(draft_sku)
            field.fill(draft)
            field.focus()
        expect(field).to_have_value(draft)
        expect(field).to_be_focused()
        field.press("End")
        buyer.keyboard.insert_text("！")
        if screenshots:
            buyer.screenshot(path=screenshots/f"{slug}-buyer-update.png")
        refresh.click()
        expect(field).to_have_value(draft+"！")
        expect(entry.get_by_label("选择商品")).to_have_value(draft_sku)
    else:
        expect(record.locator(".return-state")).to_have_text(approved, timeout=30000)
        expect(refresh).to_be_hidden()
    detail_status(dialog, record, order, approved, record_label, amount, note)
    if screenshots:
        buyer.screenshot(path=screenshots/f"{slug}-buyer-approved.png")

    dialog.get_by_role("button", name="关闭", exact=True).click()
    news = buyer.locator("#order-news")
    if news.get_attribute("open") is None:
        news.locator("summary").click()
    suffix = claim[-8:]
    notification = news.locator("#order-news-list li").filter(has_text=order).filter(has_text=suffix).filter(has_text="审核通过")
    expect(notification.locator(".order-activity-context")).to_contain_text(name)
    expect(notification.locator(".order-activity-context")).to_contain_text(amount)
    notification.get_by_role("button", name="查看详情", exact=True).click()
    expect(record).to_be_focused()
    detail_status(dialog, record, order, approved, record_label, amount, note)
    if screenshots:
        buyer.screenshot(path=screenshots/f"{slug}-buyer-notice.png")

    buyer.reload(wait_until="networkidle")
    expect(dialog).to_be_visible()
    detail_status(dialog, record, order, approved, record_label, amount, note)
    if screenshots:
        buyer.screenshot(path=screenshots/f"{slug}-buyer-reloaded.png")
    handoff = record.locator(".exchange-handoff")
    handoff.locator("summary").click()
    handoff.get_by_label("交接方式").select_option("counter")
    with buyer.expect_response(re.compile(rf"/api/store/demo-orders/{kind}-handoff$")) as recorded:
        handoff.get_by_role("button", name="保存交接登记", exact=True).click()
    handoff_response = recorded.value
    body = handoff_response.request.post_data_json
    assert handoff_response.ok and (body["order_id"], body["claim_id"]) == (order, claim), (body, handoff_response.text())
    expect(record.locator(".return-state")).to_have_text("等待仓库核对")
    expect(record.locator(".exchange-handoff-record")).to_contain_text("当面交回")
    authorized = store.call(origin, f"{store.ORDERS}/detail?id={order}", headers=auth)["order"]
    written = next(row for row in authorized[kind+"s"] if row["id"] == claim)
    assert written["sku"] == sku and written["quantity"] == quantity and written["return_handoff"]["mode"] == "counter"
    dialog.get_by_role("button", name="关闭", exact=True).click()
    update = "open-form-preserved" if empty_form else "draft-preserved" if draft_sku else "automatic"
    print(slug, order, claim, amount, update, f"{record_status} → {approved} → 等待仓库核对", flush=True)
    return dict(origin=source, kind=kind, order=order, claim=claim, sku=sku, quantity=quantity, unit=unit,
                initial_status=record_status, approval_status=approved, notice_target=True, browser_reload=True,
                open_detail_update=update, handoff_reported=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    origin = args.origin.rstrip("/")
    parts = urlsplit(origin)
    if (parts.scheme != "http" or parts.hostname != "127.0.0.1" or not parts.port
            or parts.port in (8761, 8768) or parts.path or parts.query or parts.fragment
            or parts.username or parts.password):
        parser.error("This test writes orders. Use a fresh disposable loopback store.")
    key = args.key_file.read_text("ascii").strip()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    cases, auth = prepare(origin, key)
    results = []
    with sync_playwright() as pw, pw.firefox.launch() as desktop, pw.webkit.launch() as mobile:
        buyer = mobile.new_page(viewport={"width": 320, "height": 480}, reduced_motion="reduce")
        admin = desktop.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
        errors = []
        for page in (buyer, admin):
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(18000)
        buyer.goto(origin+"/after-sales", wait_until="networkidle")
        buyer.get_by_role("button", name="登录顾客一", exact=True).click()
        expect(buyer.get_by_role("heading", name="商城订单与售后")).to_be_visible()
        admin.goto(origin+"/operator", wait_until="networkidle")
        admin.locator("#operator-key").fill(key)
        admin.locator("#operator-unlock").click()
        expect(admin.get_by_role("tab", name="待办与通知")).to_be_visible()
        for scenario in cases:
            results.append(run_case(origin, buyer, admin, scenario, auth, args.screenshots))
            if args.output:
                args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8")
        assert not errors, errors
        for page in (buyer, admin):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


if __name__ == "__main__":
    main()
