"""Confirmed, customer-scoped private order handoffs in the existing support queue."""

import re

from commerce_errors import CommerceError
from order_line_tickets import line_ticket, owned_ticket
from support import SupportError, checked_text


class CommerceHandoff:
    def __init__(self, tickets, catalog):
        self.tickets = tickets
        self.catalog = catalog

    def _owner(self, customer):
        if not isinstance(customer, str) or customer not in self.catalog.customer_ids:
            raise CommerceError(401, "unauthorized", "请使用有效的客户会话。")
        return "customer:" + customer

    @staticmethod
    def _call(operation, *args):
        try:
            return operation(*args)
        except SupportError as exc:
            codes = {400: "invalid_request", 404: "ticket_not_found", 409: "ticket_conflict"}
            raise CommerceError(exc.status, codes.get(exc.status, "handoff_error"), str(exc)) from exc

    @staticmethod
    def _product_ids(order):
        return list(dict.fromkeys(line["product_id"] for line in order["lines"]))

    def create(self, customer, body):
        owner = self._owner(customer)
        fields = {"request_id", "order_id", "summary", "confirmed"}
        if not isinstance(body, dict) or body.keys() != fields or body["confirmed"] is not True:
            raise CommerceError(400, "confirmation_required", "请确认订单及工单说明后提交。")
        order = self.catalog.get_order(customer, body["order_id"])
        key = body["request_id"]
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", key):
            raise CommerceError(400, "invalid_request", "工单请求编号无效。")
        summary = self._call(checked_text, body["summary"], "工单说明")
        products = self._product_ids(order)
        # A multi-product order has no unambiguous primary SKU for this handoff.
        sku = products[0] if len(products) == 1 else None
        ticket, created = self._call(self.tickets.create, owner, key, "order", summary, sku, order["id"])
        return dict(ticket, product_ids=products), created

    def list(self, customer, *, include_lines=False):
        rows = self._call(self.tickets.list, self._owner(customer))
        result = []
        for row in rows:
            item = line_ticket(row)
            if item is None:
                order = self.catalog.get_order(customer, row["order_id"])
                result.append(dict(row, product_ids=self._product_ids(order)))
            elif include_lines:
                result.append(item)
        if include_lines:
            from manual_reviews import attach_decisions
            return attach_decisions(self,result)
        return result

    def cancel(self, customer, ticket_id):
        owner = self._owner(customer)
        current = owned_ticket(self, owner, ticket_id)
        if line_ticket(current) is not None:
            raise CommerceError(404, "ticket_not_found", "未找到这张订单工单。")
        ticket = self._call(self.tickets.cancel, owner, current["id"])
        order = self.catalog.get_order(customer, ticket["order_id"])
        return dict(ticket, product_ids=self._product_ids(order))
