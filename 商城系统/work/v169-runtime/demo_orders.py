
"""Persistent demo purchases for the opt-in local storefront."""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import re
import sqlite3
import receipt_issues
from uuid import uuid4
from demo_exchange import events_by_claim, progress, replacement_reservations, return_progress, write_event


REQUEST = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
STORE_ORDER_ID = re.compile(r"MO-[A-F0-9]{14}")
TRACKING = re.compile(r"[A-Za-z0-9-]{4,32}")
SERVICE_PREFIX = {"return":"MR-", "exchange":"MX-"}
STEPS = (
    ("ship", "shipped_at", "shipped", "已发货", "发货"),
    ("out_for_delivery", "out_for_delivery_at", "out_for_delivery", "派送中", "派送"),
    ("receive", "received_at", "received", "已收货", "确认收货"),
)
DELIVERY = {
    "CUST001": (("north-home","住址","北区·楼下前台"),("north-office","办公地址","北区·办公楼服务台")),
    "CUST002": (("south-home","住址","南区·社区收货点"),("south-office","办公地址","南区·办公楼服务台")),
}
LOGISTICS_ACTIONS = {
    "pending": ("ship",),
    "shipped": ("out_for_delivery", "tracking"),
    "out_for_delivery": ("tracking",),
}


def destinations(owner):
    return [{"id": key, "label": label, "location": location} for key, label, location in DELIVERY.get(owner, ())]


def timestamp():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="microseconds")


