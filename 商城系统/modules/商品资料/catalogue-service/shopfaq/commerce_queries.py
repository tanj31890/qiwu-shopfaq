"""Customer-scoped, read-only order summaries for the local commerce API."""

from commerce_errors import CommerceError


def recorded_refund_total(order, applications):
    """Validate posted demo refund entries against the order's paid amount."""
    refunded = 0
    for application in applications:
        if application["status"] != "completed" or application["kind"] != "return":
            continue
        entries = application["ledger"]
        if (len(entries) != 1 or entries[0]["kind"] != "refund" or entries[0]["mode"] != "local_demo"
                or type(entries[0]["amount_cents"]) is not int or entries[0]["amount_cents"] < 0):
            raise CommerceError(503, "ledger_inconsistent", "本地退款账本需要核对，暂时无法提供金额摘要。")
        refunded += entries[0]["amount_cents"]

    if refunded > order["paid_cents"]:
        raise CommerceError(503, "ledger_inconsistent", "模拟退款总额超过订单实付金额，请核对本地账本。")
    return refunded


def order_service_summary(catalog, claims, customer_id, order_id):
    order = catalog.get_order(customer_id, order_id)
    applications = claims.for_order(customer_id, order["id"])
    refunded = recorded_refund_total(order, applications)
    invoice = catalog.shop.active_policies(catalog.shop.as_of)["POL-INVOICE"]
    can_request = order["invoice_eligible"]
    return {
        "order_id": order["id"],
        "status": order["status"],
        "payment": {
            "paid": order["paid"], "paid_cents": order["paid_cents"],
            "mock_refunded_cents": refunded, "net_paid_cents": order["paid_cents"] - refunded,
            "basis": "退款金额来自本机模拟结算账本，银行到账状态未知。",
        },
        "fulfillment": {key: order[key] for key in ("ordered_on", "signed_on", "tracking", "events", "parcels")
                        if key in order},
        "after_sales": {
            "active_count": sum(item["status"] in ("submitted", "approved", "received", "inspection_hold", "replacement_shipped")
                                for item in applications),
            "completed_count": sum(item["status"] == "completed" for item in applications),
            "application_ids": [item["id"] for item in applications],
        },
        "invoice": {
            "can_request": can_request,
            "basis": "订单已有付款记录，可申请电子发票。" if can_request else "订单待付款，付款后可申请电子发票。",
            "policy_id": invoice["id"], "policy_version": invoice["version"],
        },
    }
