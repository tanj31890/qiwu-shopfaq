"""Present prepaid catalogue orders through the storefront without copying their ledgers."""

from collections import defaultdict
import re

from commerce_errors import CommerceError
from commerce_fulfillment import delivered
from demo_orders import OrderError
from order_line_tickets import create as create_ticket, line_ticket, owned_ticket
from manual_reviews import attach_decisions


def is_initial(order_id):
    return isinstance(order_id, str) and re.fullmatch(r"CO-[0-9]+", order_id) is not None


def event_label(status):
    return {"已付款": "付款", "运输中": "发货", "已发货": "发货",
            "已签收": "确认收货", "待付款": "提交订单"}.get(status, status)


def line_receipt(order, line):
    if "parcels" not in order:
        return line["quantity"] if order["signed_on"] else 0
    return sum(item["quantity"] for parcel in order["parcels"]
               if parcel["direction"] == "outbound" and delivered(parcel)
               for item in parcel["items"] if item["line_id"] == line["line_id"])


def claim_record(claim):
    status = claim["status"]
    received = claim["received_quantity"]
    posted_units = next((row["quantity"] for row in claim["ledger"] if row["kind"] == "refund"), received)
    if status == "completed":
        if claim.get("legacy_exchange_unverified"):
            posted_units = claim["quantity"]
        remaining = posted_units
    elif status == "rejected":
        remaining = claim["held_quantity"]
    else:
        remaining = 0 if status == "cancelled" else claim["quantity"]
    timeline = claim["timeline"]
    if status == "cancelled" and not (timeline and timeline[-1]["action"] == "close_unshipped"
                                      and timeline[-1]["actor"] == "operator"):
        status = "withdrawn"
    handoff = claim.get("return_handoff")
    return dict(
        id=claim["id"], request=claim["request_id"], sku=claim["line_id"], quantity=claim["quantity"],
        reason=claim["reason"], status=status,
        revision=claim["revision"], created=claim["created_at"], updated_at=claim["updated_at"],
        received_quantity=received, reserved_quantity=remaining, refund_cents=claim.get("requested_refund_cents", claim.get("refund_cents")),
        held_quantity=claim["held_quantity"],
        ledger=claim["ledger"], timeline=timeline, customer_can_cancel=claim["customer_can_cancel"],
        replacement_shipment=claim.get("replacement_shipment"),
        return_handoff={**handoff, "mode": "counter"} if handoff and handoff["mode"] == "dropoff" else handoff,
    )


