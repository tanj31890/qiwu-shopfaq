"""Read-only product and private order snapshots for the simulated shop."""

from collections import Counter
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import re
import unicodedata

from commerce_errors import CommerceError
from market_purchases import load as load_market_purchases
from commerce_fulfillment import parcel_snapshot, validate_parcels


DEMO_PATH = Path(__file__).resolve().parent / "data" / "commerce-demo.json"


def _norm(text):
    return unicodedata.normalize("NFKC", text).strip().casefold()


def _input_text(value, name, max_length=120):
    if not isinstance(value, str) or len(value) > max_length:
        raise CommerceError(400, "invalid_parameter", f"{name} 应为不超过 {max_length} 个字符的文本。")
    return _norm(value)


def _number(value, name, low, high):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,10}", value):
        value = int(value)
    if type(value) is not int or not low <= value <= high:
        raise CommerceError(400, "invalid_parameter", f"{name} 应为 {low} 到 {high} 的整数。")
    return value


def _optional_bool(value):
    if value is None or type(value) is bool:
        return value
    if isinstance(value, str) and _norm(value) in ("true", "false"):
        return _norm(value) == "true"
    raise CommerceError(400, "invalid_parameter", "available 应为 true 或 false。")


def _lookup_key(value):
    return value.strip().upper() if isinstance(value, str) else ""


def _protocol_key(value):
    # The inventory uses the canonical display names in its profiles.
    key = _norm(value).replace(" ", "").replace("-", "")
    return {"pd": "usbpd", "displayportalternatemode": "dpaltmode",
            "displayportaltmode": "dpaltmode", "usb3.2gen1": "usb5gbps"}.get(key, key)


def _port_key(value):
    key = _norm(value).replace(" ", "").replace("-", "")
    return {"typec": "usbc", "usbtypec": "usbc", "typea": "usba",
            "usbtypea": "usba", "3.5毫米": "3.5mm"}.get(key, key)


def _check_order(row, products, snapshot_day):
    lines = row["lines"]
    if not lines or len({line["line_id"] for line in lines}) != len(lines):
        raise ValueError(f"Missing or duplicate line IDs in {row['id']}")
    if type(row["paid"]) is not bool:
        raise ValueError(f"Invalid payment flag in {row['id']}")
    for line in lines:
        if (line["product_id"] not in products or not line["line_id"] or
                type(line["quantity"]) is not int or line["quantity"] <= 0 or
                type(line["paid_unit_cents"]) is not int or line["paid_unit_cents"] < 0 or
                (not row["paid"] and line["paid_unit_cents"] != 0)):
            raise ValueError(f"Invalid purchase line in {row['id']}")
    events = row["events"]
    days = [date.fromisoformat(event["date"]) for event in events]
    if (not days or days != sorted(days) or days[-1] > snapshot_day or days[0] != date.fromisoformat(row["ordered_on"])
            or events[-1]["status"] != row["status"]):
        raise ValueError(f"Inconsistent order timeline in {row['id']}")
    paid_on = date.fromisoformat(row["paid_on"]) if row["paid_on"] is not None else None
    if bool(paid_on) != row["paid"] or (paid_on and not days[0] <= paid_on <= snapshot_day):
        raise ValueError(f"Inconsistent payment date in {row['id']}")
    signed_dates = [event["date"] for event in events if event["status"] == "已签收"]
    if signed_dates != ([row["signed_on"]] if row["signed_on"] else []):
        raise ValueError(f"Inconsistent signature date in {row['id']}")


