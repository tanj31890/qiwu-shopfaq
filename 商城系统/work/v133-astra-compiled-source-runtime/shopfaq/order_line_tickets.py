"""Confirmed receipt issues for a customer's exact purchased order line."""

import re

from commerce_errors import CommerceError
from support import PUBLIC_COLUMNS, checked_text, ticket_number


# These queue topics are issued only here. The public intake accepts its own
# fixed topic list, and the original private intake always writes "order".
# Stable human-readable prefixes also let an older operator client display
# issue and line without migrating existing queue databases or backups.
ISSUE_NAMES = {"shortage": "少件或缺配件", "damage": "到货破损", "wrong_item": "发错商品"}
ROW_MARKER = " · 商品行 "
MULTIPLE = "多个问题："
ISSUE_TOPICS = {code: name + ROW_MARKER for code, name in
                {**ISSUE_NAMES, "delivery": "包裹记录待核对", "unsure": "问题待核对"}.items()}


def line_ticket(row):
    if row is not None:
        for issue, prefix in ISSUE_TOPICS.items():
            if row["topic"].startswith(prefix):
                return dict(row, issue=issue, line_id=row["topic"][len(prefix):])
        if row["topic"].startswith(MULTIPLE):
            labels, marker, line_id = row["topic"][len(MULTIPLE):].partition(ROW_MARKER)
            issues = [code for code, name in ISSUE_NAMES.items() if name in labels.split("、")]
            if marker and line_id and len(issues) >= 2 and labels == "、".join(ISSUE_NAMES[code] for code in issues):
                return dict(row, issue="multiple", issues=issues, line_id=line_id)
    return None


def request_key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", value):
        raise CommerceError(400, "invalid_request", "工单请求编号无效。")
    return value


def check_fields(body, fields):
    if not isinstance(body, dict) or body.keys() != fields:
        raise CommerceError(400, "invalid_request", "订单行工单字段无效。")


def owned_ticket(handoff, owner, ticket_id):
    number = handoff._call(ticket_number, ticket_id)
    with handoff.tickets.connection(readonly=True) as conn:
        return handoff._call(handoff.tickets._get, conn, owner, number)


def create(handoff, customer, owner, body):
    fields = {"order_id", "line_id", "issue", "summary", "confirmed", "request_id"}
    multiple = isinstance(body, dict) and body.get("issue") == "multiple"
    check_fields(body, fields | {"issues"} if multiple else fields)
    if body["confirmed"] is not True:
        raise CommerceError(400, "confirmation_required", "请核对订单、商品行和问题说明后确认提交。")
    key = request_key(body["request_id"])
    issue = body["issue"]
    if not isinstance(issue, str) or issue not in ISSUE_TOPICS and not multiple:
        raise CommerceError(400, "invalid_issue", "请选择有效的商品问题或物流核对类别。")
    if multiple:
        selected = body["issues"]
        if (not isinstance(selected, list) or not 2 <= len(selected) <= len(ISSUE_NAMES)
                or any(not isinstance(code, str) or code not in ISSUE_NAMES for code in selected)
                or len(set(selected)) != len(selected)):
            raise CommerceError(400, "invalid_issues", "同一商品行的多问题工单需要选择至少两种不同问题。")
        names = "、".join(name for code, name in ISSUE_NAMES.items() if code in selected)
        prefix = MULTIPLE + names + ROW_MARKER
    else:
        prefix = ISSUE_TOPICS[issue]
    summary = handoff._call(checked_text, body["summary"], "问题说明")
    order = handoff.catalog.get_order(customer, body["order_id"])
    line = next((item for item in order["lines"] if item["line_id"] == body["line_id"]), None)
    if line is None:
        raise CommerceError(404, "line_not_found", "所选订单中未找到该商品行。")
    topic = prefix + line["line_id"]
    # Tickets.create compares topic, summary, SKU and order under BEGIN IMMEDIATE.
    row, created = handoff._call(handoff.tickets.create, owner, key, topic, summary,
                                 line["product_id"], order["id"])
    return (201 if created else 200), {"ticket": line_ticket(row)}


def follow_up(handoff, owner, ticket_id, body):
    check_fields(body, {"request_id", "summary", "confirmed"})
    if body["confirmed"] is not True:
        raise CommerceError(400, "confirmation_required", "请核对原工单和补充说明后确认提交。")
    request_id = request_key(body["request_id"])
    summary = handoff._call(checked_text, body["summary"], "补充说明")
    parent = line_ticket(owned_ticket(handoff, owner, ticket_id))
    if parent is None:
        raise CommerceError(404, "ticket_not_found", "未找到这张订单行工单。")
    row, created = handoff._call(handoff.tickets.create, owner, request_id, None, summary,
                                 None, None, parent["id"], True)
    return (201 if created else 200), {"ticket": line_ticket(row)}


def dispatch_line_tickets(handoff, customer, method, path, read_body):
    """Dispatch the part of the path after /support/order-line-tickets."""
    owner = handoff._owner(customer)
    if method == "GET" and not path:
        rows = handoff._call(handoff.tickets.list, owner)
        return 200, {"tickets": [ticket for row in rows if (ticket := line_ticket(row)) is not None]}
    if method == "POST":
        if not path:
            return create(handoff, customer, owner, read_body())
        if path == ["recover"]:
            body = read_body()
            check_fields(body, {"request_id"})
            key = request_key(body["request_id"])
            with handoff.tickets.connection(readonly=True) as conn:
                row = conn.execute(f"SELECT {PUBLIC_COLUMNS} FROM tickets WHERE visitor=? AND request_id=?",
                                   (owner, key)).fetchone()
            return 200, {"ticket": line_ticket(row)}
        if len(path) == 2 and path[1] == "follow-up":
            return follow_up(handoff, owner, path[0], read_body())
        if len(path) == 2 and path[1] == "cancel":
            check_fields(read_body(), set())
            row = owned_ticket(handoff, owner, path[0])
            if line_ticket(row) is None:
                raise CommerceError(404, "ticket_not_found", "未找到这张订单行工单。")
            row = handoff._call(handoff.tickets.cancel, owner, row["id"])
            return 200, {"ticket": line_ticket(row)}
    raise CommerceError(404, "not_found", "未找到订单行工单接口。")
