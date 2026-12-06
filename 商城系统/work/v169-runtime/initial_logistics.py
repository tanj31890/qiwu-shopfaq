"""Persist demo delivery actions separately from the immutable initial order catalogue."""

import json
import re

from commerce_errors import CommerceError
from commerce_fulfillment import delivered
from demo_orders import OrderError, REQUEST, TRACKING, timestamp
from store_waybills import waybill_uses


STARTED = "out_for_delivery"
RECEIVED = "received"
ORDER_UNIT = "order"
EVENT_LABELS = {STARTED: "派送中", "tracking": "更新运单", "receive": "顾客确认收货"}


class InitialLogistics:
    def __init__(self, catalogue, storage):
        self.catalogue = catalogue
        self.storage = storage
        self.seed_tracking = {}
        for owner in catalogue.customer_ids:
            for summary in catalogue.list_orders(owner):
                order = catalogue.get_order(owner, summary["id"])
                sources = [(parcel["id"], parcel["tracking"]) for parcel in order.get("parcels", [])]
                if not sources and order.get("tracking"):
                    sources = [(ORDER_UNIT, order["tracking"])]
                for parcel_id, tracking in sources:
                    self.seed_tracking.setdefault(tracking.casefold(), set()).add((order["id"], parcel_id))

    def __getattr__(self, name):
        return getattr(self.catalogue, name)

    def get_order(self, owner, order_id, as_of=None):
        order = self.catalogue.get_order(owner, order_id, as_of)
        if (as_of is None or as_of == self.shop.as_of) and self.seed_units(order):
            with self.storage.connect() as db:
                return self.project(db, order)
        return order

    def list_orders(self, owner):
        orders = self.catalogue.list_orders(owner)
        updates = [order for order in orders if self.seed_units(order)]
        if updates:
            with self.storage.connect() as db:
                for summary in updates:
                    order = self.project(db, self.catalogue.get_order(owner, summary["id"]))
                    for field in ("status", "tracking", "signed_on", "events"):
                        summary[field] = order[field]
        return orders

    @staticmethod
    def seed_units(order):
        if (not order["paid"] or order["signed_on"] or not order.get("tracking")
                or order["status"] not in {"已发货", "运输中", "派送中"}):
            return ()
        if "parcels" in order:
            parcels = [parcel for parcel in order["parcels"] if parcel["direction"] == "outbound"]
            return [dict(id=parcel["id"], scope="parcel", ordinal=parcel["ordinal"], items=parcel["items"],
                         stage=RECEIVED if delivered(parcel) else STARTED if parcel["status"] == "派送中" else "shipped",
                         tracking=parcel["tracking"], carrier=parcel.get("carrier"), revision=0, events=[])
                    for parcel in parcels]
        return [dict(id=ORDER_UNIT, scope="order", ordinal=1, items=[], stage="shipped", tracking=order["tracking"],
                     carrier=None, revision=0, events=[])]

    @staticmethod
    def rows(db, order_id):
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE name='initial_delivery_events' AND type='table'").fetchone()
        if not exists:
            return []
        return db.execute("SELECT * FROM initial_delivery_events WHERE order_id=? ORDER BY rowid", (order_id,)).fetchall()

    def project(self, db, order):
        units = {unit["id"]: unit for unit in self.seed_units(order)}
        if not units:
            return order
        parcels = {parcel["id"]: parcel for parcel in order.get("parcels", [])}
        rows = self.rows(db, order["id"])
        for row in rows:
            unit = units[row["parcel_id"]]
            action = row["action"]
            event = dict(revision=row["revision"], action=action, at=row["at"], recorded_at=row["recorded_at"],
                         actor="customer" if action == "receive" else "operator",
                         carrier=row["carrier"], tracking=row["tracking"])
            if action == "receive":
                event["request_id"] = row["request_id"]
                unit["stage"] = RECEIVED
            elif action == STARTED:
                unit["stage"] = STARTED
            unit.update(carrier=row["carrier"], tracking=row["tracking"], revision=row["revision"])
            unit["events"].append(event)
            parcel = parcels.get(unit["id"])
            if parcel is not None:
                if action == "tracking":
                    parcel.update(carrier=row["carrier"], tracking=row["tracking"])
                else:
                    parcel["status"] = EVENT_LABELS[action]
                    parcel["events"].append(dict(date=row["at"], status=EVENT_LABELS[action], actor=event["actor"],
                                                 recorded_at=row["recorded_at"]))
            elif action == "tracking":
                order["tracking"] = row["tracking"]
                order["carrier"] = row["carrier"]
        for unit in units.values():
            stage = unit["stage"]
            unit["logistics_actions"] = [STARTED, "tracking"] if stage == "shipped" else ["tracking"] if stage == STARTED else []
            unit["can_confirm"] = stage == STARTED
        order["shipment_units"] = list(units.values())
        if rows and all(unit["stage"] == RECEIVED for unit in units.values()):
            order.update(signed_on=self.shop.as_of, status="已签收")
            order["events"].append(dict(date=self.shop.as_of, status="已签收"))
        elif rows and any(unit["stage"] == STARTED for unit in units.values()):
            order["status"] = "派送中"
        return order

    def source(self, owner, order_id):
        if owner is not None:
            return self.catalogue.get_order(owner, order_id)
        for account in self.customer_ids:
            try:
                return self.catalogue.get_order(account, order_id)
            except CommerceError as exc:
                if exc.status != 404:
                    raise
        raise OrderError("未找到该订单。", 404)

    def update(self, body, *, owner=None):
        if type(body) is not dict:
            raise OrderError("请选择订单和要办理的配送记录。")
        action = body.get("action")
        expected = {"order_id", "parcel_id", "action", "expected_revision", "request_id"}
        if owner is None:
            expected.add("expected_stage")
        if action == "tracking":
            expected.update(("carrier", "tracking"))
        if set(body) != expected or action not in (("tracking", STARTED) if owner is None else ("receive",)):
            raise OrderError("请核对本次配送记录和操作。")
        order_id, parcel_id, revision, request = (body[key] for key in
                                                   ("order_id", "parcel_id", "expected_revision", "request_id"))
        if (not isinstance(order_id, str) or not re.fullmatch(r"CO-[0-9]+", order_id)
                or not isinstance(parcel_id, str) or type(revision) is not int or revision < 0
                or not isinstance(request, str) or not REQUEST.fullmatch(request)):
            raise OrderError("请选择有效的订单、配送记录和版本。")
        carrier = tracking = None
        if action == "tracking":
            carrier, tracking = body["carrier"], body["tracking"]
            if not isinstance(carrier, str) or not isinstance(tracking, str):
                raise OrderError("请填写承运商和运单号。")
            carrier, tracking = carrier.strip(), tracking.strip()
            if not 1 <= len(carrier) <= 32 or not carrier.isprintable() or not TRACKING.fullmatch(tracking):
                raise OrderError("请填写承运商和 4 至 32 位的运单号。")
            body = dict(body, carrier=carrier, tracking=tracking)
        with self.storage.connect(write=True) as db:
            raw = self.source(owner, order_id)
            unit = next((unit for unit in self.project(db, raw).get("shipment_units", [])
                         if unit["id"] == parcel_id), None)
            if unit is None:
                raise OrderError("未找到可办理的原发配送记录。", 404)
            signature = json.dumps(body, ensure_ascii=False, sort_keys=True)
            db.execute("""CREATE TABLE IF NOT EXISTS initial_delivery_events (
                          order_id TEXT NOT NULL, parcel_id TEXT NOT NULL, revision INTEGER NOT NULL,
                          action TEXT NOT NULL, carrier TEXT, tracking TEXT NOT NULL,
                          at TEXT NOT NULL, recorded_at TEXT NOT NULL, request_id TEXT NOT NULL, signature TEXT NOT NULL,
                          PRIMARY KEY(order_id,parcel_id,revision), UNIQUE(order_id,request_id))""")
            replay = db.execute("SELECT signature FROM initial_delivery_events WHERE order_id=? AND request_id=?",
                                (order_id, request)).fetchone()
            if replay:
                if replay["signature"] != signature:
                    raise OrderError("该请求编号已用于另一项配送操作。", 409)
                return
            if revision != unit["revision"] or (owner is None and body["expected_stage"] != unit["stage"]):
                raise OrderError("配送记录已更新，请重新核对。", 409)
            if action not in unit["logistics_actions"] and not (action == "receive" and unit["can_confirm"]):
                raise OrderError("当前阶段不能执行此配送操作。", 409)
            if action == "tracking":
                known = waybill_uses(db, carrier, tracking) - {("initial", f"{order_id}/{parcel_id}")}
                reserved = self.seed_tracking.get(tracking.casefold(), set()) - {(order_id, parcel_id)}
                if known or reserved:
                    raise OrderError("同一承运商的运单已用于另一包裹，请核对本次运单。", 409)
            else:
                carrier, tracking = unit["carrier"], unit["tracking"]
            db.execute("INSERT INTO initial_delivery_events VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (order_id, parcel_id, revision+1, action, carrier, tracking,
                        self.shop.as_of, timestamp(), request, signature))
