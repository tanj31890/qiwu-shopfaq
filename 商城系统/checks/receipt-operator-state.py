"""Exercise the lifecycle of a shop receipt report in an isolated, persistent order database."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-runtime"))
from demo_orders import DemoOrders, OrderError

from order_fixtures import receive_local_order
from receipt_issues import transition


def action(name, revision, note=""):
    return dict(action=name, expected_revision=revision, request_id=str(uuid4()), note=note)


def test(path):
    group = dict(name="绘图套件", category="文具", variants=[dict(id="kit",stock=5,price_cents=1299,attributes={"规格":"标准套装"})])
    shop = DemoOrders(path, [group])
    order_id = shop.place("CUST001",str(uuid4()),[dict(sku="kit",quantity=2)])["id"]
    receive_local_order(shop, 'CUST001', order_id)
    order = shop.report_issue("CUST001",order_id,str(uuid4()),"kit","shortage","少了一枚齿轮")
    issue_id = order["issues"][0]["id"]
    inventory = shop.inventory()

    def apply(body):
        try:
            return transition(shop,issue_id,body)
        except OrderError as exc:
            return exc.status

    assert apply(action("resolve",0,"已核对")) == 409
    start = action("start_review",0,"正在核对包装清单")
    with ThreadPoolExecutor(max_workers=4) as executor:
        copies = list(executor.map(apply,[start]*4))
    first = copies[0]
    assert all(item == first for item in copies)
    assert first["revision"] == 1 and first["status"] == "reviewing"
    assert apply({**start,"note":"不同的说明"}) == 409
    assert apply(action("start_review",0)) == 409
    assert apply(action("resolve",1,"  ")) == 400
    finishes = [action("resolve",1,"已联系顾客核实齿轮数量。"),action("resolve",1,"顾客确认已找到。")]
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(apply,finishes))
    assert results.count(409) == 1
    completed = next(item for item in results if isinstance(item,dict))
    assert completed["status"] == "resolved" and completed["revision"] == 2
    assert completed["events"] == [
        {"status":"reviewing","note":start["note"],"at":first["updated_at"]},
        {"status":"resolved","note":finishes[results.index(completed)]["note"],"at":completed["updated_at"]}]
    assert apply(start) == completed
    assert apply(action("start_review",2)) == 409
    assert apply(action("resolve",1,"其他结果")) == 409
    reopened = DemoOrders(path,[group])
    assert reopened.detail("CUST001",order_id) == {**order,"issues":[completed]}
    assert reopened.inventory() == inventory and reopened.list("CUST002") == []
    print("Old report, concurrent retries, competing resolutions, terminal state, restart, ownership, totals and stock passed.")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        test(Path(temp)/"orders.sqlite3")
