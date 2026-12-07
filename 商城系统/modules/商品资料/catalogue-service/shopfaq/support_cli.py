"""Command-line desk for the local demonstration shop."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from support import DEFAULT_DB, SupportError, Tickets, ticket_number


def main():
    parser = argparse.ArgumentParser(description="本地模拟商城工单值班台")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="与 server.py 共用的工单数据库")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("queue", help="按提交时间查看待处理工单")
    history = commands.add_parser("history", help="按最近更新时间回查全部工单或指定状态")
    history.add_argument("--status", choices=("queued", "resolved", "cancelled"), help="筛选工单状态")
    backup = commands.add_parser("backup", help="将一致的工单快照保存到新文件")
    backup.add_argument("destination", type=Path, help="备份文件的新路径")
    show = commands.add_parser("show", help="按编号查看工单")
    show.add_argument("id", help="工单完整 UUID")
    resolve = commands.add_parser("resolve", help="写入处理说明并完成待处理工单")
    resolve.add_argument("id", help="工单完整 UUID")
    resolve.add_argument("--message", required=True, help="访客可读的处理说明，1 至 1000 字")
    args = parser.parse_args()
    try:
        tickets = Tickets(args.db, initialize=False)
        if args.command == "queue":
            result = {"tickets": tickets.queued()}
        elif args.command == "history":
            result = {"tickets": tickets.history(args.status)}
        elif args.command == "backup":
            result = {"backup": str(tickets.backup(args.destination))}
        elif args.command == "show":
            result = {"ticket": tickets.operator_detail(ticket_number(args.id))}
        else:
            result = {"ticket": tickets.resolve(ticket_number(args.id), args.message)}
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except SupportError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except sqlite3.Error:
        print("无法访问有效的工单数据库，请核对路径并稍后重试。", file=sys.stderr)
        return 1
    except OSError:
        print("无法读取或写入指定路径，请检查目录与权限。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

