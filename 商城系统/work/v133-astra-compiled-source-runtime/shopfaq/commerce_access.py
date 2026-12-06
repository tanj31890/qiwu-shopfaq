"""Persistent customer sessions for the local demonstration shop."""

import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from commerce_errors import CommerceError


ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "local-run" / "commerce-access.sqlite3"
DEFAULT_TTL_MINUTES = 60
MAX_TTL_MINUTES = 7 * 24 * 60
CLAIM_TTL_MINUTES = 15
BEARER = re.compile(r"Bearer +([A-Za-z0-9_-]{43})", re.ASCII | re.IGNORECASE)
CLAIM_CODE = re.compile(r"claim-[A-Za-z0-9_-]{32}", re.ASCII)


def _unauthorized():
    return CommerceError(401, "unauthorized", "客户会话无效或已过期，请重新领取会话令牌。")


def _digest(token):
    return hashlib.sha256(token.encode("ascii")).digest()


def _header_digest(header):
    match = BEARER.fullmatch(header) if isinstance(header, str) else None
    if not match:
        raise _unauthorized()
    return _digest(match.group(1))


def _timestamp(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class CustomerAccess:
    def __init__(self, path, customer_ids):
        self.path = Path(path)
        self.customer_ids = frozenset(customer_ids)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise CommerceError(503, "session_store_unavailable", "会话存储不可用。") from None
        with self._connection(write=True) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS commerce_customer_sessions (
                    session_id TEXT PRIMARY KEY NOT NULL,
                    token_hash BLOB UNIQUE NOT NULL,
                    customer_id TEXT NOT NULL,
                    expires_at INTEGER NOT NULL
                )
            """)
            conn.execute("""CREATE INDEX IF NOT EXISTS commerce_session_expiry
                            ON commerce_customer_sessions(expires_at)""")

    @contextmanager
    def _connection(self, write=False):
        try:
            with closing(sqlite3.connect(self.path, timeout=2)) as conn, conn:
                if write:
                    conn.execute("BEGIN IMMEDIATE")
                yield conn
        except sqlite3.Error as exc:
            code = getattr(exc, "sqlite_errorcode", 0) or 0
            if (code & 0xff) in (5, 6) or "locked" in str(exc).lower():
                raise CommerceError(503, "session_store_busy", "会话存储正忙，请稍后重试。") from None
            raise CommerceError(503, "session_store_unavailable", "会话存储不可用。") from None

    def _known_customer(self, customer_id):
        if not isinstance(customer_id, str) or customer_id not in self.customer_ids:
            raise CommerceError(404, "unknown_customer", "未找到该模拟客户。")

    def issue(self, customer_id, ttl_minutes=DEFAULT_TTL_MINUTES):
        self._known_customer(customer_id)
        self._validate_ttl(ttl_minutes)
        with self._connection(write=True) as conn:
            return self._issue(conn, customer_id, ttl_minutes, int(time.time()))

    def _validate_ttl(self, ttl_minutes):
        if type(ttl_minutes) is not int or not 1 <= ttl_minutes <= MAX_TTL_MINUTES:
            raise CommerceError(400, "invalid_ttl", f"有效期应为 1 至 {MAX_TTL_MINUTES} 分钟的整数。")

    def _issue(self, conn, customer_id, ttl_minutes, now):
        token = secrets.token_urlsafe(32)
        session_id = str(uuid4())
        expires = now + ttl_minutes * 60
        conn.execute("DELETE FROM commerce_customer_sessions WHERE expires_at <= ?", (now,))
        conn.execute("""INSERT INTO commerce_customer_sessions
                        (session_id, token_hash, customer_id, expires_at) VALUES (?, ?, ?, ?)""",
                     (session_id, _digest(token), customer_id, expires))
        return {"session_id": session_id, "customer_id": customer_id,
                "expires_at": _timestamp(expires), "token": token}

    def invite(self, customer_id, ttl_minutes):
        self._known_customer(customer_id)
        self._validate_ttl(ttl_minutes)
        code = "claim-" + secrets.token_urlsafe(24)
        with self._connection(write=True) as conn:
            now = int(time.time())
            expires = now + CLAIM_TTL_MINUTES * 60
            conn.execute("""CREATE TABLE IF NOT EXISTS commerce_customer_invites (
                            code_hash BLOB PRIMARY KEY NOT NULL, customer_id TEXT NOT NULL,
                            expires_at INTEGER NOT NULL, session_ttl INTEGER NOT NULL)""")
            conn.execute("DELETE FROM commerce_customer_invites WHERE expires_at <= ?", (now,))
            conn.execute("INSERT INTO commerce_customer_invites VALUES (?, ?, ?, ?)",
                         (_digest(code), customer_id, expires, ttl_minutes))
        return {"code": code, "customer_id": customer_id, "expires_at": _timestamp(expires)}

    def redeem(self, code):
        invalid = CommerceError(400, "invalid_claim_code", "领取码无效、已过期或已使用，请联系管理员重新签发。")
        if not isinstance(code, str) or not CLAIM_CODE.fullmatch(code):
            raise invalid
        digest = _digest(code)
        with self._connection(write=True) as conn:
            now = int(time.time())
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='commerce_customer_invites'").fetchone():
                raise invalid
            row = conn.execute("""SELECT customer_id, session_ttl FROM commerce_customer_invites
                                  WHERE code_hash = ? AND expires_at > ?""", (digest, now)).fetchone()
            if not row or row[0] not in self.customer_ids:
                raise invalid
            session = self._issue(conn, row[0], row[1], now)
            conn.execute("DELETE FROM commerce_customer_invites WHERE code_hash = ?", (digest,))
        return {"token": session["token"], "expires_at": session["expires_at"]}

    def _active_owner(self, conn, digest):
        row = conn.execute("""SELECT customer_id, expires_at FROM commerce_customer_sessions
                              WHERE token_hash = ?""", (digest,)).fetchone()
        if not row or row[1] <= time.time() or row[0] not in self.customer_ids:
            raise _unauthorized()
        return row[0]

    def authenticate(self, authorization_header):
        digest = _header_digest(authorization_header)
        with self._connection() as conn:
            return self._active_owner(conn, digest)

    def sessions(self, customer_id):
        self._known_customer(customer_id)
        with self._connection() as conn:
            rows = conn.execute("""SELECT session_id, expires_at FROM commerce_customer_sessions
                                   WHERE customer_id = ? ORDER BY expires_at, session_id""",
                                (customer_id,)).fetchall()
        now = time.time()
        return [{"session_id": session_id, "customer_id": customer_id, "expires_at": _timestamp(expires)}
                for session_id, expires in rows if expires > now]

    def revoke(self, authorization_header):
        digest = _header_digest(authorization_header)
        with self._connection(write=True) as conn:
            self._active_owner(conn, digest)
            conn.execute("DELETE FROM commerce_customer_sessions WHERE token_hash = ?", (digest,))

    def revoke_session(self, session_id, *, customer_id=None):
        query = "DELETE FROM commerce_customer_sessions WHERE session_id = ?"
        parameters = (session_id,)
        if customer_id is not None:
            self._known_customer(customer_id)
            query += " AND customer_id = ?"
            parameters += (customer_id,)
        with self._connection(write=True) as conn:
            count = conn.execute(query,parameters).rowcount
            if not count:
                raise CommerceError(404, "unknown_session", "未找到该会话编号。")