class InitialStoreOrders:
    def __init__(self, commerce, references):
        self.commerce = commerce
        self.catalog = commerce.catalog
        self.claims = commerce.claims
        self.handoff = commerce.handoff
        self.references = references

    def order(self, owner, order_id):
        order = self.catalog.get_order(owner, order_id)
        if not order["paid"]:
            raise OrderError("未找到已付款的订单。", 404)
        return order

    @staticmethod
    def selected_line(order, key):
        line = next((line for line in order["lines"] if line["line_id"] == key), None)
        if not line:
            raise OrderError("所选订单中未找到该商品行。", 404)
        return line

    def reference(self, line):
        ref = (line.get("purchase") or {}).get("catalogue_reference") or {}
        doc = self.references.get(ref.get("id"))
        if doc and all(doc.get(name) == ref.get(name) for name in ("source", "product", "condition")):
            return doc

    def line_view(self, order, line, owner=None):
        purchase = line.get("purchase") or {}
        profile = self.catalog.get_product(line["product_id"])
        edition = purchase.get("edition") or line.get("edition")
        attrs = {"版本": edition} if edition else {}
        for field in ("颜色", "尺码", "规格", "容量", "型号"):
            datum = purchase.get("fields", {}).get(field)
            if datum and datum.get("value") not in (None, ""):
                attrs[field] = str(datum["value"])
        if "尺码" not in attrs and edition and re.fullmatch(r"[XSML\d]+(?:\.\d+)?\s*码", edition, re.I):
            attrs = {"尺码": edition}
        reference = self.reference(line)
        price = line["paid_unit_cents"]
        view = dict(
            sku=line["line_id"], product_id=line["product_id"],
            catalogue_sku=reference["id"] if reference else None, name=purchase.get("name") or profile["name"],
            attributes=attrs, unit=purchase.get("unit", "件"), quantity=line["quantity"],
            received_quantity=line_receipt(order, line), unit_price_cents=price,
            subtotal_cents=price * line["quantity"],
        )
        if owner:
            fields = purchase.get("fields") or {
                key: {"value": value, "unit": "code"}
                for key, value in profile.get("attributes", {}).items() if isinstance(value, (str,int,float))
            }
            unit_names = {"mm":"毫米","cm":"厘米","m":"米","count":"件","code":""}
            view["purchase_facts"] = {
                key: f"{value['value']}{value.get('display_unit') or unit_names.get(value['unit'],value['unit'])}"
                for key, value in fields.items()
            }
            view["service"] = {kind: self.quote(owner, order["id"], line["line_id"], kind, 1, False)
                               for kind in ("return", "exchange")}
        return view

    def tickets(self, owner):
        if self.handoff is None:
            return {}
        parent = self.handoff._owner(owner)
        rows = self.handoff._call(self.handoff.tickets.list, parent, True)
        result = defaultdict(list)
        for ticket in attach_decisions(self.handoff, rows):
            if ticket["order_id"]:
                result[ticket["order_id"]].append(line_ticket(ticket) or ticket)
        return result

    def issue_records(self, order, tickets):
        for ticket in tickets:
            key = ticket.get("line_id")
            if not key:
                matched = [line["line_id"] for line in order["lines"] if line["product_id"] == ticket["product_id"]]
                key = matched[0] if len(matched) == 1 else None
            status = {"queued": "submitted", "in_progress": "reviewing", "cancelled": "withdrawn",
                      "resolved": "resolved"}.get(ticket["status"], ticket["status"])
            events = []
            if ticket["resolution"]:
                events.append(dict(status=status, at=ticket["updated_at"], note=ticket["resolution"]))
            yield dict(id=ticket["id"], sku=key, request=ticket["request_id"], status=status,
                       issue=ticket.get("issue", "unsure"), summary=ticket["summary"], created=ticket["created_at"],
                       events=events, revision=1, customer_can_cancel=ticket["status"] == "queued",
                       decision=ticket.get("decision"), parent_id=ticket.get("parent_id"))

    def view(self, order, owner, *, detailed, tickets):
        events = [dict(label="提交订单", at=order["ordered_on"])]
        events.extend(dict(label=event_label(row["status"]), at=row["date"]) for row in order["events"]
                      if event_label(row["status"]) != "提交订单")
        applications = self.claims.for_order(owner, order["id"], include_requests=True) if detailed else ()
        units = order.get("shipment_units", [])
        stage = ("received" if order["signed_on"] else "out_for_delivery" if any(unit["can_confirm"] for unit in units)
                 else "shipped" if order["tracking"] else "pending")
        managed = {"shipment_units": units} if units else {}
        if units:
            events = [event for event in events if event["label"] != "确认收货"]
            if units[0]["scope"] == "order":
                events.extend(dict(label="派送", at=event["recorded_at"], parcel_id=unit["id"])
                              for unit in units for event in unit["events"] if event["action"] == "out_for_delivery")
            if stage == "received":
                last_receipt = max(event["recorded_at"] for unit in units for event in unit["events"]
                                   if event["action"] == "receive")
                events.append(dict(label="确认收货", at=last_receipt, recorded_receipt=True))
        if units and units[0]["scope"] == "order":
            unit = units[0]
            managed["shipment"] = dict(carrier=unit["carrier"], tracking=unit["tracking"],
                                       managed=True, revision=unit["revision"], events=unit["events"])
        return dict(id=order["id"], created=order["ordered_on"], status="已收货" if order["signed_on"] else order["status"],
                    stage=stage,
                    initial_purchase=True, timeline=events, parcels=order.get("parcels", []), tracking=order["tracking"],
                    lines=[self.line_view(order, line, owner if detailed else None) for line in order["lines"]],
                    total_cents=order["paid_cents"], delivery=None, delivery_choices=[],
                    returns=[claim_record(row) for row in applications if row["kind"] == "return"],
                    exchanges=[claim_record(row) for row in applications if row["kind"] == "exchange"],
                    issues=list(self.issue_records(order, tickets)), **managed)

    def list(self, owner, *, include_pending=False):
        tickets = self.tickets(owner)
        pending = defaultdict(list)
        if include_pending:
            for claim in self.claims.list(owner):
                if claim["status"] == "approved" and not claim.get("return_handoff") and not claim["received_quantity"]:
                    pending[claim["order_id"]].append({"id":claim["id"], "sku":claim["line_id"]})
        orders = []
        for row in self.catalog.list_orders(owner):
            if not row["paid"]:
                continue
            order_id = row["id"]
            view = self.view(self.order(owner, order_id), owner, detailed=False, tickets=tickets.get(order_id, []))
            if include_pending:
                view["pending_handoffs"] = pending.get(order_id, [])
            orders.append(view)
        return orders

    def detail(self, owner, order_id):
        raw = self.order(owner, order_id)
        return self.view(raw, owner, detailed=True, tickets=self.tickets(owner).get(raw["id"], []))

    def quote(self, owner, order_id, sku, kind, quantity, opened):
        if kind not in ("return", "exchange"):
            raise OrderError("请选择退货或换货。")
        quote = self.claims.quote(owner, dict(order_id=order_id, line_id=sku, kind=kind,
                                             quantity=quantity, opened=opened))
        policy = quote["policy"]
        return dict(
            eligible=quote["eligible"], available_quantity=quote["available_quantity"],
            reason_codes=quote["reason_codes"],
            reasons=[reason.replace("本模拟食品订单", "这件食品") for reason in quote["reasons"]],
            as_of=quote["as_of"], signed_on=quote["signed_on"], deadline=quote["deadline"],
            refund_cents=quote["refund_cents"], policy=policy["title"] if policy else None,
            requires_unopened=bool(policy and policy["fields"]["requires_unopened"]),
        )

    def change(self, owner, order_id, action, body):
        raw = self.order(owner, order_id)
        if action in ("/return", "/exchange") and body.keys() == {
                "order_id", "request", "sku", "quantity", "reason", "opened"}:
            self.selected_line(raw, body["sku"])
            self.claims.create(owner, dict(order_id=raw["id"], line_id=body["sku"], kind=action[1:],
                                            quantity=body["quantity"], opened=body["opened"],
                                            reason=body["reason"], request_id=body["request"]))
        elif action == "/withdraw-return" and body.keys() == {
                "order_id", "return_id", "expected_revision", "request_id"}:
            claim = self.claims.detail(owner, body["return_id"])
            if claim["order_id"] != raw["id"]:
                raise OrderError("本单没有该售后申请。", 404)
            self.claims.cancel(owner, claim["id"], dict(expected_revision=body["expected_revision"],
                                                        request_id=body["request_id"], note="顾客撤回申请。"))
        elif action in ("/return-handoff", "/exchange-handoff") and body.keys() in (
                {"order_id", "claim_id", "expected_revision", "request", "mode"},
                {"order_id", "claim_id", "expected_revision", "request", "mode", "carrier", "tracking"}):
            claim = self.claims.detail(owner, body["claim_id"])
            if claim["order_id"] != raw["id"] or claim["kind"] != action[1:].split("-")[0]:
                raise OrderError("本单没有该售后申请。", 404)
            details = {key: body[key] for key in ("carrier", "tracking") if key in body}
            self.claims.record_handoff(owner, claim["id"], dict(
                **details, expected_revision=body["expected_revision"], request_id=body["request"],
                mode="dropoff" if body["mode"] == "counter" else body["mode"]))
        elif self.handoff and action == "/issue" and body.keys() == {"order_id", "request", "sku", "issue", "summary"}:
            line = self.selected_line(raw, body["sku"])
            if body["issue"] not in ("delivery","unsure") and not line_receipt(raw,line):
                raise OrderError("商品尚未签收，可先登记物流问题。",409)
            create_ticket(self.handoff, owner, self.handoff._owner(owner), dict(
                order_id=raw["id"], line_id=body["sku"], issue=body["issue"], summary=body["summary"],
                confirmed=True, request_id=body["request"]))
        elif self.handoff and action == "/withdraw-issue" and body.keys() == {
                "order_id", "issue_id", "expected_revision", "request_id"}:
            parent = self.handoff._owner(owner)
            ticket = owned_ticket(self.handoff, parent, body["issue_id"])
            if ticket["order_id"] != raw["id"]:
                raise OrderError("本单没有该工单。", 404)
            self.handoff._call(self.handoff.tickets.cancel, parent, ticket["id"])
        else:
            raise OrderError("请核对当前订单和所选操作。")
        return self.detail(owner, raw["id"])

