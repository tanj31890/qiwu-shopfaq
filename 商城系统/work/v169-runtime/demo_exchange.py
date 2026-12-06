"""Order-bound return and exchange processing using the operator workflow."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import re

from store_waybills import waybill_uses

FIELDS = {
    "approve": {"quality_verified"},
    "reject": set(),
    "receive": {"quantity_received"},
    "finalize_receipt": {"remaining_not_returning"},
    "close_unshipped": {"return_not_handed_off"},
    "flag_dispute": set(),
    "clear_dispute": set(),
    "reconcile_custody": {"custody_outcome", "quantity_reconciled"},
    "dispatch_replacement": {"carrier", "tracking"},
    "correct_replacement_tracking": {"carrier", "tracking", "previous_tracking", "same_parcel_verified"},
    "confirm_replacement_delivery": {"delivery_confirmed"},
}
ATTESTATION = {
    "approve": ("quality_verified","请先核实质量问题。"),
    "finalize_receipt": ("remaining_not_returning","请先核实其余商品不会在本申请中退回。"),
    "close_unshipped": ("return_not_handed_off", "请核实商品未交寄、未交回，且仓库未收货。"),
    "correct_replacement_tracking": ("same_parcel_verified", "请先核实是同一件已发出的换发包裹。"),
    "confirm_replacement_delivery": ("delivery_confirmed","请先核实换发包裹的签收凭据。"),
}
REQUEST_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
CLAIM_ID = re.compile(r"MX-[A-F0-9]{32}")
RETURN_ID = re.compile(r"MR-[A-F0-9]{32}")
TRACKING = re.compile(r"[A-Za-z0-9-]{4,32}")
REPLACEMENT_WRITES = {"dispatch_replacement", "correct_replacement_tracking"}
RETURN_FIELDS = {"approve": set(), **{action: FIELDS[action] for action in
                 ("reject", "receive", "finalize_receipt", "close_unshipped", "flag_dispute",
                  "clear_dispute", "reconcile_custody")},
                 "complete": set()}


def problem(message, status=400):
    from commerce_errors import CommerceError
    raise CommerceError(status, "store_after_sale", message)


def has_events(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='demo_exchange_events'").fetchone() is not None


def events_by_claim(db, order_id=None, claim_id=None):
    if not has_events(db):
        return {}
    field,value = ("r.order_id",order_id) if order_id else ("e.claim_id",claim_id)
    where = f"WHERE {field}=?" if value else ""
    rows = db.execute(f"""SELECT e.* FROM demo_exchange_events e JOIN demo_returns r ON r.id=e.claim_id
                          {where} ORDER BY e.revision""", (value,) if value else ())
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["claim_id"]].append(row)
    return grouped


def progress(record, events):
    state = events[-1]["state"] if events else record["status"]
    received = events[-1]["received"] if events else 0
    latest = events[-1]["at"] if events else record["withdrawn_at"] or record["created"]
    reserved = (record["quantity"] if state in ("submitted","approved") else received) if state not in (
        "rejected","withdrawn","cancelled") else 0
    result = dict(record, status=state, received_quantity=received, held_quantity=0, reserved_quantity=reserved,
                  revision=len(events)+1, updated_at=latest, timeline=[])
    before = "submitted"
    for event in events:
        payload = json.loads(event["payload"])
        handoff = event["action"] == "record_handoff"
        step = dict(actor="customer" if handoff or event["action"]=="withdraw" else "operator",action=event["action"],
                    revision=event["revision"],from_status=before,
                    to_status=event["state"],note=payload["note"],at=event["at"])
        if handoff:
            step["request_id"] = event["request_id"]
            step["corrected_handoff"] = "return_handoff" in result
            result["return_handoff"] = {key:value for key,value in payload.items() if key!="note"}
            result["return_handoff"]["recorded_at"] = event["at"]
        if event["action"] == "receive":
            step["quantity_received"] = payload["quantity_received"]
        if event["action"] == "reject":
            result["held_quantity"] = event["received"]
        if event["action"] == "reconcile_custody":
            result["held_quantity"] -= payload["quantity_reconciled"]
            step.update(custody_outcome=payload["custody_outcome"], quantity_reconciled=payload["quantity_reconciled"])
        result["timeline"].append(step)
        before = event["state"]
        if event["action"] == "dispatch_replacement":
            result["replacement_shipment"] = dict(carrier=payload["carrier"],tracking=payload["tracking"],
                                                    quantity=received,dispatched_at=event["at"])
        if event["action"] == "correct_replacement_tracking":
            shipment = result["replacement_shipment"]
            step.update(previous_carrier=shipment["carrier"], previous_tracking=shipment["tracking"],
                        carrier=payload["carrier"], tracking=payload["tracking"])
            shipment.update(carrier=payload["carrier"], tracking=payload["tracking"])
        if event["action"] == "confirm_replacement_delivery":
            result["replacement_shipment"]["delivered_at"] = event["at"]
    if state == "rejected":
        result["reserved_quantity"] = result["held_quantity"]
    return result


def replacement_reservations(db):
    if not has_events(db):
        return ()
    return db.execute("""SELECT r.sku,SUM(e.received) FROM demo_exchange_events e
                         JOIN demo_returns r ON r.id=e.claim_id
                         WHERE e.action='dispatch_replacement' GROUP BY r.sku""").fetchall()


def allowed_actions(record, kind):
    from after_sales import STEPS
    state=record["status"]
    fields = RETURN_FIELDS if kind == "return" else FIELDS
    return [action for action in fields if state in STEPS[action][0]
            and (action!="complete" or record["refund_cents"] is not None)
            and (action!="close_unshipped" or record.get("return_handoff") and not record["received_quantity"])
            and (action!="reconcile_custody" or record["held_quantity"] > 0)
            and (action!="finalize_receipt" or 0 < record["received_quantity"] < record["quantity"])]


def return_progress(record, events, unit_price_cents):
    result = progress(record, events)
    result["refund_cents"] = None if unit_price_cents is None else unit_price_cents * result["quantity"]
    if result["status"] == "completed":
        last = json.loads(events[-1]["payload"])
        result["ledger"] = [{"kind": "refund", "quantity": result["received_quantity"],
                             "amount_cents": last["amount_cents"], "at": events[-1]["at"]}]
    return result


def claim_purchase(line):
    edition = " / ".join(f"{key} {value}" for key, value in line["attributes"].items()) or "标准款"
    unit = line.get("unit") or ("份" if line.get("details") else "件")
    return dict(name=line["name"], edition=edition, unit=unit, attributes=line["attributes"])


def operator_record(orders, row, events, kind):
    record = return_progress(row, events, row["unit_price_cents"]) if kind == "return" else progress(row, events)
    attributes=json.loads(row["attributes"])
    item=dict(sku=record["sku"],attributes=attributes,name=record.pop("name"))
    orders.add_pack_details(item)
    record.update(kind=kind, customer_id=record.pop("owner"), product_id=record["sku"],
                  line_id=record["sku"], purchase=claim_purchase(item))
    record.pop("attributes")
    record.pop("unit_price_cents")
    record["allowed_actions"]=allowed_actions(record, kind)
    if record["status"]=="withdrawn":
        record["status"]="cancelled"
    return record


def read_claims(orders, db, claim_id=None, *, kind="exchange"):
    pattern = "MR-%" if kind == "return" else "MX-%"
    query = """SELECT r.*,o.owner,l.name,l.attributes,l.unit_price_cents FROM demo_returns r
               JOIN demo_orders o USING(order_id) JOIN demo_order_lines l USING(order_id,sku)
               WHERE r.id LIKE ?"""
    if claim_id:
        row=db.execute(query+" AND r.id=?",(pattern, claim_id)).fetchone()
        if row is None:
            problem("未找到这张退换申请。",404)
        return operator_record(orders,row,events_by_claim(db,claim_id=claim_id).get(claim_id,()),kind)
    loaded=events_by_claim(db)
    return [operator_record(orders,row,loaded.get(row["id"],()),kind)
            for row in db.execute(query+" ORDER BY r.rowid DESC",(pattern,))]


def operator_list(orders, status, *, kind="exchange"):
    from after_sales import STATES
    if status not in (*STATES,"","custody_pending"):
        problem("请选择有效的申请状态。")
    with orders.connect() as db:
        records = read_claims(orders,db,kind=kind)
        if status == "custody_pending":
            return [item for item in records if item["held_quantity"] > 0]
        return [item for item in records if not status or item["status"]==status]


def operator_detail(orders, claim_id, *, kind="exchange"):
    with orders.connect() as db:
        return read_claims(orders,db,claim_id,kind=kind)


def replayed(db, claim_id, request, action, revision, signature):
    if not has_events(db):
        return False
    previous=db.execute("SELECT action,revision,payload FROM demo_exchange_events WHERE claim_id=? AND request_id=?",
                        (claim_id,request)).fetchone()
    if previous is None:
        return False
    if tuple(previous)!=(action,revision+1,signature):
        problem("该请求编号已用于另一项操作。",409)
    return True


def write_event(db, claim_id, request, action, revision, after, received, signature):
    # Legacy reads never need to create or upgrade this table.
    db.execute("""CREATE TABLE IF NOT EXISTS demo_exchange_events (
               claim_id TEXT NOT NULL REFERENCES demo_returns(id), revision INTEGER NOT NULL,
               request_id TEXT NOT NULL, action TEXT NOT NULL, state TEXT NOT NULL, received INTEGER NOT NULL,
               payload TEXT NOT NULL, at TEXT NOT NULL,
               PRIMARY KEY(claim_id,revision),UNIQUE(claim_id,request_id))""")
    at=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="microseconds")
    db.execute("INSERT INTO demo_exchange_events VALUES(?,?,?,?,?,?,?,?)",
               (claim_id,revision+1,request,action,after,received,signature,at))


def record_handoff(orders, owner, body, *, kind="exchange"):
    from after_sales import courier_fields, positive_int
    common={"order_id","claim_id","request","expected_revision","mode"}
    if type(body) is not dict:
        problem("请填写退件交接方式。")
    mode=body.get("mode")
    if mode not in ("courier","counter") or set(body)!=common|({"carrier","tracking"} if mode=="courier" else set()):
        problem("请填写交接所需的信息。")
    claim=body["claim_id"]
    request=body["request"]
    claim_format = RETURN_ID if kind == "return" else CLAIM_ID
    if not isinstance(claim,str) or not claim_format.fullmatch(claim):
        problem("请选择有效的退换申请。")
    if not isinstance(request,str) or not REQUEST_ID.fullmatch(request):
        problem("退回登记请求编号无效。")
    revision=positive_int(body["expected_revision"],"预期版本")
    handoff=dict(mode=mode,note="顾客登记当面交回。")
    if mode=="courier":
        handoff.update(courier_fields(body))
        handoff["tracking"]=handoff["tracking"].upper()
        if handoff["tracking"].startswith("DEMO-MO-"):
            problem("请填写退件的新运单号。")
        handoff["note"]=f"{handoff['carrier']} · 退件运单 {handoff['tracking']}"
    signature=json.dumps(handoff,ensure_ascii=False,sort_keys=True)
    action="record_handoff"
    with orders.connect(write=True) as db:
        row=orders.owned_row(db,owner,body["order_id"])
        order=orders.order(db,row)
        records = order["returns" if kind == "return" else "exchanges"]
        record=next((item for item in records if item["id"]==claim),None)
        if not record:
            problem("未找到这张退换申请。",404)
        if replayed(db,claim,request,action,revision,signature):
            return order
        if record["revision"]!=revision or record["status"]!="approved" or record["received_quantity"]:
            problem("交接状态已更新，仓库实收前才能修改。请刷新进度。",409)
        if mode=="courier" and has_events(db) and db.execute("""SELECT 1 FROM demo_exchange_events e
            JOIN demo_returns r ON e.claim_id=r.id JOIN demo_orders o USING(order_id)
            WHERE o.owner=? AND e.action IN ('dispatch_replacement','correct_replacement_tracking')
              AND json_extract(e.payload,'$.tracking')=?""",
            (owner,handoff["tracking"])).fetchone():
            problem("此单号已经用于你的换发包裹，请核对退件运单。")
        previous=record.get("return_handoff")
        if previous and all(previous.get(key)==value for key,value in handoff.items() if key!="note"):
            problem("交接信息与原登记相同。",409)
        write_event(db,claim,request,action,revision,"approved",0,signature)
        return orders.order(db,row)


def operator_transition(orders, claim_id, body, *, kind="exchange"):
    from after_sales import STEPS, courier_fields, positive_int, short_text
    if type(body) is not dict:
        problem("请填写退换处理动作。")
    action=body.get("action")
    fields = RETURN_FIELDS if kind == "return" else FIELDS
    if not isinstance(action,str) or action not in fields or set(body)!={"action","note","expected_revision","request_id"}|fields[action]:
        problem("请填写该处理动作所需的信息。")
    revision=positive_int(body["expected_revision"],"预期版本")
    request=body["request_id"]
    if not isinstance(request,str) or not REQUEST_ID.fullmatch(request):
        problem("退换处理请求编号无效。")
    payload={key:body[key] for key in fields[action]}
    payload["note"]=short_text(body["note"],"处理说明")
    if action in ATTESTATION:
        field,message=ATTESTATION[action]
        if field in payload and payload[field] is not True:
            problem(message)
    if action=="receive":
        payload["quantity_received"]=positive_int(payload["quantity_received"],"本次实收数量")
    if action=="reconcile_custody":
        if payload["custody_outcome"] not in ("returned_to_customer", "not_ordered_item"):
            problem("请核实顾客已收回原商品，或实际收到的并非该商品。")
        payload["quantity_reconciled"] = positive_int(payload["quantity_reconciled"], "本次已核实件数")
    if action in REPLACEMENT_WRITES:
        payload.update(courier_fields(payload))
        payload["tracking"]=payload["tracking"].upper()
        if payload["tracking"].startswith("DEMO-MO-"):
            problem("请使用本次换发包裹的运单号。")
    if action=="correct_replacement_tracking":
        previous = payload["previous_tracking"]
        if not isinstance(previous, str) or not TRACKING.fullmatch(previous.strip()):
            problem("请核对原换发运单号。")
        payload["previous_tracking"] = previous.strip().upper()
    with orders.connect(write=True) as db:
        current=read_claims(orders,db,claim_id,kind=kind)
        if action=="complete" and current["refund_cents"] is not None:
            unit_price = current["refund_cents"] // current["quantity"]
            payload["amount_cents"] = unit_price * current["received_quantity"]
        signature=json.dumps(payload,ensure_ascii=False,sort_keys=True)
        if replayed(db,claim_id,request,action,revision,signature):
            return current
        if revision!=current["revision"] or action not in current["allowed_actions"]:
            problem("申请状态已更新，请重新核对。",409)
        _,after=STEPS[action]
        received=current["received_quantity"]
        if action=="reconcile_custody" and payload["quantity_reconciled"] > current["held_quantity"]:
            problem("本次件数超过仍待核对的原商品件数。",409)
        if action=="receive":
            handoff = current.get("return_handoff") or {}
            if not received and handoff.get("mode") == "courier" and (
                    waybill_uses(db, handoff["carrier"], handoff["tracking"]) - {("return", claim_id)}):
                problem("同一承运商的运单已用于另一包裹。请核对退件运单后再登记实收。",409)
            received+=payload["quantity_received"]
            if received>current["quantity"]:
                problem("本次实收数量超过剩余待收数量。")
            if received<current["quantity"]:
                after="approved"
        if action=="dispatch_replacement":
            sku=current["sku"]
            stock=orders.catalogue.get(sku,{}).get("limit",0)-orders.reserved(db).get(sku,0)
            if received>stock:
                problem("该规格的可换库存不足，请核实库存后再登记换发。",409)
        shipment = current.get("replacement_shipment", {})
        current_tracking = shipment.get("tracking")
        if action=="correct_replacement_tracking":
            if payload["previous_tracking"]!=current_tracking:
                problem("当前换发运单已变化，请刷新核对原单号。",409)
            if payload["tracking"]==current_tracking and payload["carrier"]==shipment["carrier"]:
                problem("承运商和换发单号均未变化。",409)
        if action in REPLACEMENT_WRITES and payload["tracking"] != current_tracking:
            if current.get("return_handoff",{}).get("tracking")==payload["tracking"]:
                problem("请使用换发运单，退件运单已登记。")
            if has_events(db) and db.execute("""SELECT 1 FROM demo_exchange_events
                                              WHERE action IN ('dispatch_replacement','correct_replacement_tracking')
                                              AND json_extract(payload,'$.tracking')=?""",(payload["tracking"],)).fetchone():
                problem("此运单已有换发登记，请核对当前包裹。")
        if action in REPLACEMENT_WRITES and (
                waybill_uses(db, payload["carrier"], payload["tracking"]) - {("replacement", claim_id)}):
            problem("同一承运商的运单已用于另一包裹，请核对本次换发运单。",409)
        write_event(db,claim_id,request,action,revision,after,received,signature)
        return read_claims(orders,db,claim_id,kind=kind)
