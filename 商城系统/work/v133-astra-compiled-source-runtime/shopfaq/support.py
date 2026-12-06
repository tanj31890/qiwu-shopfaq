"""Local demonstration support tickets. Each operation owns its SQLite connection."""

import hashlib
import os
import re
import sqlite3
import tempfile
import time
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent / "local-run" / "support.sqlite3"
PUBLIC_COLUMNS = "id, status, topic, summary, product_id, order_id, created_at, updated_at, resolution, parent_id"
TOPICS = ("order", "returns", "product", "other")
LOCK_WAIT_SECONDS = 1.5


class SupportError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def visitor_hash(token):
    if not isinstance(token, str) or not re.fullmatch(r"[a-fA-F0-9]{32}", token):
        raise SupportError(400, "访客标识格式无效，请刷新页面后重试。")
    return hashlib.sha256(bytes.fromhex(token)).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def ticket_number(value):
    if isinstance(value, str):
        try:
            parsed = uuid.UUID(value)
            if parsed.version == 4 and str(parsed) == value.lower():
                return str(parsed)
        except ValueError:
            pass
    raise SupportError(400, "请提供有效的工单编号。")


def parse_create(data, shop):
    keys = {"request_id", "topic", "summary", "product_id", "order_id", "parent_id"}
    if not isinstance(data, dict) or data.keys() - keys:
        raise SupportError(400, "工单字段无效。")
    request_id = data.get("request_id")
    if not isinstance(request_id, str) or not re.fullmatch(r"[a-zA-Z0-9._:-]{1,80}", request_id):
        raise SupportError(400, "请求编号无效，请重新提交。")
    parent_id = data.get("parent_id")
    if parent_id is not None:
        parent_id = ticket_number(parent_id)
    topic = data.get("topic")
    if topic not in TOPICS and not (parent_id and topic is None):
        raise SupportError(400, "请选择有效的工单类别。")
    summary = checked_text(data.get("summary"), "问题描述")
    product_id, order_id = data.get("product_id"), data.get("order_id")
    if product_id is not None and (not isinstance(product_id, str) or product_id not in shop.products):
        raise SupportError(400, "请选择目录中的商品。")
    if order_id is not None:
        if not isinstance(order_id, str) or order_id not in shop.orders:
            raise SupportError(400, "请选择已有的模拟订单。")
        ordered_product = shop.orders[order_id]["product_id"]
        if product_id is not None and product_id != ordered_product:
            raise SupportError(400, "所选商品与模拟订单不符。")
        product_id = ordered_product
    return request_id, topic, summary, product_id, order_id, parent_id


def checked_text(value, label):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 1000:
        raise SupportError(400, f"请填写 1 至 1000 字的{label}。")
    if any(0xD800 <= ord(ch) <= 0xDFFF or ord(ch) < 32 and ch not in "\r\n\t" for ch in value):
        raise SupportError(400, f"{label}含有无效字符。")
    return value.strip()


