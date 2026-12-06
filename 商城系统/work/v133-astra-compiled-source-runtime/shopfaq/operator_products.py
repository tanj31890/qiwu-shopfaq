"""Resolve product evidence only from the order and line recorded by an operator item."""

from commerce_errors import CommerceError
from order_line_tickets import line_ticket
from support import PUBLIC_COLUMNS, ticket_number


def case_product(catalog, storefront, customer, order_id, sku, line_id=None):
    try:
        order = catalog.get_order(customer, order_id)
    except CommerceError as exc:
        if exc.status != 404:
            raise
        return None
    matches = [line for line in order["lines"] if line["product_id"] == sku
               and (line_id is None or line["line_id"] == line_id)]
    if len(matches) != 1:
        return None
    line = matches[0]
    purchase = line.get("purchase")
    if purchase:
        reference = purchase.get("catalogue_reference") or {}
        name, unit = purchase["name"], purchase["unit"]
        edition = purchase["edition"]
        fields = purchase.get("fields", {})
        source = reference.get("source") or "案例订单成交规格"
        entry = storefront(reference["id"], reference=reference) if storefront and reference.get("id") else None
    else:
        profile = catalog.get_product(sku)
        name, unit = profile["name"], "件"
        edition = line.get("edition")
        fields = {**profile.get("attributes", {})}
        if profile.get("connector"):
            fields["接口"] = profile["connector"]
        if profile.get("features"):
            fields["产品特征"] = "、".join(profile["features"])
        source = "案例商品资料"
        entry = None
    return dict(source="case", order_id=order["id"], line_id=line["line_id"], sku=sku,
                name=name, unit=unit, edition=edition, quantity=line["quantity"],
                unit_price_cents=line["paid_unit_cents"], paid=order["paid"],
                subtotal_cents=line["quantity"] * line["paid_unit_cents"], fields=fields,
                field_source=source, catalogue=entry)


def claim_product(catalog, storefront, claim):
    return case_product(catalog, storefront, claim["customer_id"], claim["order_id"],
                        claim["product_id"], claim["line_id"])


def ticket_product(handoff, storefront, ticket_id):
    number = handoff._call(ticket_number, ticket_id)
    with handoff.tickets.connection(readonly=True) as db:
        row = db.execute(f"SELECT {PUBLIC_COLUMNS}, visitor FROM tickets WHERE id=?", (number,)).fetchone()
    if row is None:
        raise CommerceError(404, "ticket_not_found", "未找到这张工单。")
    owner = row["visitor"]
    if not owner.startswith("customer:") or not row["order_id"] or not row["product_id"]:
        return None
    ticket = line_ticket(row)
    return case_product(handoff.catalog, storefront, owner.removeprefix("customer:"),
                        row["order_id"], row["product_id"], ticket["line_id"] if ticket else None)
