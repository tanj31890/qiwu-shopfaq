"""Order notifications and admin tasks projected from authoritative order records."""

from datetime import datetime, timedelta, timezone

from demo_orders import OrderError
from demo_exchange import claim_purchase, read_claims
import receipt_issues


LOCAL_TIME = timezone(timedelta(hours=8))
CLAIM_STATUS = {
    "submitted": "已提交，等待审核", "approved": "审核通过，可交回商品",
    "received": "商家已收到退回的商品", "inspection_hold": "等待核实商品情况",
    "replacement_shipped": "换发商品已发出", "completed": "已办结",
    "rejected": "未通过审核", "withdrawn": "申请已撤回", "cancelled": "申请已撤回",
}
ISSUE_STATUS = {
    "submitted": "等待处理", "queued": "等待处理", "reviewing": "正在处理",
    "resolved": "已处理", "withdrawn": "已撤回", "cancelled": "已撤回",
}
LOGISTICS_TITLES = {
    "提交订单": "订单已提交", "发货": "订单已发货", "派送": "包裹开始派送",
    "确认收货": "订单已确认收货", "更新运单": "运单信息已更新", "取消订单": "订单已取消",
}
CLAIM_TODO = {
    "submitted": "审核申请", "inspection_hold": "核实退回商品",
    "replacement_shipped": "核对换发签收",
}


def notice(key, kind, order_id, title, message, at, target, *, sku=None, record_id=None):
    return dict(id=f"{kind}:{key}:{at}", order_id=order_id, kind=kind, title=title, message=message,
                at=at, target=target, **({"sku": sku} if sku else {}),
                **({"record_id": record_id} if record_id else {}))


def moment(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=LOCAL_TIME)
    return parsed.timestamp()


def newest(rows):
    return sorted((row for row in rows if row["at"]), key=lambda row: (moment(row["at"]),row["id"]),
                  reverse=True)


