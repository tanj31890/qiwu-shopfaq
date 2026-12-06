"""Private, local after-sales requests. Authoritative order prices are in integer cents."""

import json
import re
import sqlite3
import uuid
from collections import Counter
from contextlib import closing, contextmanager
from datetime import date, timedelta
from functools import cached_property
from pathlib import Path

from commerce_errors import CommerceError
from commerce_fulfillment import external_service_units, signed_lots
from support import now


STATES = ("submitted", "approved", "received", "inspection_hold", "replacement_shipped", "completed", "rejected", "cancelled")
OPERATOR_ACTIONS = ("approve", "reject", "receive", "finalize_receipt", "close_unshipped",
                    "flag_dispute", "clear_dispute", "reconcile_custody", "dispatch_replacement",
                    "confirm_replacement_delivery", "correct_replacement_tracking", "void_unshipped_replacement", "complete")
STEPS = {
    "approve": (("submitted",), "approved"),
    "reject": (("submitted", "inspection_hold"), "rejected"),
    "cancel": (("submitted", "approved"), "cancelled"),
    "record_handoff": (("approved",), "approved"),
    "receive": (("approved",), "received"),
    "finalize_receipt": (("approved",), "received"),
    "close_unshipped": (("approved",), "cancelled"),
    "flag_dispute": (("received",), "inspection_hold"),
    "clear_dispute": (("inspection_hold",), "received"),
    "reconcile_custody": (("rejected",), "rejected"),
    "dispatch_replacement": (("received",), "replacement_shipped"),
    "confirm_replacement_delivery": (("replacement_shipped",), "completed"),
    "correct_replacement_tracking": (("replacement_shipped",), "replacement_shipped"),
    "void_unshipped_replacement": (("replacement_shipped",), "received"),
    "complete": (("received",), "completed"),
}
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS as_claims (
        id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, request_id TEXT NOT NULL,
        request_body TEXT NOT NULL, order_id TEXT NOT NULL, line_id TEXT NOT NULL,
        quantity INTEGER NOT NULL CHECK(quantity>0), refund_cents INTEGER NOT NULL CHECK(refund_cents>=0),
        snapshot TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN
            ('submitted','approved','received','completed','rejected','cancelled')),
        revision INTEGER NOT NULL, quality_verified INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, UNIQUE(customer_id,request_id)
    )""",
    "CREATE INDEX IF NOT EXISTS as_order_lines ON as_claims(customer_id,order_id,line_id)",
    """CREATE TABLE IF NOT EXISTS as_events (
        claim_id TEXT NOT NULL REFERENCES as_claims(id), revision INTEGER NOT NULL,
        actor TEXT NOT NULL, action TEXT NOT NULL, from_status TEXT, to_status TEXT NOT NULL,
        note TEXT NOT NULL, at TEXT NOT NULL, request_id TEXT, request_body TEXT,
        PRIMARY KEY(claim_id,revision), UNIQUE(claim_id,actor,request_id)
    )""",
    """CREATE TABLE IF NOT EXISTS as_ledger (
        claim_id TEXT PRIMARY KEY REFERENCES as_claims(id), kind TEXT NOT NULL,
        quantity INTEGER NOT NULL, amount_cents INTEGER NOT NULL CHECK(amount_cents>=0), at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS as_replacement_shipments (
        claim_id TEXT PRIMARY KEY REFERENCES as_claims(id), carrier TEXT NOT NULL,
        tracking TEXT NOT NULL COLLATE NOCASE UNIQUE, quantity INTEGER NOT NULL CHECK(quantity>0),
        dispatched_at TEXT NOT NULL, delivered_at TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS as_replacement_history (
        claim_id TEXT NOT NULL REFERENCES as_claims(id), revision INTEGER NOT NULL,
        carrier TEXT NOT NULL, tracking TEXT COLLATE NOCASE NOT NULL,
        quantity INTEGER NOT NULL, dispatched_at TEXT NOT NULL,
        PRIMARY KEY(claim_id,revision)
    )""",
    "CREATE INDEX IF NOT EXISTS as_replacement_history_tracking ON as_replacement_history(tracking)",
    """CREATE VIEW IF NOT EXISTS as_replacement_waybills AS
       SELECT claim_id,tracking FROM as_replacement_shipments
       UNION ALL SELECT claim_id,tracking FROM as_replacement_history""",
)


def bad(message):
    raise CommerceError(400, "invalid_request", message)


def missing():
    raise CommerceError(404, "not_found", "找不到对应记录。")


def validate_keys(payload, allowed):
    if not isinstance(payload, dict) or payload.keys() - allowed:
        bad("请求字段无效。")


def short_text(value, label):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 1000 or any(
        0xD800 <= ord(ch) <= 0xDFFF or ord(ch) < 32 and ch not in "\n\r\t" for ch in value
    ):
        bad(f"{label}须为 1 至 1000 字的文本。")
    return value.strip()


def positive_int(value, label):
    if type(value) is not int or not 1 <= value < 2**63:
        bad(f"{label}须为正整数。")
    return value


def key_of(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9._:-]{1,80}", value):
        bad("请求编号无效。")
    return value


def pack(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def courier_fields(payload):
    carrier, tracking = payload.get('carrier'), payload.get('tracking')
    if not isinstance(carrier, str) or not re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9 .-]{1,32}', carrier.strip()):
        bad('请填写承运商名称。')
    if not isinstance(tracking, str) or not re.fullmatch(r'[A-Za-z0-9-]{4,32}', tracking.strip()):
        bad('运单参考号须为 4 至 32 位字母、数字或连字符。')
    return dict(carrier=carrier.strip(), tracking=tracking.strip())


def application(payload, create):
    allowed = {"order_id", "line_id", "opened", "kind", "quantity", "reason", "request_id"}
    validate_keys(payload, allowed)
    for field in ("order_id", "line_id"):
        if not isinstance(payload.get(field), str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,80}", payload[field]):
            bad("订单或商品行编号无效。")
    if payload.get("kind") not in ("return", "exchange"):
        bad("售后类型须为 return 或 exchange。")
    if type(payload.get("opened")) is not bool:
        bad("请说明商品是否已拆封。")
    clean = {key: payload[key] for key in ("order_id", "line_id", "kind", "opened")}
    clean["order_id"] = clean["order_id"].upper()
    clean["quantity"] = positive_int(payload.get("quantity"), "申请数量")
    if create or "reason" in payload:
        clean["reason"] = short_text(payload.get("reason"), "申请原因")
    if create or "request_id" in payload:
        key_of(payload.get("request_id"))
    return clean


def take_lots(lots, quantity, start=None, end=None):
    """Reserve from the most recent eligible delivery dates, in stable order."""
    selected = []
    for day in sorted(lots, reverse=True):
        if quantity <= 0:
            break
        if (start and day < start) or (end and day > end):
            continue
        count = min(lots[day], quantity)
        if count:
            selected.append({'signed_on': day, 'quantity': count})
            lots[day] -= count
            quantity -= count
    return selected, quantity


def parcel_quote(lots, claims, today, days, quantity):
    remaining = Counter()
    for day, count in lots:
        if day <= today:
            remaining[day] += count
    debt = 0
    for row in claims:
        snapshot = json.loads(row['snapshot'])
        if 'parcel_allocations' in snapshot:
            reserved = row['quantity']
            for entry in snapshot['parcel_allocations']:
                day, count = entry['signed_on'], min(entry['quantity'], reserved)
                used = min(remaining[day], count)
                remaining[day] -= used
                debt += count - used
                reserved -= count
                if not reserved:
                    break
        else:
            # Old snapshots recorded business day and policy but no allocation.
            # Rebuild only from deliveries that existed when that request was made.
            filed = snapshot['as_of']
            window = (snapshot.get('policy') or {}).get('fields', {}).get('days')
            start = ((date.fromisoformat(filed) - timedelta(days=window)).isoformat()
                     if type(window) is int else None)
            _, shortfall = take_lots(remaining, row['quantity'], start, filed)
            debt += shortfall

    if debt:
        # Warehouse imports can remove a previously reserved original. Keep any
        # unmatched reservation conservative until those records reconcile.
        take_lots(remaining, debt)
    earliest = (date.fromisoformat(today)-timedelta(days=days)).isoformat() if days is not None else None
    future_deadlines = [day for day in remaining if earliest is None or earliest <= day <= today]
    available = sum(remaining[day] for day in future_deadlines)
    proposed, _ = take_lots(remaining, quantity, earliest, today)
    basis = proposed[-1]['signed_on'] if proposed else max(remaining, default=None)
    deadline = ((date.fromisoformat(basis)+timedelta(days=days)).isoformat() if basis and days is not None else None)
    return available, proposed, deadline


class AfterSales:
    def __init__(self, path, catalog):
        self.path = Path(path).resolve()
        self.catalog = catalog
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction(write=True) as db:
            for ddl in SCHEMA:
                db.execute(ddl)
            # Keep existing status CHECK, claims, idempotency keys and FK history.
            # An inspection hold is a received parcel whose settlement is paused.
            columns = {r["name"] for r in db.execute("PRAGMA table_info(as_claims)")}
            if "inspection_hold" not in columns:
                db.execute("""ALTER TABLE as_claims ADD COLUMN inspection_hold INTEGER NOT NULL DEFAULT 0
                              CHECK(inspection_hold=0 OR (inspection_hold=1 AND status='received'))""")
            if "received_quantity" not in columns:
                db.execute("""ALTER TABLE as_claims ADD COLUMN received_quantity INTEGER NOT NULL DEFAULT 0
                              CHECK(received_quantity BETWEEN 0 AND quantity)""")
                db.execute("""UPDATE as_claims SET received_quantity=quantity
                              WHERE status IN ('received','completed') OR EXISTS (
                                SELECT 1 FROM as_events WHERE claim_id=as_claims.id AND action='receive')""")
            if "held_quantity" not in columns:
                db.execute("""ALTER TABLE as_claims ADD COLUMN held_quantity INTEGER NOT NULL DEFAULT 0
                              CHECK(held_quantity BETWEEN 0 AND received_quantity AND
                                    (status='rejected' OR held_quantity=0))""")
                # Older rejections recorded receipt without recording what happened to the goods.
                db.execute("UPDATE as_claims SET held_quantity=received_quantity WHERE status='rejected'")

    @contextmanager
    def _transaction(self, write=False, *, ticket_database=None):
        try:
            with closing(sqlite3.connect(self.path.as_uri() + '?mode=rwc', uri=True, timeout=2.0)) as db:
                db.row_factory = sqlite3.Row
                db.execute("PRAGMA foreign_keys=ON")
                attached = ticket_database is not None and ticket_database != self.path
                if attached:
                    db.execute('ATTACH DATABASE ? AS review_tickets', (ticket_database.as_uri() + '?mode=rw',))
                    db.execute('PRAGMA main.synchronous=FULL')
                    db.execute('PRAGMA review_tickets.synchronous=FULL')
                with db:
                    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                    if attached and any(db.execute(f'PRAGMA {name}.journal_mode').fetchone()[0] not in ('delete', 'truncate', 'persist')
                                        for name in ('main', 'review_tickets')):
                        raise CommerceError(503, 'joint_commit_unavailable', '当前数据库日志配置无法安全地同时写入工单和账本。')
                    yield db
        except sqlite3.OperationalError as error:
            if "locked" in str(error).lower() or "busy" in str(error).lower():
                raise CommerceError(503, "store_busy", "售后数据库正忙，请稍后重试。") from error
            raise

    def _quote(self, db, customer_id, data):
        try:
            order = self.catalog.get_order(customer_id, data["order_id"])
        except CommerceError as error:
            if error.status == 404:
                missing()
            raise
        line = next((row for row in order["lines"] if row["line_id"] == data["line_id"]), None)
        if line is None:
            missing()
        reservations = db.execute("""SELECT c.line_id,c.snapshot,
            CASE WHEN c.status='completed' THEN COALESCE(l.quantity,c.quantity)
                 WHEN c.status='rejected' THEN c.held_quantity ELSE c.quantity END AS quantity,
            CASE WHEN c.status='completed' THEN COALESCE(l.amount_cents,c.refund_cents)
                 WHEN c.status='rejected' THEN (c.refund_cents / c.quantity) * c.held_quantity
                 ELSE c.refund_cents END AS cents
            FROM as_claims c LEFT JOIN as_ledger l ON l.claim_id=c.id
            WHERE c.customer_id=? AND c.order_id=? AND c.status!='cancelled'
              AND (c.status!='rejected' OR c.held_quantity>0)
            ORDER BY c.created_at,c.rowid""", (customer_id, order['id'])).fetchall()
        committed = Counter()
        for row in reservations:
            committed[row['line_id']] += row['quantity']
        # A legacy rejected return may already have overlapping later claims.
        available = max(0, line["quantity"] - committed[line['line_id']])
        remaining_cents = max(0, order["paid_cents"] - sum(row['cents'] for row in reservations))
        signed_on = order["signed_on"] if order["status"] == "已签收" else None
        lots = None
        if "parcels" in order:
            lots = signed_lots(order, line["line_id"])
            signed_on = lots[0][0] if lots else None
            available = max(0, sum(count for _, count in lots) - committed[line['line_id']])
            # Imported service units and locally reserved exchanges cannot also fund a refund.
            remaining_cents = min(remaining_cents, sum(
                max(0, item["quantity"] - external_service_units(order, item["line_id"]) - committed[item["line_id"]])
                * item["paid_unit_cents"] for item in order["lines"]))
        refund = data["quantity"] * line["paid_unit_cents"] if data["kind"] == "return" else 0
        shop = self.catalog.shop
        as_of = shop.as_of
        active = [p for p in shop.active_policies(as_of).values() if p["topic"] == data["kind"]]
        specific = [p for p in active if line["product_id"] in p.get("sku_ids", [])]
        matches = specific or [p for p in active if not p.get("sku_ids")]
        purchase = line.get('purchase') or {}
        manual_review = purchase.get('service_policy') == 'food'
        policy = matches[0] if len(matches) == 1 and not manual_review else None
        issues = {}
        deadline = None
        allocations = []
        if manual_review:
            issues['manual_review_required'] = '本模拟食品订单需人工核对商品和包装状态。请在同一商品行提交工单。'
            if lots:
                claims = (row for row in reservations if row['line_id'] == line['line_id'])
                available, allocations, _ = parcel_quote(lots, claims, as_of, None, data['quantity'])
        if not order["paid"]:
            issues["unpaid"] = "订单尚未付款。"
        if not signed_on or signed_on > as_of:
            issues["unsigned"] = "截至业务日期尚无有效签收记录。"
        if policy is None and not manual_review:
            issues["policy_unavailable"] = "没有可唯一确定的有效售后条款。"
        elif policy is not None:
            if "unsigned" not in issues:
                window = timedelta(days=policy["fields"]["days"])
                deadline = (date.fromisoformat(signed_on) + window).isoformat()
                if lots:
                    claims = (row for row in reservations if row['line_id'] == line['line_id'])
                    available, allocations, deadline = parcel_quote(lots, claims, as_of,
                                                                    policy['fields']['days'], data['quantity'])
                if as_of > deadline:
                    issues["outside_window"] = "已超过本次售后申请的截止日。"
            if policy["fields"]["requires_unopened"] and data["opened"]:
                issues["opened"] = "该条款要求商品保持未拆封。"
        if data["quantity"] > available:
            issues["quantity_exceeded"] = "申请件数超过该商品行剩余可申请件数。"
        if refund > remaining_cents:
            issues["refund_exceeded"] = "申请金额超过订单剩余可退实付金额。"
        return dict(data, order_id=order["id"], product_id=line["product_id"], order_paid_cents=order["paid_cents"],
                    paid_unit_cents=line["paid_unit_cents"], paid=order["paid"], order_status=order["status"],
                    signed_on=signed_on, available_quantity=available, available_refund_cents=remaining_cents,
                    requested_refund_cents=refund, refund_cents=0 if issues else refund, as_of=as_of,
                    deadline=deadline, policy=policy, eligible=not issues, requires_quality_verification=data["kind"] == "exchange",
                    **({'parcel_allocations': allocations} if lots else {}),
                    **({'purchase': purchase} if purchase else {}),
                    reason_codes=list(issues), reasons=list(issues.values()))

    def quote(self, customer_id, payload):
        data = application(payload, create=False)
        with self._transaction() as db:
            return self._quote(db, customer_id, data)

    @staticmethod
    def _row(db, claim_id, customer_id):
        # None is used exclusively by the separate operator entry point.
        if not isinstance(claim_id, str) or not re.fullmatch(r"[a-f0-9]{32}", claim_id):
            missing()
        row = db.execute("SELECT * FROM as_claims WHERE id=?", (claim_id,)).fetchone()
        if row is None or customer_id is not None and row["customer_id"] != customer_id:
            missing()
        return row

    @staticmethod
    def _last_handoff(db, claim_id):
        return db.execute("""SELECT request_body,at FROM as_events WHERE claim_id=? AND action='record_handoff'
                             ORDER BY revision DESC LIMIT 1""", (claim_id,)).fetchone()

    @staticmethod
    def _shipment(db, claim_id):
        return db.execute("""SELECT carrier,tracking,quantity,dispatched_at,delivered_at
                             FROM as_replacement_shipments WHERE claim_id=?""", (claim_id,)).fetchone()

    @staticmethod
    def _record(db, row, detailed=True):
        record = json.loads(row["snapshot"])
        record.update({k: row[k] for k in ("id", "customer_id", "status", "revision", "created_at", "updated_at",
                                           "received_quantity", "held_quantity")})
        if row["inspection_hold"]:
            record["status"] = "inspection_hold"
        if record["kind"] == "exchange":
            shipment = AfterSales._shipment(db, row["id"])
            if shipment:
                record["replacement_shipment"] = dict(shipment)
                if shipment["delivered_at"] is None:
                    record["status"] = "replacement_shipped"
            elif record["status"] == "completed":
                record["legacy_exchange_unverified"] = True
        record["quality_verified"] = bool(row["quality_verified"])
        last = AfterSales._last_handoff(db, row["id"]) if detailed or record["status"] == "approved" else None
        if last:
            payload = json.loads(last["request_body"])
            record["return_handoff"] = {key:payload[key] for key in ("mode","carrier","tracking") if key in payload}
            record["return_handoff"]["recorded_at"] = last["at"]
        if detailed:
            timeline = []
            for event in db.execute("""SELECT e.revision,actor,action,from_status,to_status,note,at,request_body,e.request_id,
                                              h.carrier AS previous_carrier,h.tracking AS previous_tracking
                                       FROM as_events e LEFT JOIN as_replacement_history h USING(claim_id,revision)
                                       WHERE e.claim_id=? ORDER BY e.revision""", (row["id"],)):
                step = dict(event)
                body = step.pop('request_body')
                request_id = step.pop('request_id')
                if step['action'] == 'record_handoff' and step['actor'] == 'customer' and request_id:
                    step['request_id'] = request_id
                if step['previous_tracking'] is None:
                    del step['previous_tracking'], step['previous_carrier']
                if step['action'] == 'correct_replacement_tracking':
                    corrected = json.loads(body)
                    step.update(carrier=corrected['carrier'], tracking=corrected['tracking'])
                if step['action'] == 'receive' and body:
                    count = json.loads(body).get('quantity_received')
                    if count is not None:
                        step['quantity_received'] = count
                if step['action'] == 'reconcile_custody':
                    resolution = json.loads(body)
                    step.update(custody_outcome=resolution['custody_outcome'],
                                quantity_reconciled=resolution['quantity_reconciled'])
                timeline.append(step)
            record['timeline'] = timeline
            record["ledger"] = [dict(e) for e in db.execute(
                "SELECT 'local_demo' AS mode,kind,quantity,amount_cents,at FROM as_ledger WHERE claim_id=?", (row["id"],))]
            record['customer_can_cancel'] = (record['status'] in STEPS['cancel'][0] and last is None
                                              and not record['received_quantity'])
        return record

    def create(self, customer_id, payload):
        data = application(payload, create=True)
        body, key = pack(data), payload["request_id"]
        with self._transaction(write=True) as db:
            prior = db.execute("SELECT * FROM as_claims WHERE customer_id=? AND request_id=?",
                               (customer_id, key)).fetchone()
            if prior:
                if prior["request_body"] != body:
                    raise CommerceError(409, "idempotency_conflict", "该请求编号已用于不同申请。")
                return self._record(db, prior), False
            quote = self._quote(db, customer_id, data)
            if not quote["eligible"]:
                raise CommerceError(409, quote["reason_codes"][0], "".join(quote["reasons"]))
            claim_id = self._write_claim(db, customer_id, key, body, quote)
            return self._record(db, self._row(db, claim_id, customer_id)), True

    @staticmethod
    def _write_claim(db, customer_id, key, body, quote, *, manual_review=None):
        snapshot = {k: v for k, v in quote.items() if k not in
                    ("eligible", "available_quantity", "available_refund_cents", "reason_codes", "reasons")}
        status, actor, action = 'submitted', 'customer', 'create'
        if manual_review:
            snapshot['manual_review'] = manual_review
            status, actor, action = 'completed', 'operator', 'manual_refund_without_return'
        claim_id, at = uuid.uuid4().hex, now()
        db.execute("""INSERT INTO as_claims
            (id,customer_id,request_id,request_body,order_id,line_id,quantity,refund_cents,snapshot,
             status,revision,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,1,?,?)""",
                   (claim_id, customer_id, key, body, quote["order_id"], quote["line_id"], quote["quantity"],
                    quote["refund_cents"], pack(snapshot), status, at, at))
        db.execute("""INSERT INTO as_events(claim_id,revision,actor,action,from_status,to_status,note,at)
                      VALUES (?,1,?,?,NULL,?,?,?)""", (claim_id, actor, action, status, quote["reason"], at))
        if manual_review:
            db.execute("INSERT INTO as_ledger(claim_id,kind,quantity,amount_cents,at) VALUES (?,'refund',?,?,?)",
                       (claim_id, quote['quantity'], quote['refund_cents'], at))
        return claim_id

    def list(self, customer_id):
        with self._transaction() as db:
            rows = db.execute("SELECT * FROM as_claims WHERE customer_id=? ORDER BY created_at DESC,id", (customer_id,))
            return [self._record(db, row, False) for row in rows]

    def recover(self, customer_id, request_id):
        if not customer_id:
            missing()
        key_of(request_id)
        with self._transaction() as db:
            row = db.execute("SELECT * FROM as_claims WHERE customer_id=? AND request_id=?",
                             (customer_id, request_id)).fetchone()
            return self._record(db, row) if row else None

    def for_order(self, customer_id, order_id, *, include_requests=False):
        order = self.catalog.get_order(customer_id, order_id)
        with self._transaction() as db:
            rows = db.execute("""SELECT * FROM as_claims WHERE customer_id=? AND order_id=?
                                 ORDER BY created_at DESC,id""", (customer_id, order["id"]))
            records = [dict(self._record(db, row), request_id=row["request_id"]) if include_requests else self._record(db, row)
                       for row in rows]
            return records

    def detail(self, customer_id, claim_id):
        if not customer_id:
            missing()
        with self._transaction() as db:
            return self._record(db, self._row(db, claim_id, customer_id))

    def operator_list(self, status=None):
        if status is not None and status not in (*STATES, 'custody_pending'):
            bad("售后状态筛选值无效。")
        with self._transaction() as db:
            rows = db.execute("""SELECT c.* FROM as_claims c LEFT JOIN as_replacement_shipments s ON c.id=s.claim_id
                                 WHERE ? IS NULL OR (?='custody_pending' AND held_quantity>0) OR
                                 CASE WHEN s.claim_id IS NOT NULL AND s.delivered_at IS NULL THEN 'replacement_shipped'
                                      WHEN inspection_hold=1 THEN 'inspection_hold' ELSE status END = ?
                                 ORDER BY created_at DESC,id""", (status, status, status))
            return [self._record(db, row, False) for row in rows]

    def operator_detail(self, claim_id):
        with self._transaction() as db:
            claim = self._record(db, self._row(db, claim_id, None))
        allowed = [action for action in OPERATOR_ACTIONS if claim['status'] in STEPS[action][0]]
        if claim['status'] == 'received':
            allowed.remove('complete' if claim['kind'] == 'exchange' else 'dispatch_replacement')
        if 'reconcile_custody' in allowed and not claim['held_quantity']:
            allowed.remove('reconcile_custody')
        if not claim['received_quantity'] and 'finalize_receipt' in allowed:
            allowed.remove('finalize_receipt')
        if 'close_unshipped' in allowed and (claim['received_quantity'] or 'return_handoff' not in claim):
            allowed.remove('close_unshipped')
        claim['allowed_actions'] = allowed
        return claim

    def cancel(self, customer_id, claim_id, payload):
        if not customer_id:
            missing()
        validate_keys(payload, {"expected_revision", "request_id", "note"})
        return self._change(customer_id, claim_id, dict(payload, action="cancel"))

    def record_handoff(self, customer_id, claim_id, payload):
        if not customer_id:
            missing()
        validate_keys(payload, {'mode','carrier','tracking','expected_revision','request_id'})
        mode = payload.get('mode')
        expected = positive_int(payload.get('expected_revision'), '预期版本')
        request = key_of(payload.get('request_id'))
        body = dict(action='record_handoff', expected_revision=expected, request_id=request, mode=mode)
        if mode == 'courier':
            body.update(courier_fields(payload))
        elif mode != 'dropoff' or {'carrier','tracking'} & payload.keys():
            bad('请选择快递交寄或线下交回。')
        body['note'] = '顾客登记了交寄信息，待仓库核对实收。'
        return self._change(customer_id,claim_id,body)

    def transition(self, claim_id, payload):
        validate_keys(payload, {"action", "expected_revision", "request_id", "note", "quality_verified",
                                "return_not_handed_off", "quantity_received", "remaining_not_returning",
                                "custody_outcome", "quantity_reconciled", "carrier", "tracking", "delivery_confirmed",
                                "previous_tracking", "same_parcel_verified", "not_dispatched_verified"})
        action = payload.get("action")
        if action not in OPERATOR_ACTIONS:
            bad("值班操作无效。")
        if action in ('dispatch_replacement', 'correct_replacement_tracking'):
            key_of(payload.get('request_id'))
            payload = dict(payload, **courier_fields(payload))
        elif {'carrier', 'tracking'} & payload.keys():
            bad("换发承运商和单号只适用于登记或更正换发。")
        recovery_fields = {'previous_tracking', 'same_parcel_verified', 'not_dispatched_verified'}
        if action in ('correct_replacement_tracking', 'void_unshipped_replacement'):
            key_of(payload.get('request_id'))
            proof = 'same_parcel_verified' if action == 'correct_replacement_tracking' else 'not_dispatched_verified'
            if recovery_fields & payload.keys() != {'previous_tracking', proof} or payload.get(proof) is not True:
                bad("请核实本次换发运单处理所需凭据，并填写原单号和核对说明。")
            previous = payload['previous_tracking']
            if not isinstance(previous, str) or not re.fullmatch(r'[A-Za-z0-9-]{4,32}', previous.strip()):
                bad("请核对原换发运单号。")
            payload = dict(payload, previous_tracking=previous.strip())
        elif recovery_fields & payload.keys():
            bad("运单纠错凭据只适用于更正单号或核实未交寄。")
        if action == 'confirm_replacement_delivery':
            key_of(payload.get('request_id'))
            if payload.get('delivery_confirmed') is not True:
                bad("请先核对换发件签收凭据并填写核对说明。")
        elif 'delivery_confirmed' in payload:
            bad("签收核对只适用于已登记寄出的换发件。")
        if action == "close_unshipped":
            if payload.get("return_not_handed_off") is not True:
                raise CommerceError(400, "handoff_verification_required", "请核实商品未交寄、未交回，且仓库未收货。")
            key_of(payload.get("request_id"))
        elif "return_not_handed_off" in payload:
            bad("退回核实只适用于关闭未退回的申请。")
        if "quantity_received" in payload:
            if action != "receive":
                bad("收货数量只适用于确认仓库收货。")
            positive_int(payload['quantity_received'], '本次收货数量')
        if action == "finalize_receipt":
            if payload.get('remaining_not_returning') is not True:
                raise CommerceError(400, 'remaining_verification_required', '请核实其余商品不会在本申请中退回。')
            key_of(payload.get('request_id'))
        elif 'remaining_not_returning' in payload:
            bad("剩余件数核实只适用于结束分批收货。")
        if action == 'reconcile_custody':
            key_of(payload.get('request_id'))
            if payload.get('custody_outcome') not in ('returned_to_customer', 'not_ordered_item'):
                bad("请核实顾客已收回原商品，或实际收到的并非该商品。")
            positive_int(payload.get('quantity_reconciled'), '本次已核实件数')
        elif {'custody_outcome', 'quantity_reconciled'} & payload.keys():
            bad("保管核实只适用于已拒绝且存在实收的申请。")
        return self._change(None, claim_id, payload)

    def _change(self, customer_id, claim_id, payload):
        actor = "operator" if customer_id is None else "customer"
        action = payload["action"]
        expected = positive_int(payload.get("expected_revision"), "预期版本")
        note = (short_text(payload.get("note"), "操作说明") if actor == "operator" or "note" in payload
                else "顾客撤销售后申请。")
        key = key_of(payload["request_id"]) if "request_id" in payload else None
        if "quality_verified" in payload and (action != "approve" or type(payload["quality_verified"]) is not bool):
            bad("质量核实只能由值班人员在审批换货申请时记录为布尔值。")
        body = pack(dict(payload, note=note)) if key or action == 'receive' else None
        with self._transaction(write=True) as db:
            row = self._row(db, claim_id, customer_id)
            if key:
                prior = db.execute("SELECT request_body FROM as_events WHERE claim_id=? AND actor=? AND request_id=?",
                                   (claim_id, actor, key)).fetchone()
                if prior:
                    if prior[0] != body:
                        raise CommerceError(409, "idempotency_conflict", "该请求编号已用于不同操作。")
                    return self._record(db, row)
            if row["revision"] != expected:
                raise CommerceError(409, "revision_conflict", "申请已更新，请刷新后核对。")
            allowed, after = STEPS[action]
            before = "inspection_hold" if row["inspection_hold"] else row["status"]
            shipment = self._shipment(db, claim_id)
            if shipment and shipment['delivered_at'] is None:
                before = 'replacement_shipped'
            if before not in allowed:
                raise CommerceError(409, "invalid_transition", "当前状态不支持该操作。")
            if action == 'record_handoff' and payload['mode'] == 'courier':
                # A buyer may check conflicts with their own parcels only.
                conflict = db.execute("""SELECT 1 FROM as_replacement_waybills s JOIN as_claims c ON c.id=s.claim_id
                                         WHERE c.customer_id=? AND s.tracking=?""",
                                      (customer_id, payload['tracking'])).fetchone()
                if conflict:
                    raise CommerceError(409, 'tracking_in_use', '此单号已用于您的换发件，请核对退回单号。')
            received = row['received_quantity']
            held = received if action == 'reject' else row['held_quantity']
            if action == 'reconcile_custody':
                if payload['quantity_reconciled'] > held:
                    raise CommerceError(409, 'custody_limit', '本次件数超过仍待核对的原商品件数。')
                held -= payload['quantity_reconciled']
            if action == 'receive':
                last = self._last_handoff(db, claim_id)
                if last:
                    tracking = json.loads(last['request_body']).get('tracking')
                    if db.execute('SELECT 1 FROM as_replacement_waybills WHERE tracking=?', (tracking,)).fetchone():
                        raise CommerceError(409, 'tracking_in_use', '退件登记与换发运单冲突，请核对并更正退回单号。')
                remaining = row['quantity'] - received
                count = payload.get('quantity_received', 1 if remaining == 1 else None)
                if count is None:
                    raise CommerceError(400, 'receipt_quantity_required', '请填写本次实际收到的件数。')
                if count > remaining:
                    raise CommerceError(409, 'receipt_quantity_exceeded', '本次实收件数超过剩余待收件数。')
                received += count
                if received < row['quantity']:
                    after = 'approved'
            if action == 'finalize_receipt' and not 0 < received < row['quantity']:
                raise CommerceError(409, 'no_partial_receipt', '只有已登记部分实收的申请可以结束分批收货。')
            if before == "approved" and action in ("cancel", "close_unshipped"):
                if received:
                    raise CommerceError(409, 'return_already_received', '已登记部分实收，请继续收货或确认剩余件数。')
                registered = self._last_handoff(db, claim_id) is not None
                if action == "cancel" and registered:
                    raise CommerceError(409, "return_already_handed_off", "已登记退回交接，请联系值班人员核对。")
                if action == "close_unshipped" and not registered:
                    raise CommerceError(409, "no_handoff_to_review", "本申请没有需要核对的交接登记。")
            snapshot = json.loads(row["snapshot"])
            exchange = snapshot["kind"] == "exchange"
            if exchange and action == 'complete':
                raise CommerceError(409, 'replacement_delivery_required', '请登记换发并核对新件签收后结案。')
            if not exchange and action == 'dispatch_replacement':
                raise CommerceError(409, 'not_an_exchange', '只有质量换货申请可登记换发。')
            if "quality_verified" in payload and not exchange:
                bad("该申请不是质量换货申请。")
            if action == "approve" and exchange and payload.get("quality_verified") is not True:
                raise CommerceError(409, "verification_required", "批准换货前须核实质量问题并填写说明。")
            verified = row["quality_verified"] or payload.get("quality_verified", False)
            revision, at = expected + 1, now()
            if action == 'dispatch_replacement':
                self._dispatch(db, row, payload, at)
            if action in ('correct_replacement_tracking', 'void_unshipped_replacement'):
                self._revise_shipment(db, claim_id, shipment, payload, revision)
            if action == 'confirm_replacement_delivery':
                db.execute('UPDATE as_replacement_shipments SET delivered_at=? WHERE claim_id=?', (at, claim_id))
            hold = after == "inspection_hold"
            db.execute("""UPDATE as_claims SET status=?,inspection_hold=?,revision=?,updated_at=?,quality_verified=?,
                          received_quantity=?,held_quantity=? WHERE id=?""",
                       ("received" if hold or after == 'replacement_shipped' else after, hold,
                        revision, at, verified, received, held, claim_id))
            db.execute("""INSERT INTO as_events
                (claim_id,revision,actor,action,from_status,to_status,note,at,request_id,request_body)
                VALUES (?,?,?,?,?,?,?,?,?,?)""", (claim_id, revision, actor, action, before, after, note, at, key, body))
            if after == "completed":
                if not received:
                    raise CommerceError(409, 'receipt_missing', '需要先确认实际收货件数。')
                cents = 0 if exchange else received * snapshot['paid_unit_cents']
                db.execute("INSERT INTO as_ledger(claim_id,kind,quantity,amount_cents,at) VALUES (?,?,?,?,?)",
                           (claim_id, "exchange" if exchange else "refund", received, cents, at))
            return self._record(db, self._row(db, claim_id, customer_id))

    @cached_property
    def _imported_tracking(self):
        # The catalogue is an immutable snapshot for the lifetime of this service.
        known = set()
        for owner in self.catalog.customer_ids:
            for entry in self.catalog.list_orders(owner):
                order = self.catalog.get_order(owner, entry['id'])
                known.add(order.get('tracking'))
                known.update(event.get('tracking') for event in order.get('events', []))
                known.update(parcel['tracking'] for parcel in order.get('parcels', []))
        return {number.casefold() for number in known if number}

    def _require_unused_tracking(self, db, tracking):
        # Only trusted operators perform this global check. Do not disclose the linked order.
        exists = db.execute('SELECT 1 FROM as_replacement_waybills WHERE tracking=?', (tracking,)).fetchone()
        with closing(db.execute("SELECT request_body FROM as_events WHERE action='record_handoff'")) as handoffs:
            if (exists or tracking.casefold() in self._imported_tracking
                    or any(json.loads(r[0]).get('tracking', '').casefold() == tracking.casefold() for r in handoffs)):
                raise CommerceError(409, 'tracking_in_use', '此单号已有物流记录，请核对本次换发单号。')

    def _dispatch(self, db, row, payload, at):
        if not row['received_quantity']:
            raise CommerceError(409, 'receipt_missing', '请先核对待换发的原件实收件数。')
        tracking = payload['tracking']
        self._require_unused_tracking(db, tracking)
        db.execute("""INSERT INTO as_replacement_shipments(claim_id,carrier,tracking,quantity,dispatched_at)
                      VALUES (?,?,?,?,?)""", (row['id'], payload['carrier'], tracking, row['received_quantity'], at))

    def _revise_shipment(self, db, claim_id, shipment, payload, revision):
        original = shipment['tracking'].casefold()
        if original != payload['previous_tracking'].casefold():
            raise CommerceError(409, 'tracking_mismatch', '当前换发运单已变化，请刷新核对原单号。')
        correction = payload['action'] == 'correct_replacement_tracking'
        if correction:
            if payload['tracking'].casefold() != original:
                self._require_unused_tracking(db, payload['tracking'])
            elif payload['carrier'] == shipment['carrier']:
                raise CommerceError(409, 'shipment_unchanged', '承运商和换发单号均未变化。')
        db.execute("""INSERT INTO as_replacement_history(claim_id,revision,carrier,tracking,quantity,dispatched_at)
                      SELECT claim_id,?,carrier,tracking,quantity,dispatched_at FROM as_replacement_shipments
                      WHERE claim_id=?""", (revision, claim_id))
        if correction:
            db.execute('UPDATE as_replacement_shipments SET carrier=?,tracking=? WHERE claim_id=?',
                       (payload['carrier'], payload['tracking'], claim_id))
        else:
            db.execute('DELETE FROM as_replacement_shipments WHERE claim_id=?', (claim_id,))
