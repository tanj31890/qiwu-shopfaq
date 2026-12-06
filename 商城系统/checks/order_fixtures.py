"""Prepare orders through the merchant and buyer APIs on a disposable store."""

from os import environ
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

def shipment_update(order_id, action):
    return {
        "order_id": order_id,
        "action": action,
        "expected_stage": {"ship": "pending", "out_for_delivery": "shipped"}[action],
        "request_id": str(uuid4()),
        **({"carrier": "测试快递", "tracking": f"TEST-{order_id}"} if action == "ship" else {}),
    }


def fixture_post(origin, path, payload, headers):
    import requests

    response = requests.post(origin + path, json=payload, headers=headers, timeout=30, allow_redirects=False)
    assert response.status_code == 200, (path, response.status_code, response.text)
    return response.json()["order"]


def operator_shipment(origin, order_id, action, key=None):
    target = urlsplit(origin)
    if (target.scheme != "http" or target.hostname not in ("127.0.0.1", "localhost", "::1")
            or not target.port or target.port in (8761, 8768) or target.username or target.password
            or target.path or target.query or target.fragment):
        raise ValueError("Order fixtures require a disposable local store started with --operator-ui.")
    if key is None:
        path = environ.get("SHOPFAQ_TEST_OPERATOR_KEY_FILE")
        if not path:
            raise ValueError("Set SHOPFAQ_TEST_OPERATOR_KEY_FILE to the isolated store's operator key file.")
        key = Path(path).read_text(encoding="ascii").strip()
    return fixture_post(origin, "/api/operator/store-logistics", shipment_update(order_id, action),
                        {"X-ShopFAQ-Operator": key})


def dispatch_order(origin, order_id, key=None):
    operator_shipment(origin, order_id, "ship", key)
    return operator_shipment(origin, order_id, "out_for_delivery", key)


def receive_order(origin, order_id, buyer, key=None):
    dispatch_order(origin, order_id, key)
    headers = {"Authorization": "Bearer " + buyer} if isinstance(buyer, str) else buyer
    return fixture_post(origin, "/api/store/demo-orders/advance", {"order_id": order_id, "action": "receive"}, headers)


def receive_local_order(orders, owner, order_id):
    for action in ("ship", "out_for_delivery"):
        orders.update_logistics(shipment_update(order_id, action))
    return orders.advance(owner, order_id, "receive")