def page_of(rows, page, size):
    total = len(rows)
    pages = max(1, (total + size - 1) // size)
    page = min(page, pages)
    start = (page - 1) * size
    return rows[start:start + size], dict(page=page, pages=pages, total=total)


def order_notices(order):
    tracking_updates = set()
    for step in order["timeline"]:
        label = step["label"]
        if label not in LOGISTICS_TITLES or not step["at"]:
            continue
        number = step.get("tracking")
        message = " · ".join(part for part in (step.get("carrier"), f"运单号 {number}" if number else None) if part)
        if not message:
            message = {
                "提交订单": "可在订单详情核对成交商品。",
                "确认收货": "可在订单详情查看本单的售后服务。",
            }.get(label, "可查看订单的最新配送进度。")
        kind = "order" if label in {"提交订单","取消订单"} else "logistics"
        key = f"{order['id']}:{label}"
        if label == "更新运单":
            if step["at"] in tracking_updates:
                key += f":{step['revision']}"
            tracking_updates.add(step["at"])
        yield notice(key,kind,order["id"],LOGISTICS_TITLES[label],message,step["at"],
                     "details" if kind == "order" else "logistics")
    if order.get("delivery_updated_at"):
        yield notice(f"{order['id']}:delivery","logistics",order["id"],"收货点已更新",
                     "可在配送进度核对收货点。",order["delivery_updated_at"],"logistics")


def has_partial_receipt(record):
    return record["status"] == "approved" and 0 < record.get("received_quantity", 0) < record["quantity"]


def notice_purchase(purchase):
    attributes = purchase.get("attributes")
    if attributes is None:
        fields = purchase.get("fields") or {}
        attributes = {axis: str(fields[axis]["value"])
                      for axis in ("颜色", "尺码", "规格", "容量", "型号")
                      if axis in fields and fields[axis].get("value") not in (None, "")}
    return {"name": purchase["name"], "edition": purchase.get("edition") or "标准款",
            "unit": purchase.get("unit") or "件", "attributes": attributes}


def claim_notice(order_id, kind, record, *, past=False, line=None):
    label = "退货" if kind == "return" else "换货"
    status = record["status"]
    summary = CLAIM_STATUS.get(status, "请查看申请详情")
    message = "可核对该申请的处理记录。"
    if has_partial_receipt(record):
        summary = "已部分实收，等待核对余件"
        message = f"仓库累计实收 {record['received_quantity']} / {record['quantity']}，可在申请中核对处理进度。"
    elif status == "approved" and record.get("return_handoff"):
        summary = "已登记退回交接，等待商家核实"
    timeline = record.get("timeline") or []
    latest_action = timeline[-1]["action"] if timeline else None
    purchase = record.get("purchase") or (claim_purchase(line) if line else {})
    if status == "rejected":
        held = record.get("held_quantity", 0)
        if held:
            summary = "质检未通过，原商品去向待核对"
            message = f"仍有 {held} {purchase.get('unit', '件')} 待核对，未记录退款或换发。"
        elif latest_action == "reconcile_custody":
            summary = "已核对原商品去向"
            message = "实物去向已核对，未记录退款或换发。"
    if status == "cancelled" and latest_action == "close_unshipped":
        summary = "已核实未退回，申请已关闭"
        message = "商家已核实商品未交回，未记录退款或换发。"
    if kind == "exchange" and status == "replacement_shipped" and latest_action == "correct_replacement_tracking":
        shipment = record["replacement_shipment"]
        summary = "换发运单已更正"
        message = f"{shipment['carrier']} · 运单号 {shipment['tracking']}"
    if status == "completed" and kind == "return" and any(
            event["kind"] == "refund" for event in record.get("ledger", [])):
        summary = "退款已记入售后记录"
    item = notice(record["id"],kind,order_id,f"{label}申请 · {summary}",message,
                  record.get("updated_at") or record.get("created") or record.get("created_at"),
                  f"case_{kind}" if past else kind, sku=record.get("sku") or record.get("line_id"),
                  record_id=record["id"])
    item["quantity"] = record["quantity"]
    item["service_status"] = status
    item["service_revision"] = record.get("revision")
    if purchase.get("name"):
        item["purchase"] = notice_purchase(purchase)
    return item


def claim_task(item, record):
    status = record["status"]
    if record.get("held_quantity", 0) > 0:
        return dict(item, title="核对商家留存的退回商品")
    if has_partial_receipt(record):
        remaining = record["quantity"] - record["received_quantity"]
        unit = record.get("purchase", {}).get("unit", "件")
        return dict(item, title="核对尚未实收的商品",
                    message=f"尚有 {remaining} {unit} 未入库。请补记实收，或核实余件不随本申请退回后结束分批收货。")
    if status == "approved" and record.get("return_handoff"):
        return dict(item, title="核对退回商品的交接")
    if status == "received":
        if item["kind"] == "exchange":
            title = "登记换发商品"
        elif "complete" in record.get("allowed_actions", ("complete",)):
            title = "记录模拟退款"
        else:
            title = "处理已收回商品"
        return dict(item, title=title, message="按仓库实收数量处理该申请。")
    if title := CLAIM_TODO.get(status):
        return dict(item, title=title)
    return None


def issue_notice(order_id, record, *, queue=False):
    status = ISSUE_STATUS.get(record["status"], "请查看记录")
    kind = "queue" if queue else "issue"
    return notice(record["id"],kind,order_id,f"商品问题 · {status}","可查看处理情况和商家的答复。",
                  record.get("updated_at") or record.get("created") or record.get("created_at"),
                  kind, sku=record.get("sku") or record.get("line_id"), record_id=record["id"])


def order_records(order):
    for kind, key in (("return","returns"),("exchange","exchanges"),("issue","issues")):
        for record in order.get(key, []):
            yield kind,record


def initial_logistics_notices(order):
    titles = {"tracking": "运单信息已更新", "out_for_delivery": "包裹开始派送", "receive": "已确认收到包裹"}
    for unit in order.get("shipment_units", []):
        for event in unit["events"]:
            reference = f"原发包裹 {unit['ordinal']}" if unit["scope"] == "parcel" else "整单配送"
            message = " · ".join(value for value in (reference, event["carrier"], f"运单号 {event['tracking']}") if value)
            item = notice(f"{order['id']}:{unit['id']}:{event['revision']}", "logistics", order["id"],
                          titles[event["action"]], message, event["recorded_at"], "logistics")
            yield dict(item, parcel_id=unit["id"], shipment_revision=event["revision"])


def customer_notifications(owner, orders, historical):
    rows = []
    if orders:
        for order in orders.list(owner):
            rows.extend(order_notices(order))
            lines = {line["sku"]: line for line in order["lines"]}
            for kind, record in order_records(order):
                rows.append(issue_notice(order["id"],record) if kind == "issue" else
                            claim_notice(order["id"],kind,record,line=lines.get(record["sku"])))
    if historical:
        placed = historical.list(owner)
        past_orders = {order["id"] for order in placed}
        for order in placed:
            rows.extend(initial_logistics_notices(order))
        for order_id, tickets in historical.tickets(owner).items():
            if order_id in past_orders:
                for ticket in tickets:
                    rows.append(issue_notice(order_id, ticket))
        for claim in historical.claims.list(owner):
            if claim["order_id"] in past_orders:
                rows.append(claim_notice(claim["order_id"],claim["kind"],claim))
    return newest(rows)[:40]


def archived_shipments(historical):
    if historical:
        for owner in historical.catalog.customer_ids:
            for order in historical.list(owner):
                actions = dict.fromkeys(action for unit in order.get("shipment_units", [])
                                        for action in unit["logistics_actions"])
                yield dict(order, owner=owner, logistics_actions=list(actions))


def operator_shipments(orders, historical, order_id=None):
    if order_id is not None:
        if order_id.startswith("CO-"):
            for order in archived_shipments(historical):
                if order["id"] == order_id:
                    return order
            raise OrderError("未找到该订单。",404)
        if not orders:
            raise OrderError("本次启动未启用购物订单。",404)
        return orders.operator_logistics(order_id)
    current = orders.operator_logistics() if orders else []
    return [*current,*archived_shipments(historical)]


def search_shipments(orders, historical, page, query, stage):
    query = query.strip().casefold()
    matches = []
    for order in operator_shipments(orders, historical):
        if stage and order["stage"] != stage:
            continue
        shipment = order.get("shipment") or {}
        terms = [order["id"], order["owner"], order["status"], order.get("tracking"),
                 shipment.get("carrier"), shipment.get("tracking"),
                 *(parcel["tracking"] for parcel in order.get("parcels", [])),
                 *(unit.get("carrier") for unit in order.get("shipment_units", [])),
                 *(line["name"] for line in order["lines"])]
        if not query or any(query in (value or "").casefold() for value in terms):
            matches.append(order)
    items, paging = page_of(matches, page, 24)
    return dict(orders=items, paging=paging)


def operator_workbench(orders,historical,page=1):
    tasks, updates = [], []
    if orders:
        for order in orders.operator_logistics():
            order_id, stage = order["id"],order["stage"]
            updates.extend(order_notices(order))
            if stage in ("pending","shipped"):
                label = "登记发货" if stage == "pending" else "更新派送"
                tasks.append(notice(order_id,"logistics",order_id,label,"请在订单物流中核对配送状态。",
                                    order["timeline"][-1]["at"],"logistics"))
        with orders.connect() as db:
            for kind in ("return","exchange"):
                for record in read_claims(orders,db,kind=kind):
                    item = claim_notice(record["order_id"],kind,record)
                    updates.append(item)
                    if task := claim_task(item,record):
                        tasks.append(task)
            for record in receipt_issues.records(db):
                item = issue_notice(record["order_id"],record)
                updates.append(item)
                if record["status"] in ("submitted","reviewing"):
                    tasks.append(item)
    if historical:
        for order in archived_shipments(historical):
            updates.extend(initial_logistics_notices(order))
            for unit in order.get("shipment_units", []):
                if "out_for_delivery" in unit["logistics_actions"]:
                    reference = f"原发包裹 {unit['ordinal']}" if unit["scope"] == "parcel" else "整单配送"
                    at = unit["events"][-1]["recorded_at"] if unit["events"] else order["created"]
                    item = notice(f"{order['id']}:{unit['id']}", "logistics", order["id"], "更新派送",
                                  f"{reference} · 运单号 {unit['tracking']}", at, "logistics")
                    tasks.append(dict(item, parcel_id=unit["id"]))
        for claim in historical.claims.operator_list():
            item = claim_notice(claim["order_id"],claim["kind"],claim,past=True)
            updates.append(item)
            if task := claim_task(item,claim):
                tasks.append(task)
        if historical.handoff is not None:
            for ticket in historical.handoff.tickets.history():
                item = issue_notice(ticket["order_id"],ticket,queue=True)
                updates.append(item)
                if ticket["status"] == "queued":
                    tasks.append(item)
    todos, paging = page_of(newest(tasks), page, 24)
    return dict(todos=todos, paging=paging, notifications=newest(updates)[:40])