class OrderError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class DemoOrders:
    def __init__(self, path, groups):
        self.path = path
        self.catalogue = {
            variant["id"]: {
                "sku": variant["id"], "name": group["name"], "attributes": variant["attributes"],
                "limit": variant["stock"], "category": group["category"],
                "source_url": group.get("source_url"),
                "unit_price_cents": variant["price_cents"],
                "pack_details": {name:values for name,values in variant.get("details",{}).items()
                                 if name in ("产品形态","每份罐数","单罐标示重量")},
            }
            for group in groups for variant in group["variants"]
        }
        with self.connect(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS demo_orders (
                 order_id TEXT PRIMARY KEY, owner TEXT NOT NULL, request_id TEXT NOT NULL,
                 created TEXT NOT NULL, cancelled INTEGER NOT NULL DEFAULT 0,
                 UNIQUE (owner, request_id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS demo_order_lines (
                 order_id TEXT NOT NULL REFERENCES demo_orders(order_id), sku TEXT NOT NULL,
                 quantity INTEGER NOT NULL CHECK(quantity > 0), name TEXT NOT NULL,
                 attributes TEXT NOT NULL, PRIMARY KEY (order_id, sku))""")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(demo_orders)")}
            for column in ("shipped_at", "out_for_delivery_at", "received_at", "cancelled_at", "delivery_snapshot",
                           "delivery_override", "delivery_updated_at"):
                if column not in columns:
                    db.execute(f"ALTER TABLE demo_orders ADD COLUMN {column} TEXT")
            line_columns = {row["name"] for row in db.execute("PRAGMA table_info(demo_order_lines)")}
            if "unit_price_cents" not in line_columns:
                db.execute("ALTER TABLE demo_order_lines ADD COLUMN unit_price_cents INTEGER CHECK(unit_price_cents >= 0)")
            db.execute("""CREATE TABLE IF NOT EXISTS demo_returns (
                 id TEXT PRIMARY KEY, order_id TEXT NOT NULL REFERENCES demo_orders(order_id),
                 request TEXT NOT NULL, sku TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0),
                 reason TEXT NOT NULL, created TEXT NOT NULL, withdrawn_at TEXT,
                 status TEXT NOT NULL CHECK(status IN ('submitted', 'withdrawn')),
                 FOREIGN KEY (order_id, sku) REFERENCES demo_order_lines(order_id, sku),
                 UNIQUE (order_id, request))""")

    @contextmanager
    def connect(self, write=False):
        try:
            with closing(sqlite3.connect(self.path, timeout=4)) as db, db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        except sqlite3.Error as exc:
            raise OrderError("订单服务暂不可用，请保留当前清单后重试。", 503) from exc

    @staticmethod
    def has_line_cancellations(db):
        return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='demo_line_cancellations'").fetchone() is not None

    @staticmethod
    def shipment_events(db, order_id):
        if not receipt_issues.table_exists(db, "demo_shipment_events"):
            return []
        return db.execute("""SELECT revision,action,carrier,tracking,at FROM demo_shipment_events
                             WHERE order_id=? ORDER BY revision""", (order_id,)).fetchall()

    @staticmethod
    def reserved(db):
        reserved = dict(db.execute("""SELECT sku, SUM(quantity)
                                   FROM demo_order_lines JOIN demo_orders USING(order_id)
                                   WHERE NOT cancelled GROUP BY sku"""))
        if DemoOrders.has_line_cancellations(db):
            for sku,count in db.execute("""SELECT sku,SUM(quantity) FROM demo_line_cancellations
                                           JOIN demo_orders USING(order_id) WHERE NOT cancelled GROUP BY sku"""):
                reserved[sku] -= count
        for sku,count in replacement_reservations(db):
            reserved[sku] = reserved.get(sku,0) + count
        return reserved

    def inventory(self):
        with self.connect() as db:
            return self.reserved(db)

    def validate(self, body, check_catalogue=True):
        if type(body) is not list or not 1 <= len(body) <= 20:
            raise OrderError("每次请选择 1 至 20 个商品规格。")
        wanted = {}
        for line in body:
            if type(line) is not dict or set(line) != {"sku", "quantity"}:
                raise OrderError("请提供商品规格和件数。")
            sku, qty = line["sku"], line["quantity"]
            if type(sku) is not str or sku in wanted:
                raise OrderError("清单包含重复或无效的商品规格。")
            if check_catalogue:
                item = self.catalogue.get(sku)
                if not item:
                    raise OrderError("清单包含无效的商品规格。")
                if item["category"] == "药品标签":
                    raise OrderError("药品标签样例仅供核对。")
            if type(qty) is not int or not 1 <= qty <= 100:
                raise OrderError("件数须为 1 至 100 的整数。")
            wanted[sku] = qty
        return wanted

    def current_lines(self, db, wanted):
        limits = self.reserved(db)
        lines = []
        for sku, count in wanted.items():
            item = self.catalogue[sku]
            remaining = max(0, item["limit"] - limits.get(sku, 0))
            line=dict(sku=sku, name=item["name"], attributes=item["attributes"],
                              unit_price_cents=item["unit_price_cents"], subtotal_cents=count * item["unit_price_cents"],
                              quantity=count, remaining=remaining, eligible=count <= remaining)
            if item["source_url"]:
                line["source_url"] = item["source_url"]
            self.add_pack_details(line)
            lines.append(line)
        return lines

    def quote(self, body, owner=None):
        wanted = self.validate(body)
        with self.connect() as db:
            lines = self.current_lines(db, wanted)
        quote = {"lines": lines, "eligible": all(line["eligible"] for line in lines),
                 "total_cents": sum(line["subtotal_cents"] for line in lines)}
        if owner is not None:
            quote["destinations"] = destinations(owner)
        return quote

    def add_pack_details(self,line):
        item=self.catalogue.get(line["sku"])
        if item and item["pack_details"] and item["attributes"]==line["attributes"]:
            line["details"]=item["pack_details"]

    def operator_line(self, db, order_id, sku, storefront):
        from json import loads

        row = db.execute("""SELECT name, attributes, quantity, unit_price_cents
                            FROM demo_order_lines WHERE order_id=? AND sku=?""", (order_id,sku)).fetchone()
        if row is None:
            return None
        record = dict(row)
        record["attributes"] = loads(record["attributes"])
        entry = storefront(sku, attributes=record["attributes"])
        price = record["unit_price_cents"]
        item = self.catalogue.get(sku)
        unit = "份" if entry and item["pack_details"] else "件"
        return dict(record, source="store", order_id=order_id, line_id=sku, sku=sku, unit=unit,
                    paid=price is not None, subtotal_cents=record["quantity"] * price if price is not None else None,
                    field_source="当前商城同规格资料", fields=entry["fields"] if entry else {}, catalogue=entry)

    def order(self,db, row):
        from json import loads
        items = db.execute("""SELECT sku, quantity, name, attributes, unit_price_cents,
                              unit_price_cents * quantity AS subtotal_cents FROM demo_order_lines
                              WHERE order_id=? ORDER BY rowid""", (row["order_id"],))
        lines = [{**dict(line), "attributes": loads(line["attributes"])} for line in items]
        cancellations = []
        removed = {}
        if self.has_line_cancellations(db):
            cancellations = [dict(entry) for entry in db.execute(
                "SELECT request,sku,quantity,created FROM demo_line_cancellations WHERE order_id=? ORDER BY rowid",(row["order_id"],))]
            for entry in cancellations:
                sku = entry["sku"]
                removed[sku] = removed.get(sku,0) + entry["quantity"]
        for line in lines:
            if line["sku"] in removed:
                line["placed_quantity"] = line["quantity"]
                line["quantity"] -= removed[line["sku"]]
                if line["unit_price_cents"] is not None:
                    line["subtotal_cents"] = line["quantity"] * line["unit_price_cents"]
            self.add_pack_details(line)
        totals = [line["subtotal_cents"] for line in lines if line["quantity"]]
        timeline = [{"label": "提交订单", "at": row["created"]}]
        shipment_events = self.shipment_events(db, row["order_id"])
        waybills = {event["action"]: event for event in shipment_events if event["action"] != "tracking"}
        dispatch = waybills.get("out_for_delivery")
        before_delivery, after_delivery = [], []
        for event in shipment_events:
            if event["action"] != "tracking":
                continue
            if dispatch is not None:
                before_dispatch = event["revision"] < dispatch["revision"]
            else:
                before_dispatch = not row["out_for_delivery_at"] or event["at"] <= row["out_for_delivery_at"]
            step = dict(label="更新运单", at=event["at"], carrier=event["carrier"],
                        tracking=event["tracking"], revision=event["revision"])
            (before_delivery if before_dispatch else after_delivery).append(step)
        stage, status = "pending", "待发货"
        for action, column, next_stage, next_status, label in STEPS:
            if action == "out_for_delivery":
                timeline.extend(before_delivery)
            if row[column]:
                stage, status = next_stage, next_status
                step = {"label": label, "at": row[column]}
                if event := waybills.get(action):
                    step.update(carrier=event["carrier"], tracking=event["tracking"])
                timeline.append(step)
            if action == "out_for_delivery":
                timeline.extend(after_delivery)
        if row["cancelled"]:
            stage, status = "cancelled", "已取消"
            timeline.append({"label": "取消订单", "at": row["cancelled_at"]})
        shipment = None
        if shipment_events:
            latest = shipment_events[-1]
            shipment = dict(carrier=latest["carrier"], tracking=latest["tracking"], managed=True,
                            updated_at=latest["at"], revision=latest["revision"])
        records = db.execute("""SELECT id, request, sku, quantity, reason, status, created, withdrawn_at
                                FROM demo_returns WHERE order_id=? ORDER BY rowid DESC""", (row["order_id"],))
        returns, exchanges = [], []
        service_events=events_by_claim(db,order_id=row["order_id"])
        prices = {line["sku"]: line["unit_price_cents"] for line in lines}
        for entry in records:
            events = service_events.get(entry["id"], ())
            if entry["id"].startswith(SERVICE_PREFIX["exchange"]):
                exchanges.append(progress(entry,events))
            else:
                returns.append(return_progress(entry,events,prices[entry["sku"]]))
        snapshot = row["delivery_override"] or row["delivery_snapshot"]
        delivery = loads(snapshot) if snapshot else None
        if delivery:
            delivery["label"] = delivery["label"].removeprefix("模拟")
        issues = receipt_issues.records(db, order_id=row["order_id"])
        return {"id": row["order_id"], "created": row["created"], "request": row["request_id"],
                "status": status, "stage": stage, "timeline": timeline,
                "returns": returns, "exchanges": exchanges, "issues": issues, "line_cancellations":cancellations,
                "delivery": delivery,
                "delivery_choices": destinations(row["owner"]) if stage == "pending" else [],
                "delivery_updated_at": row["delivery_updated_at"],
                "tracking": shipment["tracking"] if shipment else "DEMO-" + row["order_id"] if row["shipped_at"] else None,
                "lines": lines, "total_cents": sum(totals) if totals and None not in totals else None,
                **({"shipment":shipment} if shipment else {})}

    @staticmethod
    def check_quoted_prices(lines, quoted_prices):
        if quoted_prices is None:
            return
        prices = {line["sku"]: line["unit_price_cents"] for line in lines}
        if (type(quoted_prices) is not dict or prices.keys() != quoted_prices.keys()
                or any(type(cents) is not int or cents < 0 for cents in quoted_prices.values())):
            raise OrderError("请重新核对清单中各规格的价格。")
        if quoted_prices != prices:
            raise OrderError("价格已更新，请核对当前成交金额后再提交。", 409)

    def place(self, owner, request, body, destination_id=None, *, quoted_prices=None):
        from json import dumps, loads
        if type(request) is not str or not REQUEST.fullmatch(request):
            raise OrderError("下单请求无效，请重新核对清单。")
        with self.connect(write=True) as db:
            previous = db.execute("SELECT * FROM demo_orders WHERE owner=? AND request_id=?", (owner,request)).fetchone()
            if previous:
                order = self.order(db, previous)
                signature = {line["sku"]:line.get("placed_quantity",line["quantity"]) for line in order["lines"]}
                submitted = self.validate(body, check_catalogue=False)
                saved_site = loads(previous["delivery_snapshot"])["id"] if previous["delivery_snapshot"] else None
                if submitted != signature or destination_id != saved_site:
                    raise OrderError("该下单请求已用于另一份订单，请刷新核对。", 409)
                self.check_quoted_prices(order["lines"], quoted_prices)
                return order
            if db.execute("SELECT 1 FROM demo_orders WHERE request_id=? LIMIT 1", (request,)).fetchone():
                raise OrderError("这份结算已使用，请返回重新发起结算。", 409)
            delivery = None
            if destination_id is not None:
                delivery = next((site for site in destinations(owner) if site["id"] == destination_id),None)
                if delivery is None:
                    raise OrderError("请选择当前账号的收货点。")
            wanted = self.validate(body)
            lines = self.current_lines(db, wanted)
            if any(not line["eligible"] for line in lines):
                raise OrderError("库存已变化，请返回清单调整数量。", 409)
            self.check_quoted_prices(lines, quoted_prices)
            order_id = "MO-" + uuid4().hex[:14].upper()
            created = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
            db.execute("INSERT INTO demo_orders(order_id,owner,request_id,created,delivery_snapshot) VALUES (?,?,?,?,?)",
                       (order_id,owner,request,created,dumps(delivery,ensure_ascii=False) if delivery else None))
            db.executemany("""INSERT INTO demo_order_lines(order_id, sku, quantity, name, attributes, unit_price_cents)
                              VALUES (?,?,?,?,?,?)""",
                           [(order_id,line["sku"],line["quantity"],line["name"],
                             dumps(line["attributes"],ensure_ascii=False),line["unit_price_cents"]) for line in lines])
            row = db.execute("SELECT * FROM demo_orders WHERE order_id=?", (order_id,)).fetchone()
            return self.order(db, row)

    def list(self, owner):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM demo_orders WHERE owner=? ORDER BY rowid DESC", (owner,))
            return [self.order(db,row) for row in rows]

    @staticmethod
    def owned_row(db, owner, order_id):
        if type(order_id) is not str:
            raise OrderError("请提供订单编号。")
        row = db.execute("SELECT * FROM demo_orders WHERE order_id=? AND owner=?",
                         (order_id, owner)).fetchone()
        if row is None:
            raise OrderError("未找到该订单。", 404)
        return row

    def detail(self, owner, order_id):
        with self.connect() as db:
            return self.order(db, self.owned_row(db, owner, order_id))

    def operator_projection(self, db, row):
        order = self.order(db, row)
        return dict(order, owner=row["owner"], logistics_actions=LOGISTICS_ACTIONS.get(order["stage"], ()))

    def operator_logistics(self, order_id=None):
        with self.connect() as db:
            if order_id is not None:
                return self.operator_projection(db, self.operator_order_row(db, order_id))
            rows = db.execute("""SELECT * FROM demo_orders
                                 ORDER BY CASE WHEN cancelled=0 AND out_for_delivery_at IS NULL THEN 0 ELSE 1 END,
                                          rowid DESC""").fetchall()
            return [self.operator_projection(db, row) for row in rows]

    @staticmethod
    def operator_order_row(db, order_id):
        if not isinstance(order_id, str) or not STORE_ORDER_ID.fullmatch(order_id):
            raise OrderError("请选择有效的商城订单。")
        row = db.execute("SELECT * FROM demo_orders WHERE order_id=?", (order_id,)).fetchone()
        if row is None:
            raise OrderError("未找到该订单。", 404)
        return row

    def update_logistics(self, body):
        from json import dumps
        from store_waybills import waybill_uses

        required = {"order_id", "action", "expected_stage", "request_id"}
        optional = {"expected_revision", "expected_delivery_updated_at", "carrier", "tracking"}
        if type(body) is not dict or not required <= body.keys() or body.keys() - required - optional:
            raise OrderError("请核对本次物流登记内容。")
        action, expected, request = (body[name] for name in ("action", "expected_stage", "request_id"))
        revision = body.get("expected_revision")
        expects_delivery = "expected_delivery_updated_at" in body
        delivery_version = body.get("expected_delivery_updated_at")
        if (action not in ("ship", "out_for_delivery", "tracking")
                or type(expected) is not str or expected not in LOGISTICS_ACTIONS
                or type(request) is not str or not REQUEST.fullmatch(request)
                or "expected_revision" in body and (type(revision) is not int or revision < 0)):
            raise OrderError("物流操作、原状态或请求编号无效。")
        if expects_delivery and (action != "ship" or delivery_version is not None and type(delivery_version) is not str):
            raise OrderError("发货登记的收货点版本无效。")
        if action in ("ship", "tracking"):
            carrier, tracking = (body.get(name) for name in ("carrier", "tracking"))
            if type(carrier) is str and type(tracking) is str:
                carrier, tracking = carrier.strip(), tracking.strip()
            if (not isinstance(carrier, str) or not 1 <= len(carrier) <= 32 or not carrier.isprintable()
                    or not isinstance(tracking, str) or not TRACKING.fullmatch(tracking)):
                raise OrderError("请填写承运商和 4 至 32 位的运单号。")
            body = dict(body, carrier=carrier, tracking=tracking)
        elif {"carrier", "tracking"} & body.keys():
            raise OrderError("请用运单更新操作更改承运商或运单号。")
        order_id = body["order_id"]
        signature = dumps(body, sort_keys=True, ensure_ascii=False)
        with self.connect(write=True) as db:
            row = self.operator_order_row(db, order_id)
            current = self.operator_projection(db,row)
            latest = current.get("shipment", {})
            db.execute("""CREATE TABLE IF NOT EXISTS demo_shipment_events (
                          order_id TEXT NOT NULL REFERENCES demo_orders(order_id),
                          request_id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
                          action TEXT NOT NULL, carrier TEXT, tracking TEXT NOT NULL, at TEXT NOT NULL,
                          signature TEXT NOT NULL, PRIMARY KEY(order_id,revision), UNIQUE(order_id,request_id))""")
            retry = db.execute("SELECT signature FROM demo_shipment_events WHERE order_id=? AND request_id=?",
                               (order_id,request)).fetchone()
            if retry:
                if retry["signature"] != signature:
                    raise OrderError("该请求编号已用于另一条物流更新。", 409)
                return current
            current_revision = latest.get("revision", 0)
            if current["stage"] != expected or revision is not None and current_revision != revision:
                raise OrderError("订单物流已变化，请刷新后核对。", 409)
            if action not in current["logistics_actions"]:
                raise OrderError("当前阶段不能执行此物流操作。", 409)
            if expects_delivery and delivery_version != current["delivery_updated_at"]:
                raise OrderError("收货点已更新，本次发货未登记。请核对当前收货点并重新填写运单。", 409)
            if action in ("ship", "tracking") and waybill_uses(db, carrier, tracking) - {("outbound", order_id)}:
                raise OrderError("同一承运商的运单已用于另一包裹，请核对并填写本包裹的运单。", 409)
            when = timestamp()
            if action == "ship":
                db.execute("UPDATE demo_orders SET shipped_at=? WHERE order_id=?", (when,order_id))
            elif action == "out_for_delivery":
                db.execute("UPDATE demo_orders SET out_for_delivery_at=? WHERE order_id=?", (when,order_id))
                carrier, tracking = latest.get("carrier"), current["tracking"]
            db.execute("""INSERT INTO demo_shipment_events(order_id,request_id,revision,action,carrier,tracking,at,signature)
                          VALUES(?,?,?,?,?,?,?,?)""",
                       (order_id,request,current_revision+1,action,carrier,tracking,when,signature))
            return self.operator_projection(db,self.operator_order_row(db,order_id))

    def consultation_line(self, owner, order_id, sku, *, received_only=False):
        order = self.detail(owner, order_id)
        if received_only and order["stage"] != "received":
            raise OrderError("确认收货后可以咨询本订单商品。", 409)
        line = next((line for line in order["lines"] if line["sku"] == sku and line["quantity"] > 0), None)
        if line is None:
            raise OrderError("未找到本订单中的有效商品规格。", 404)
        return order, line

    def change_delivery(self, owner, order_id, destination_id, previous_destination_id):
        from json import dumps, loads
        with self.connect(write=True) as db:
            row = self.owned_row(db, owner, order_id)
            if row["cancelled"] or row["shipped_at"]:
                raise OrderError("收货点只能在待发货时修改。", 409)
            delivery = next((site for site in destinations(owner) if site["id"] == destination_id), None)
            if delivery is None:
                raise OrderError("请选择当前账号的收货点。")
            saved = row["delivery_override"] or row["delivery_snapshot"]
            current = loads(saved)["id"] if saved else None
            if destination_id == current:
                return self.order(db, row)
            if previous_destination_id != current:
                raise OrderError("收货点已在其他页面更改，请重新读取订单后核对。", 409)
            db.execute("UPDATE demo_orders SET delivery_override=?, delivery_updated_at=? WHERE order_id=? AND owner=?",
                       (dumps(delivery, ensure_ascii=False), timestamp(), order_id, owner))
            return self.order(db, self.owned_row(db, owner, order_id))

    def advance(self, owner, order_id, action):
        with self.connect(write=True) as db:
            row = self.owned_row(db, owner, order_id)
            if row["cancelled"]:
                raise OrderError("该订单已取消。", 409)
            if action in ("ship", "out_for_delivery"):
                raise OrderError("发货和派送由商家更新，可在订单详情查看进度。", 409)
            if action != "receive":
                raise OrderError("配送操作无效。")
            if row["received_at"]:
                return self.order(db, row)
            if not row["out_for_delivery_at"]:
                raise OrderError("订单尚未开始派送，收到商品后再确认收货。", 409)
            db.execute("UPDATE demo_orders SET received_at=? WHERE order_id=? AND owner=?",
                       (timestamp(), order_id, owner))
            return self.order(db, self.owned_row(db, owner, order_id))

    def cancel(self, owner, order_id):
        with self.connect(write=True) as db:
            row = self.owned_row(db, owner, order_id)
            if row["shipped_at"]:
                raise OrderError("订单已发货，无法取消。", 409)
            if not row["cancelled"]:
                db.execute("UPDATE demo_orders SET cancelled=1, cancelled_at=? WHERE order_id=? AND owner=?",
                           (timestamp(), order_id, owner))
                row = self.owned_row(db, owner, order_id)
            return self.order(db, row)

    def cancel_line(self, owner, order_id, request, sku, quantity, expected):
        if (not isinstance(request,str) or not REQUEST.fullmatch(request) or not isinstance(sku,str)
                or type(quantity) is not int or type(expected) is not int or not 1 <= quantity <= expected <= 100):
            raise OrderError("请选择商品并核对取消数量。")
        with self.connect(write=True) as db:
            row = self.owned_row(db,owner,order_id)
            db.execute("""CREATE TABLE IF NOT EXISTS demo_line_cancellations (
                order_id TEXT NOT NULL, request TEXT NOT NULL, sku TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity>0), expected INTEGER NOT NULL, created TEXT NOT NULL,
                PRIMARY KEY(order_id,request), FOREIGN KEY(order_id,sku) REFERENCES demo_order_lines(order_id,sku))""")
            previous = db.execute("SELECT sku,quantity,expected FROM demo_line_cancellations WHERE order_id=? AND request=?",
                                  (order_id,request)).fetchone()
            order = self.order(db,row)
            if previous:
                if tuple(previous)!=(sku,quantity,expected):
                    raise OrderError("取消请求编号已用于其他操作。",409)
                return order
            if order["stage"]!="pending":
                raise OrderError("订单状态已更新。只有待发货订单可以取消部分商品。",409)
            line = next((item for item in order["lines"] if item["sku"]==sku),None)
            if not line or line["quantity"]!=expected:
                raise OrderError("商品数量已更新，请重新核对。",409)
            if sum(item["quantity"] for item in order["lines"])==quantity:
                raise OrderError("此次选择包含订单中的全部商品。需要取消整单时，请使用订单列表的取消整单入口。",409)
            db.execute("INSERT INTO demo_line_cancellations VALUES(?,?,?,?,?,?)",(order_id,request,sku,quantity,expected,timestamp()))
            return self.order(db,row)

    def request_return(self, owner, order_id, request, sku, quantity, reason):
        return self.request_returns(owner, order_id, request, [
            {"sku":sku,"quantity":quantity,"reason":reason}
        ])

    def request_exchange(self, owner, order_id, request, sku, quantity, reason):
        return self.request_returns(owner, order_id, request, [
            {"sku":sku,"quantity":quantity,"reason":reason}
        ], kind="exchange")

    def report_issue(self, owner, order_id, request, sku, issue, summary):
        if not isinstance(request, str) or not REQUEST.fullmatch(request):
            raise OrderError("收货问题请求编号无效。")
        if not isinstance(sku, str) or issue not in ("shortage", "damage", "wrong_item"):
            raise OrderError("请选择订单中的商品和具体收货问题。")
        if not isinstance(summary, str) or not 1 <= len(summary.strip()) <= 200:
            raise OrderError("请用 1 至 200 字描述实际收到的情况。")
        summary = summary.strip()
        with self.connect(write=True) as db:
            row = self.owned_row(db, owner, order_id)
            order = self.order(db, row)
            previous = next((entry for entry in order["issues"] if entry["request"] == request), None)
            if previous:
                if (previous["sku"], previous["issue"], previous["summary"]) != (sku, issue, summary):
                    raise OrderError("该请求编号已用于另一项收货问题。", 409)
                return order
            if order["stage"] != "received":
                raise OrderError("确认收货后可以登记商品问题。", 409)
            if not any(line["sku"] == sku and line["quantity"] > 0 for line in order["lines"]):
                raise OrderError("请选择本订单中实际收货的商品规格。")
            db.execute("""CREATE TABLE IF NOT EXISTS demo_order_issues (
                id TEXT PRIMARY KEY, order_id TEXT NOT NULL, request TEXT NOT NULL, sku TEXT NOT NULL,
                issue TEXT NOT NULL CHECK(issue IN ('shortage','damage','wrong_item')), summary TEXT NOT NULL,
                created TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'submitted',
                FOREIGN KEY(order_id,sku) REFERENCES demo_order_lines(order_id,sku), UNIQUE(order_id,request))""")
            db.execute("INSERT INTO demo_order_issues (id,order_id,request,sku,issue,summary,created) VALUES(?,?,?,?,?,?,?)",
                       ("MI-" + uuid4().hex[:14].upper(), order_id, request, sku, issue, summary, timestamp()))
            return self.order(db, row)

    def request_returns(self, owner, order_id, request, lines, *, kind="return"):
        prefix = SERVICE_PREFIX[kind]
        label = "换货" if kind == "exchange" else "退货"
        if type(request) is not str or not REQUEST.fullmatch(request):
            raise OrderError("退货请求编号无效。")
        if type(lines) is not list or not 1 <= len(lines) <= 20:
            raise OrderError("每次请选择 1 至 20 个订单商品规格。")
        entries = {}
        for line in lines:
            if type(line) is not dict or set(line) != {"sku","quantity","reason"}:
                raise OrderError("请提供退货规格、数量和原因。")
            sku, quantity, reason = line["sku"], line["quantity"], line["reason"]
            if type(sku) is not str or sku in entries or type(quantity) is not int or quantity < 1:
                raise OrderError("退货清单中的规格须各不相同，数量须为正整数。")
            if type(reason) is not str or not 1 <= len(reason.strip()) <= 200:
                raise OrderError("每项须填写 1 至 200 字的退货原因。")
            entries[sku] = quantity, reason.strip()
        # Retain the original key for one line. Per-line keys keep existing individual withdrawals.
        expected = {
            request if len(entries) == 1 else f"{request}:{index:02d}": (sku,*entries[sku])
            for index,sku in enumerate(sorted(entries))
        }
        with self.connect(write=True) as db:
            row = self.owned_row(db, owner, order_id)
            if not row["received_at"] or row["cancelled"]:
                raise OrderError(f"确认收货后才能申请{label}。", 409)
            order = self.order(db,row)
            records = order["returns"] + order["exchanges"]
            previous = [item for item in records
                        if item["request"] == request or item["request"].startswith(request + ":")]
            if previous:
                actual = {item["request"]: (item["sku"],item["quantity"],item["reason"]) for item in previous}
                if actual != expected or any(not item["id"].startswith(prefix) for item in previous):
                    raise OrderError("该请求编号已用于另一份售后申请。", 409)
                return order
            purchased = {line["sku"]:line for line in order["lines"]}
            active = {}
            for item in records:
                count=item.get("reserved_quantity",item["quantity"] if item["status"]=="submitted" else 0)
                active[item["sku"]] = active.get(item["sku"],0) + count
            for sku,(quantity,_) in entries.items():
                line = purchased.get(sku)
                if not line or quantity > line["quantity"]:
                    raise OrderError(f"请选择已购买的规格，{label}数量须在购买数量以内。")
                remaining = line["quantity"] - active.get(sku,0)
                if quantity > remaining:
                    raise OrderError(f"{line['name']}的剩余可申请数量为 {remaining}，请重新核对。", 409)
            created = timestamp()
            db.executemany("""INSERT INTO demo_returns
                              (id, order_id, request, sku, quantity, reason, status, created)
                              VALUES (?,?,?,?,?,?,'submitted',?)""",
                           [(prefix+uuid4().hex.upper(),order_id,key,sku,quantity,reason,created)
                            for key,(sku,quantity,reason) in expected.items()])
            return self.order(db, row)

    def withdraw_return(self, owner, order_id, return_id):
        with self.connect(write=True) as db:
            row = self.owned_row(db, owner, order_id)
            if type(return_id) is not str:
                raise OrderError("请提供退货申请编号。")
            entry = db.execute("SELECT * FROM demo_returns WHERE id=? AND order_id=?",
                               (return_id, order_id)).fetchone()
            if not entry:
                raise OrderError("未找到该退货申请。", 404)
            if entry["status"] == "submitted":
                events = events_by_claim(db,claim_id=return_id).get(return_id,())
                if events:
                    record = progress(entry,events)
                    if (not return_id.startswith(SERVICE_PREFIX["return"]) or record["status"] != "approved" or
                            record.get("return_handoff") or record["received_quantity"]):
                        raise OrderError("本次申请已更新，请查看最新进度。",409)
                    write_event(db, return_id, str(uuid4()), "withdraw", record["revision"], "withdrawn", 0,
                                '{"note":"顾客在交回商品前撤回申请。"}')
                db.execute("""UPDATE demo_returns SET status='withdrawn', withdrawn_at=?
                              WHERE id=? AND order_id=?""", (timestamp(), return_id, order_id))
            return self.order(db, row)
