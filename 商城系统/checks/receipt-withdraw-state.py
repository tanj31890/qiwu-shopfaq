"""Verify owner withdrawal, operator conflicts and upgrades from the deployed receipt event schema."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work/v169-runtime"))
from demo_orders import DemoOrders, OrderError

from order_fixtures import receive_local_order
import receipt_issues


def key():
    return str(uuid4())


def status_of(operation):
    try:
        operation()
    except OrderError as exc:
        return exc.status
    return 200


def check(path):
    group = dict(name="绘图套件",category="文具",variants=[
        dict(id="gear",stock=8,price_cents=5800,attributes={}),
        dict(id="pencil",stock=8,price_cents=2600,attributes={})])
    store = DemoOrders(path,[group])
    owner = "CUST001"
    order_id = store.place(owner,key(),[{"sku":"gear","quantity":1},{"sku":"pencil","quantity":1}])["id"]
    another = store.place(owner,key(),[{"sku":"gear","quantity":1}])["id"]
    receive_local_order(store, owner, order_id)
    def report(sku):
        return store.report_issue(owner,order_id,key(),sku,"shortage","少件")["issues"][0]["id"]
    old, closed, open_id, race, other_line = [report(s) for s in ("gear","gear","gear","gear","pencil")]
    at = "2026-10-10T12:33:00.000000+08:00"
    # Exact historical DDL: the deployed table rejects a third enum value.
    with store.connect(write=True) as db:
        db.execute("""CREATE TABLE demo_issue_events (
            issue_id TEXT NOT NULL REFERENCES demo_order_issues(id), revision INTEGER NOT NULL CHECK(revision>0),
            request TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('reviewing','resolved')),
            note TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY(issue_id,revision), UNIQUE(issue_id,request))""")
        db.executemany("INSERT INTO demo_issue_events VALUES(?,?,?,?,?,?)",[
            (old,1,key(),"reviewing","已核对照片",at),
            (closed,1,key(),"reviewing","开始核实",at),
            (closed,2,key(),"resolved","已核实",at)])
    stock = store.inventory()
    original_order = store.detail(owner,order_id)
    def read(iid):
        with store.connect() as db:
            return receipt_issues.detail(db,iid)
    def withdraw(iid,revision,request=None):
        return receipt_issues.withdraw(store,owner,order_id,iid,revision,request or key())
    def operator(iid,revision,action,request=None):
        return receipt_issues.transition(store,iid,dict(action=action,expected_revision=revision,
                                      request_id=request or key(),note="商家处理说明"))

    historical = read(old)["events"]
    closed_record = read(closed)
    assert status_of(lambda:receipt_issues.withdraw(store,"CUST002",order_id,old,1,key()))==404
    assert status_of(lambda:receipt_issues.withdraw(store,owner,another,old,1,key()))==404
    for invalid in (False,-1,"1"):
        assert status_of(lambda:withdraw(old,invalid))==400
    assert status_of(lambda:withdraw(old,1,"invalid"))==400
    assert status_of(lambda:withdraw("MI-invalid",1))==400
    assert status_of(lambda:withdraw(closed,2))==409
    assert status_of(lambda:withdraw(old,0))==409

    request = key()
    with ThreadPoolExecutor(max_workers=4) as pool:
        orders = list(pool.map(lambda _:withdraw(old,1,request),range(4)))
    expected = read(old)
    assert all(order==orders[0] for order in orders)
    assert expected["status"]=="withdrawn" and expected["revision"]==2
    assert expected["events"][:-1]==historical
    assert expected["events"][-1]==dict(status="withdrawn",note="顾客已撤回登记。",at=expected["updated_at"])
    assert status_of(lambda:withdraw(old,1))==409
    assert status_of(lambda:withdraw(old,2,request))==409
    assert status_of(lambda:operator(old,1,"resolve",request))==409
    assert status_of(lambda:operator(old,2,"resolve"))==409
    assert read(closed)==closed_record and read(other_line)["status"]=="submitted"
    withdraw(open_id,0)
    assert read(open_id)["revision"]==1 and read(open_id)["status"]=="withdrawn"

    operator(race,0,"start_review")
    barrier = Barrier(2)
    def together(fn):
        barrier.wait(timeout=4)
        return status_of(fn)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(together,[lambda:withdraw(race,1),lambda:operator(race,1,"resolve")]))
    assert sorted(results)==[200,409]
    final = read(race)
    assert final["revision"]==2 and final["status"]==("withdrawn" if results[0]==200 else "resolved")
    with store.connect() as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall()==[]
        assert not receipt_issues.table_exists(db,"demo_issue_events_before_withdrawal")
    after_restart = DemoOrders(path,[group]).detail(owner,order_id)
    assert after_restart=={**original_order,"issues":after_restart["issues"]}
    assert next(x for x in after_restart["issues"] if x["id"]==old)==expected
    assert store.inventory()==stock
    print("Passed legacy database upgrade, event history, permissions, invalid requests, concurrent retries,"
          " review/withdraw race, closed states, restart, unaffected order lines and stock.")


if __name__=="__main__":
    with TemporaryDirectory() as temp:
        check(Path(temp)/"orders.sqlite3")
