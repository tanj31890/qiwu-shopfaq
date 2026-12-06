"""Verify received-item reports in a disposable database, including concurrent retries."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-runtime"))
from demo_orders import DemoOrders, OrderError

from order_fixtures import receive_local_order


def rejects(status, call, *args):
    try:
        call(*args)
    except OrderError as exc:
        assert exc.status == status, (exc.status, str(exc))
    else:
        raise AssertionError(f"expected rejection {status}")


def run(path):
    skus = ("gear", "paper", "brush")
    groups = [dict(name=sku, category="美术", variants=[dict(id=sku, stock=8, price_cents=500, attributes={})])
              for sku in skus]
    db = DemoOrders(path, groups)
    owner = "CUST001"
    order = db.place(owner, str(uuid4()), [dict(sku=s, quantity=1) for s in skus])
    order_id = order["id"]
    args = (owner, order_id, str(uuid4()), "gear", "shortage", "少一个齿轮。")
    rejects(409, db.report_issue, *args)
    db.cancel_line(owner, order_id, str(uuid4()), "brush", 1, 1)
    receive_local_order(db, owner, order_id)
    original = db.detail(owner, order_id)
    stock = db.inventory()
    rejects(404, db.report_issue, "CUST002", *args[1:])
    rejects(400, db.report_issue, *args[:3], "brush", *args[4:])
    rejects(400, db.report_issue, *args[:3], "other", *args[4:])
    rejects(400, db.report_issue, *args[:4], "unsupported", args[-1])
    rejects(400, db.report_issue, *args[:5], "   ")
    with ThreadPoolExecutor(max_workers=4) as workers:
        responses = list(workers.map(lambda _: db.report_issue(*args), range(4)))
    issue = responses[0]["issues"][0]
    assert all(response["issues"] == [issue] for response in responses)
    assert issue["status"] == "submitted" and issue["sku"] == "gear" and issue["summary"] == args[-1]
    assert issue["request"] == args[2] and issue["id"].startswith("MI-")
    rejects(409, db.report_issue, *args[:3], "paper", *args[4:])
    rejects(409, db.report_issue, *args[:5], "不同说明")
    for issue_type in ("damage", "wrong_item"):
        db.report_issue(owner, order_id, str(uuid4()), "paper", issue_type, "已核对这一件商品。")
    reopened = DemoOrders(path, groups)
    restored = reopened.detail(owner, order_id)
    assert sorted((r["sku"],r["issue"]) for r in restored["issues"]) == [
        ("gear","shortage"), ("paper","damage"), ("paper","wrong_item")]
    assert restored == {**original, "issues": restored["issues"]}
    assert reopened.inventory() == stock and reopened.list("CUST002") == []
    after_return = reopened.request_return(owner, order_id, str(uuid4()), "gear", 1, "申请退回")
    assert after_return["issues"] == restored["issues"] and after_return["returns"][0]["quantity"] == 1
    print("All three report types, eligible lines, same-request concurrency, restart, ownership, totals, stock and return allowance passed")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        run(Path(temp) / "orders.sqlite3")