class CommerceCatalog:
    def __init__(self, shop, path=DEMO_PATH):
        self.shop = self.public_shop = shop
        raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        purchased_profiles = {}
        if Path(path).resolve() == DEMO_PATH:
            self.shop, purchased_profiles, purchases = load_market_purchases(shop)
            raw["orders"].extend(purchases)
        self._products = {}
        for extra in raw["products"]:
            sku = extra["id"]
            if sku in self._products or sku not in shop.products:
                raise ValueError(f"Invalid product profile {sku}")
            if type(extra["stock"]) is not int or extra["stock"] < 0 or type(extra["on_sale"]) is not bool:
                raise ValueError(f"Invalid inventory for {sku}")
            product = deepcopy(shop.products[sku])
            product.update(extra)
            product["available"] = product["on_sale"] and product["stock"] > 0
            self._products[sku] = product

        self._products.update(purchased_profiles)

        self.customer_ids = tuple(raw["customers"])
        if any(not isinstance(cid, str) or not cid for cid in self.customer_ids) or len(set(self.customer_ids)) != len(self.customer_ids):
            raise ValueError("Invalid customer IDs in demo snapshot")
        self._orders = {customer: {} for customer in self.customer_ids}
        self._payment_dates = {}
        self._parcels = {}
        parcel_ids, tracking_numbers = set(), set()
        snapshot_day = date.fromisoformat(shop.as_of)
        for row in raw["orders"]:
            order_id = row["id"]
            owner = row.pop("customer_id")
            if (owner not in self._orders or order_id in self._payment_dates or
                    not re.fullmatch(r"CO-[0-9]+", order_id) or order_id in shop.orders):
                raise ValueError(f"Invalid private order {order_id}")
            _check_order(row, self._products, snapshot_day)
            if "parcels" in row:
                validate_parcels(row, snapshot_day, parcel_ids, tracking_numbers)
                self._parcels[owner, order_id] = row.pop("parcels")
            self._payment_dates[order_id] = row.pop("paid_on")
            row["paid_cents"] = sum(line["quantity"] * line["paid_unit_cents"] for line in row["lines"])
            row["product_id"] = row["lines"][0]["product_id"]
            row["invoice_eligible"] = row["paid"]
            self._orders[owner][order_id] = row

    def get_order(self, customer_id, order_id, as_of=None):
        if as_of is not None:
            try:
                if not isinstance(as_of, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", as_of):
                    raise ValueError
                if date.fromisoformat(as_of) > date.fromisoformat(self.shop.as_of):
                    raise ValueError
            except ValueError:
                raise CommerceError(400, "invalid_as_of", f"请使用不晚于 {self.shop.as_of} 的北京时间日期 YYYY-MM-DD。") from None
        order = self._orders.get(customer_id, {}).get(_lookup_key(order_id))
        if order is None or (as_of is not None and as_of < order["ordered_on"]):
            raise CommerceError(404, "order_not_found", "未找到该订单。")
        view = deepcopy(order)
        parcels = self._parcels.get((customer_id, view["id"]))
        if parcels is not None:
            view["parcels"] = parcel_snapshot(parcels, as_of or self.shop.as_of)
        if as_of is None:
            return view

        view["as_of"] = as_of
        events = [event for event in view["events"] if event["date"] <= as_of]
        view["events"] = events
        view["status"] = events[-1]["status"]
        view["tracking"] = next((e["tracking"] for e in reversed(events) if "tracking" in e), None)
        view["signed_on"] = next((e["date"] for e in events if e["status"] == "已签收"), None)
        paid_on = self._payment_dates[view["id"]]
        if paid_on is None or paid_on > as_of:
            view.update(paid=False, paid_cents=0, invoice_eligible=False)
            for line in view["lines"]:
                line["paid_unit_cents"] = 0
        return view

    def list_orders(self, customer_id):
        orders = self._orders.get(customer_id, {}).values()
        return deepcopy(sorted(orders, key=lambda order: (order["ordered_on"], order["id"]), reverse=True))

    def get_product(self, product_id):
        product = self._products.get(_lookup_key(product_id))
        if product is None:
            raise CommerceError(404, "product_not_found", "未找到该商品。")
        return deepcopy(product)

    def search(self, query="", category=None, available=None, max_price_cents=None, limit=12, offset=0):
        terms = _input_text(query, "query").split()
        category = None if category is None else _input_text(category, "category", 40)
        available = _optional_bool(available)
        if max_price_cents is not None:
            max_price_cents = _number(max_price_cents, "max_price_cents", 0, 2147483647)
        limit = _number(limit, "limit", 1, 50)
        offset = _number(offset, "offset", 0, 10000)
        matches = []
        for product in self._products.values():
            if product.get("purchase"):
                continue
            if ((category and category != _norm(product["category"])) or
                    (available is not None and available != product["available"]) or
                    (max_price_cents is not None and product["price_cents"] > max_price_cents)):
                continue
            text = " ".join([product["id"], product["name"], product["category"], product["connector"],
                             *product["aliases"], *product.get("short_aliases", []), *product["features"],
                             *product["attributes"].values(), *product["protocols"]["supported"]])
            haystack = _norm(text)
            if all(term in haystack for term in terms):
                matches.append(product)
        matches.sort(key=lambda product: product["id"])
        facets = {
            "categories": dict(Counter(p["category"] for p in matches)),
            "connectors": dict(Counter(p["connector"] for p in matches)),
            "available_count": sum(p["available"] for p in matches),
        }
        return {"items": deepcopy(matches[offset:offset + limit]), "total": len(matches),
                "limit": limit, "offset": offset, "facets": facets}

    def compatibility(self, payload):
        if not isinstance(payload, dict):
            raise CommerceError(400, "invalid_parameter", "兼容性查询应为一个对象。")
        allowed = {"product_id", "device_connector", "protocol", "device_protocols"}
        if set(payload) - allowed:
            raise CommerceError(400, "invalid_parameter", "兼容性查询含有未知字段。")
        product_id = _input_text(payload.get("product_id"), "product_id", 32)
        product = self.get_product(product_id)
        if product.get("purchase"):
            return {"product_id": product["id"], "verdict": "unknown", "reason": "此成交档案未提供设备接口依据。"}
        connector = _input_text(payload.get("device_connector", ""), "device_connector", 40)
        protocol = _input_text(payload.get("protocol", ""), "protocol", 60)
        device_protocols = payload.get("device_protocols")
        if device_protocols is not None:
            if not isinstance(device_protocols, list) or len(device_protocols) > 20:
                raise CommerceError(400, "invalid_parameter", "device_protocols 应为不超过 20 项的协议列表。")
            device_protocols = {_protocol_key(_input_text(name, "device_protocols", 60)) for name in device_protocols}
        match = _port_key(connector) == _port_key(product["connector"]) if connector else None
        key = _protocol_key(protocol)
        profile = product["protocols"]
        if match is False:
            verdict, reason = "incompatible", "设备接口与商品指定接口不同，无法直接连接。"
        elif key and key in {_protocol_key(p) for p in profile["unsupported"]}:
            verdict, reason = "incompatible", "商品规格明确不支持该协议。"
        elif match is None:
            verdict, reason = "unknown", "还需设备接口才能确认直接连接。"
        elif not key:
            verdict, reason = "unknown", "接口形状相符，请指明所需协议或功能。"
        elif key not in {_protocol_key(p) for p in profile["supported"]}:
            verdict, reason = "unknown", "商品资料未确认所需协议。"
        elif device_protocols is None or key not in device_protocols:
            verdict, reason = "unknown", "商品支持该协议，还需设备端对该协议的支持记录。"
        else:
            verdict, reason = "compatible", "指定接口相符，商品和设备均已声明支持该协议。"
        return {"product_id": product["id"], "connector": product["connector"],
                "connector_match": match, "protocol": payload.get("protocol"),
                "verdict": verdict, "reason": reason, "port_role": product["attributes"]["接口用途"],
                "protocols": profile}
