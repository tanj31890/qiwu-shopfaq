"""Operator decisions for authenticated food-order tickets in the sandbox."""

import json

from after_sales import key_of, pack, positive_int, short_text
from commerce_errors import CommerceError
from order_line_tickets import line_ticket
from support import PUBLIC_COLUMNS, now, ticket_number


TABLE = """CREATE TABLE IF NOT EXISTS ticket_decisions (
    ticket_id TEXT PRIMARY KEY REFERENCES tickets(id),
    root_ticket_id TEXT NOT NULL REFERENCES tickets(id),
    request_id TEXT NOT NULL,
    request_body TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK(outcome IN ('refund', 'decline')),
    claim_id TEXT UNIQUE,
    receipt TEXT NOT NULL,
    CHECK((outcome='refund' AND claim_id IS NOT NULL) OR (outcome='decline' AND claim_id IS NULL))
)"""
ONE_REFUND = """CREATE UNIQUE INDEX IF NOT EXISTS one_refund_per_ticket_chain
                ON ticket_decisions(root_ticket_id) WHERE outcome='refund'"""


def attach_decisions(handoff, tickets):
    if not tickets:
        return tickets
    keys = [row['id'] for row in tickets]
    with handoff.tickets.connection(readonly=True) as db:
        receipts = {}
        for start in range(0, len(keys), 500):
            batch = keys[start:start+500]
            placeholders = ','.join('?' for _ in batch)
            for row in db.execute(f'''SELECT d.ticket_id,d.receipt,t.status,t.resolution,t.updated_at
                                      FROM ticket_decisions d JOIN tickets t ON t.id=d.ticket_id
                                      WHERE d.ticket_id IN ({placeholders})''', batch):
                receipts[row['ticket_id']] = dict(decision=json.loads(row['receipt']), status=row['status'],
                                                  resolution=row['resolution'], updated_at=row['updated_at'])
    return [dict(ticket, **receipts.get(ticket['id'], {})) for ticket in tickets]


def _ticket(db, schema, ticket_id):
    row = db.execute(f'SELECT {PUBLIC_COLUMNS}, visitor FROM {schema}.tickets WHERE id=?', (ticket_id,)).fetchone()
    if row is None:
        raise CommerceError(404, 'ticket_not_found', '未找到这张工单。')
    return dict(row)


def _scope(handoff, row):
    if not row['visitor'].startswith('customer:') or (ticket := line_ticket(row)) is None:
        return None
    customer = row['visitor'].removeprefix('customer:')
    if customer not in handoff.catalog.customer_ids or handoff._owner(customer) != row['visitor']:
        return None
    order = handoff.catalog.get_order(customer, row['order_id'])
    for line in order['lines']:
        if line['line_id'] == ticket['line_id'] and line['product_id'] == ticket['product_id']:
            if line.get('purchase', {}).get('service_policy') == 'food':
                return customer, line
    return None


def _root(db, schema, row):
    scope = tuple(row[k] for k in ('visitor', 'order_id', 'product_id', 'topic'))
    seen = {row['id']}
    while parent_id := row['parent_id']:
        if parent_id in seen:
            raise CommerceError(409, 'review_chain_invalid', '工单关联需要核对。')
        seen.add(parent_id)
        row = _ticket(db, schema, parent_id)
        if tuple(row[k] for k in ('visitor', 'order_id', 'product_id', 'topic')) != scope:
            raise CommerceError(409, 'review_chain_invalid', '工单关联与原订单行不一致。')
    return row['id']


def _has_refund(db, schema, root):
    return db.execute(f"SELECT 1 FROM {schema}.ticket_decisions WHERE root_ticket_id=? AND outcome='refund'",
                      (root,)).fetchone() is not None


def _quote(store, db, customer, row, line, quantity):
    data = dict(order_id=row['order_id'], line_id=line['line_id'], quantity=quantity, kind='return', opened=False)
    return store._quote(db, customer, data)


