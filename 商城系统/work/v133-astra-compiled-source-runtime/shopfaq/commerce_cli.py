"""Local operator commands for demo customers and their private API sessions."""

import argparse
import json
import sys
from pathlib import Path

from commerce_access import CustomerAccess, DEFAULT_DB, DEFAULT_TTL_MINUTES
from commerce_catalog import CommerceCatalog
from commerce_errors import CommerceError
from engine import Shop


def main():
    parser = argparse.ArgumentParser(description="本机模拟客户会话管理")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="与服务共用的客户会话数据库")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("customers", help="列出可签发会话的模拟客户编号")
    issue = commands.add_parser("issue", help="签发独立会话，令牌仅在此次输出中显示")
    issue.add_argument("customer_id")
    issue.add_argument("--ttl-minutes", type=int, default=DEFAULT_TTL_MINUTES, help="会话有效分钟数")
    sessions = commands.add_parser("sessions", help="列出一个客户的有效会话编号")
    sessions.add_argument("customer_id")
    revoke = commands.add_parser("revoke", help="按会话编号撤销一个会话")
    revoke.add_argument("session_id")
    args = parser.parse_args()

    try:
        customer_ids = sorted(CommerceCatalog(Shop()).customer_ids)
        if args.command == "customers":
            result = {"customer_ids": customer_ids}
        else:
            access = CustomerAccess(args.db, customer_ids)
            if args.command == "issue":
                result = access.issue(args.customer_id, args.ttl_minutes)
            elif args.command == "sessions":
                result = {"sessions": access.sessions(args.customer_id)}
            else:
                access.revoke_session(args.session_id)
                result = {"revoked": True}
    except CommerceError as exc:
        print(json.dumps({"code": exc.code, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