class Tickets:
    def __init__(self, path=DEFAULT_DB, initialize=True):
        self.path = Path(path).resolve()
        if not initialize:
            if not self.path.is_file():
                raise SupportError(404, "找不到工单数据库，请先启动服务或核对 --db 路径。")
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection(create=True) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""CREATE TABLE IF NOT EXISTS tickets (
                id TEXT PRIMARY KEY,
                visitor TEXT NOT NULL,
                request_id TEXT NOT NULL,
                topic TEXT NOT NULL,
                summary TEXT NOT NULL,
                product_id TEXT,
                order_id TEXT,
                status TEXT NOT NULL CHECK(status IN ('queued', 'cancelled', 'resolved')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                resolution TEXT,
                UNIQUE(visitor, request_id)
            )""")
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(tickets)")}
            if "parent_id" not in columns:
                conn.execute("ALTER TABLE tickets ADD COLUMN parent_id TEXT REFERENCES tickets(id)")
            conn.execute("CREATE INDEX IF NOT EXISTS visitor_tickets ON tickets(visitor, created_at DESC)")
            from manual_reviews import TABLE, ONE_REFUND
            conn.execute(TABLE)
            conn.execute(ONE_REFUND)

    @contextmanager
    def connection(self, readonly=False, create=False):
        mode = "rwc" if create else ("ro" if readonly else "rw")
        target = self.path.as_uri() + "?mode=" + mode
        with closing(sqlite3.connect(target, timeout=LOCK_WAIT_SECONDS, uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            with conn:
                yield conn

    def create(self, visitor, request_id, topic, summary, product_id=None, order_id=None, parent_id=None,
               one_follow_up=False):
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if parent_id is not None:
                parent = self._get(conn, visitor, parent_id)
                if parent["status"] != "resolved":
                    raise SupportError(409, "只能对已处理的工单申请复核。")
                for key, value in (("topic", topic), ("product_id", product_id), ("order_id", order_id)):
                    if value is not None and value != parent[key]:
                        raise SupportError(400, "复核单沿用原工单的类别、商品和订单。")
                topic, product_id, order_id = parent["topic"], parent["product_id"], parent["order_id"]
            previous = conn.execute(f"SELECT {PUBLIC_COLUMNS} FROM tickets WHERE visitor=? AND request_id=?",
                                    (visitor, request_id)).fetchone()
            if previous:
                fields = ("topic", "summary", "product_id", "order_id", "parent_id")
                if tuple(previous[field] for field in fields) != (topic, summary, product_id, order_id, parent_id):
                    raise SupportError(409, "该请求编号已用于另一份工单内容。")
                return dict(previous), False
            if one_follow_up and parent_id is not None and conn.execute(
                "SELECT 1 FROM tickets WHERE visitor=? AND parent_id=? AND status<>'cancelled' LIMIT 1",
                (visitor, parent_id),
            ).fetchone():
                raise SupportError(409, "这张工单已有后续，请从最新的后续工单继续。")
            ticket_id = str(uuid.uuid4())
            timestamp = now()
            conn.execute("""INSERT INTO tickets
                (id, visitor, request_id, topic, summary, product_id, order_id, status, created_at, updated_at, parent_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?)""",
                (ticket_id, visitor, request_id, topic, summary, product_id, order_id, timestamp, timestamp, parent_id))
            return self._get(conn, visitor, ticket_id), True

    def cancel(self, visitor, ticket_id):
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            ticket = self._get(conn, visitor, ticket_id)
            if ticket["status"] == "queued":
                conn.execute("UPDATE tickets SET status='cancelled', updated_at=? WHERE visitor=? AND id=?",
                             (now(), visitor, ticket_id))
                return self._get(conn, visitor, ticket_id)
            if ticket["status"] == "resolved":
                raise SupportError(409, "此工单已处理，无法撤销。")
            return ticket

    def list(self, visitor, include_requests=False):
        columns = PUBLIC_COLUMNS + ", request_id" if include_requests else PUBLIC_COLUMNS
        with self.connection(readonly=True) as conn:
            return [dict(row) for row in conn.execute(
                f"SELECT {columns} FROM tickets WHERE visitor=? ORDER BY created_at DESC, id",
                (visitor,))]

    def queued(self):
        with self.connection(readonly=True) as conn:
            return [dict(row) for row in conn.execute(
                f"SELECT {PUBLIC_COLUMNS} FROM tickets WHERE status='queued' ORDER BY created_at, id")]

    def history(self, status=None):
        query = f"SELECT {PUBLIC_COLUMNS} FROM tickets"
        params = ()
        if status is not None:
            query += " WHERE status=?"
            params = (status,)
        with self.connection(readonly=True) as conn:
            return [dict(row) for row in conn.execute(query + " ORDER BY updated_at DESC, id", params)]

    def backup(self, destination):
        destination = Path(destination).absolute()
        if destination.resolve() == self.path or os.path.lexists(destination):
            raise SupportError(409, "备份需要新的文件路径，不能覆盖原库或已有文件。")
        if not destination.parent.is_dir():
            raise SupportError(400, "请将备份保存到已有目录。")
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".shopfaq-", suffix=".tmp", delete=False) as f:
            temporary = Path(f.name)
        try:
            # SQLite copies committed pages, including those held in a live WAL.
            with self.connection(readonly=True) as source, closing(sqlite3.connect(temporary)) as target:
                source.execute(f"SELECT {PUBLIC_COLUMNS} FROM tickets LIMIT 0")
                last_progress = time.monotonic()

                def check_progress(status, remaining, total):
                    nonlocal last_progress
                    if status in (5, 6):  # SQLITE_BUSY and SQLITE_LOCKED
                        if time.monotonic() - last_progress > 5:
                            raise SupportError(503, "工单库持续繁忙，请稍后重新备份。")
                    else:
                        last_progress = time.monotonic()

                source.backup(target, pages=128, progress=check_progress, sleep=0.1)
                target.execute("PRAGMA journal_mode=DELETE")
                if target.execute("PRAGMA quick_check").fetchone()[0] != "ok" or target.execute("PRAGMA foreign_key_check").fetchone():
                    raise SupportError(503, "备份校验未通过。")
            # Both operations publish a complete file and fail if another writer claimed the name.
            if os.name == "nt":
                os.rename(temporary, destination)
            else:
                os.link(temporary, destination)
        except FileExistsError:
            raise SupportError(409, "备份目标已存在，请使用新的文件路径。") from None
        finally:
            temporary.unlink(missing_ok=True)
        return destination

    def operator_detail(self, ticket_id):
        with self.connection(readonly=True) as conn:
            return self._operator_get(conn, ticket_id)

    def _operator_get(self, conn, ticket_id):
        row = conn.execute(f"SELECT {PUBLIC_COLUMNS} FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise SupportError(404, "未找到这张工单。")
        return dict(row)

    def resolve(self, ticket_id, message):
        message = checked_text(message, "处理说明")
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            ticket = self._operator_get(conn, ticket_id)
            if ticket["status"] == "cancelled":
                raise SupportError(409, "该工单已撤销。")
            if ticket["status"] == "resolved":
                if ticket["resolution"] != message:
                    raise SupportError(409, "工单已经处理，已有处理说明。")
                return ticket
            conn.execute("UPDATE tickets SET status='resolved', resolution=?, updated_at=? WHERE id=?",
                         (message, now(), ticket_id))
            return self._operator_get(conn, ticket_id)

    def _get(self, conn, visitor, ticket_id):
        row = conn.execute(f"SELECT {PUBLIC_COLUMNS} FROM tickets WHERE visitor=? AND id=?",
                           (visitor, ticket_id)).fetchone()
        if row is None:
            raise SupportError(404, "未找到这张工单。")
        return dict(row)