def _refundable_units(quote):
    unit_price = quote['paid_unit_cents']
    if unit_price <= 0 or {'unsigned', 'unpaid'} & set(quote['reason_codes']):
        return 0
    return max(0, min(quote['available_quantity'], quote['available_refund_cents'] // unit_price))


def preview(store, handoff, ticket_id):
    number = handoff._call(ticket_number, ticket_id)
    with handoff.tickets.connection(readonly=True) as db:
        row = _ticket(db, 'main', number)
        scope = _scope(handoff, row)
        if scope is None or row['status'] != 'queued':
            return None
        customer, line = scope
        root = _root(db, 'main', row)
        already_refunded = _has_refund(db, 'main', root)
    with store._transaction() as db:
        quote = _quote(store, db, customer, row, line, 1)
    return dict(order_id=row['order_id'], line_id=line['line_id'], product_id=line['product_id'],
                product=line['purchase']['name'], edition=line['purchase']['edition'], unit=line['purchase']['unit'],
                unit_cents=line['paid_unit_cents'], max_quantity=0 if already_refunded else _refundable_units(quote),
                already_refunded=already_refunded)


def settle(store, handoff, ticket_id, payload):
    number = handoff._call(ticket_number, ticket_id)
    if not isinstance(payload, dict) or payload.keys() - {'request_id', 'outcome', 'note', 'verified', 'quantity'}:
        raise CommerceError(400, 'invalid_request', '人工审核字段无效。')
    key = key_of(payload.get('request_id'))
    note = short_text(payload.get('note'), '处理说明')
    outcome = payload.get('outcome')
    if payload.get('verified') is not True or outcome not in ('refund', 'decline'):
        raise CommerceError(400, 'review_confirmation_required', '请核对异常商品、售卖单位和已处理记录，再确认人工决定。')
    if outcome == 'decline' and 'quantity' in payload:
        raise CommerceError(400, 'invalid_request', '不退款决定无需填写数量。')
    quantity = positive_int(payload.get('quantity'), '退款数量') if outcome == 'refund' else 0
    body = pack(dict(payload, note=note))
    path = handoff.tickets.path
    schema = 'main' if path == store.path else 'review_tickets'
    with store._transaction(write=True, ticket_database=path) as db:
        row = _ticket(db, schema, number)
        previous = db.execute(f'SELECT request_id,request_body,receipt FROM {schema}.ticket_decisions WHERE ticket_id=?',
                              (number,)).fetchone()
        if previous:
            if (key, body) != (previous['request_id'], previous['request_body']):
                raise CommerceError(409, 'decision_already_recorded', '本工单已有人工决定。')
            return json.loads(previous['receipt'])
        scope = _scope(handoff, row)
        if scope is None:
            raise CommerceError(404, 'review_not_found', '此工单不支持食品订单人工决定。')
        if row['status'] != 'queued':
            raise CommerceError(409, 'ticket_conflict', '工单状态已变更，请刷新。')
        customer, line = scope
        root = _root(db, schema, row)
        unit = line['purchase']['unit']
        claim_id, amount = None, 0
        if outcome == 'refund':
            if _has_refund(db, schema, root):
                raise CommerceError(409, 'already_refunded_chain', '这张原工单及其后续已办理退款。')
            quote = _quote(store, db, customer, row, line, quantity)
            if set(quote['reason_codes']) != {'manual_review_required'} or quantity > _refundable_units(quote):
                raise CommerceError(409, 'refund_limit', '请核对已妥投数量、剩余可办数量和原实付金额。')
            amount = quote['requested_refund_cents']
            claim_id = store._write_claim(db, customer, '@manual-'+number, body,
                                          dict(quote, refund_cents=amount, reason=note),
                                          manual_review=dict(ticket_id=number, root_ticket_id=root))
        receipt = dict(ticket_id=number, root_ticket_id=root, order_id=row['order_id'], line_id=line['line_id'],
                       product_id=row['product_id'], outcome=outcome, unit=unit, quantity=quantity,
                       amount_cents=amount, claim_id=claim_id, note=note, recorded_at=now())
        prefix = (f'人工核对通过，无需退回，已记录 {quantity} {unit} 的模拟退款 ¥{amount // 100}.{amount % 100:02d}。'
                  if claim_id else '人工核对结案，本次不退款。')
        db.execute(f"UPDATE {schema}.tickets SET status='resolved', resolution=?, updated_at=? WHERE id=?",
                   (prefix + note, receipt['recorded_at'], number))
        db.execute(f"""INSERT INTO {schema}.ticket_decisions
            (ticket_id,root_ticket_id,request_id,request_body,outcome,claim_id,receipt) VALUES (?,?,?,?,?,?,?)""",
                   (number, root, key, body, outcome, claim_id, pack(receipt)))
        return receipt


def check_backup_links(commerce, tickets):
    """Detect a backup copied across a manual decision between the two files."""
    claims = {}
    for claim_id, owner, order_id, line_id, status, snapshot, kind, qty, cents in commerce.execute(
        '''SELECT c.id,c.customer_id,c.order_id,c.line_id,c.status,c.snapshot,l.kind,l.quantity,l.amount_cents
           FROM as_claims c LEFT JOIN as_ledger l ON l.claim_id=c.id'''
    ):
        data = json.loads(snapshot)
        if review := data.get('manual_review'):
            if status != 'completed' or kind != 'refund':
                raise ValueError('Manual decision has no completed refund ledger')
            claims[claim_id] = (review['ticket_id'], review['root_ticket_id'], 'customer:'+owner, order_id, line_id,
                                data['product_id'], qty, cents)
    decisions_exist = tickets.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ticket_decisions'").fetchone()
    if decisions_exist:
        for ticket_id, root, claim, outcome, receipt, owner, order_id, sku, status in tickets.execute(
            '''SELECT d.ticket_id,d.root_ticket_id,d.claim_id,d.outcome,d.receipt,t.visitor,t.order_id,t.product_id,t.status
               FROM ticket_decisions d LEFT JOIN tickets t ON t.id=d.ticket_id'''
        ):
            if status != 'resolved':
                raise ValueError('A manual decision refers to a ticket that is not resolved')
            data = json.loads(receipt)
            if (data['ticket_id'], data['claim_id'], data['outcome'], data['root_ticket_id']) != (ticket_id, claim, outcome, root):
                raise ValueError('Manual decision identity mismatch')
            if (data['order_id'], data['product_id']) != (order_id, sku):
                raise ValueError('Manual decision order or SKU mismatch')
            if claim and claims.pop(claim, None) != (ticket_id, root, owner, order_id, data['line_id'], sku,
                                                     data['quantity'], data['amount_cents']):
                raise ValueError('Backup contains an unreconciled manual refund')
    if claims:
        raise ValueError('Backup contains a refund without its manual decision')
