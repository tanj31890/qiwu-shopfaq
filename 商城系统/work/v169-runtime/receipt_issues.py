"""Recorded customer and operator actions on a purchased item's receipt report."""

from collections import defaultdict
import json
import re


def table_exists(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def records(db, *, order_id=None, issue_id=None):
    if not table_exists(db, "demo_order_issues"):
        return []
    where, args = "", ()
    if order_id is not None:
        where, args = " WHERE i.order_id=?", (order_id,)
    elif issue_id is not None:
        where, args = " WHERE i.id=?", (issue_id,)
    events = defaultdict(list)
    if table_exists(db, "demo_issue_events"):
        for event in db.execute("SELECT e.issue_id,e.status,e.note,e.at FROM demo_issue_events e "
                                "JOIN demo_order_issues i ON i.id=e.issue_id" + where + " ORDER BY e.revision", args):
            events[event["issue_id"]].append({key:event[key] for key in ("status","note","at")})
    items = db.execute("SELECT i.*,l.name,l.attributes FROM demo_order_issues i "
                       "JOIN demo_order_lines l USING(order_id,sku)" + where + " ORDER BY i.rowid DESC", args)
    result = []
    for item in items:
        row = dict(item)
        history = events[row["id"]]
        row.update(attributes=json.loads(row["attributes"]), revision=len(history), events=history,
                   updated_at=history[-1]["at"] if history else row["created"])
        if history:
            row["status"] = history[-1]["status"]
        result.append(row)
    return result


def detail(db, issue_id):
    from demo_orders import OrderError
    rows = records(db, issue_id=issue_id)
    if not rows:
        raise OrderError("未找到这张收货问题工单。", 404)
    return rows[0]


def prepare_events(db):
    # SQLite cannot widen an existing CHECK in place. The caller's write transaction
    # makes the schema upgrade and the event that prompted it commit together.
    existing = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='demo_issue_events'").fetchone()
    if existing and "'withdrawn'" in existing["sql"]:
        return
    if existing:
        db.execute("ALTER TABLE demo_issue_events RENAME TO demo_issue_events_before_withdrawal")
    db.execute("""CREATE TABLE demo_issue_events (
        issue_id TEXT NOT NULL REFERENCES demo_order_issues(id), revision INTEGER NOT NULL CHECK(revision>0),
        request TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('reviewing','resolved','withdrawn')),
        note TEXT NOT NULL, at TEXT NOT NULL, PRIMARY KEY(issue_id,revision), UNIQUE(issue_id,request))""")
    if existing:
        db.execute("""INSERT INTO demo_issue_events (issue_id,revision,request,status,note,at)
                      SELECT issue_id,revision,request,status,note,at FROM demo_issue_events_before_withdrawal""")
        db.execute("DROP TABLE demo_issue_events_before_withdrawal")


def append_event(db, current, revision, request, expected, target, note):
    from demo_orders import OrderError, timestamp
    issue_id = current["id"]
    if table_exists(db, "demo_issue_events"):
        prior = db.execute("SELECT revision,status,note FROM demo_issue_events WHERE issue_id=? AND request=?",
                           (issue_id,request)).fetchone()
        if prior:
            if tuple(prior) != (revision + 1,target,note):
                raise OrderError("该请求编号已用于另一次工单处理。", 409)
            return
    if current["revision"] != revision or current["status"] not in expected:
        raise OrderError("工单进度已变化，请重新核对最新记录。", 409)
    prepare_events(db)
    db.execute("INSERT INTO demo_issue_events(issue_id,revision,request,status,note,at) VALUES(?,?,?,?,?,?)",
               (issue_id,revision+1,request,target,note,timestamp()))


def withdraw(orders, owner, order_id, issue_id, expected_revision, request_id):
    from demo_orders import OrderError, REQUEST
    if not isinstance(issue_id, str) or not re.fullmatch(r"MI-[0-9A-F]{14}",issue_id):
        raise OrderError("请提供有效的收货问题工单编号。")
    if type(expected_revision) is not int or expected_revision < 0:
        raise OrderError("请核对工单版本。")
    if not isinstance(request_id, str) or not REQUEST.fullmatch(request_id):
        raise OrderError("工单操作请求编号无效。")
    with orders.connect(write=True) as db:
        order = orders.owned_row(db,owner,order_id)
        current = detail(db,issue_id)
        if current["order_id"] != order_id:
            raise OrderError("未找到这张收货问题工单。",404)
        append_event(db,current,expected_revision,request_id,("submitted","reviewing"),"withdrawn","顾客已撤回登记。")
        return orders.order(db,order)


def transition(orders, issue_id, body):
    from demo_orders import OrderError, REQUEST
    if not isinstance(body, dict) or set(body) != {"action","expected_revision","request_id","note"}:
        raise OrderError("请核对本次工单处理的内容。")
    action, revision, request, note = (body[key] for key in ("action","expected_revision","request_id","note"))
    if action not in ("start_review","resolve") or type(revision) is not int or revision < 0:
        raise OrderError("请核对工单版本并选择有效操作。")
    if not isinstance(request, str) or not REQUEST.fullmatch(request):
        raise OrderError("工单操作请求编号无效。")
    if not isinstance(note, str) or len(note.strip()) > 200 or (action == "resolve" and not note.strip()):
        raise OrderError("请在 200 字内填写处理说明，办结时须说明处理结果。")
    note = note.strip()
    expected, target = ("submitted","reviewing") if action == "start_review" else ("reviewing","resolved")
    with orders.connect(write=True) as db:
        current = detail(db, issue_id)
        append_event(db,current,revision,request,(expected,),target,note)
        return detail(db, issue_id)
