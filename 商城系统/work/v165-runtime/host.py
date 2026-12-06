"""Compose independent storefront, shipment and after-sales inquiries."""
from pathlib import Path
import re
import runpy
import sys
from unicodedata import normalize


WORK = Path(__file__).resolve().parent.parent
PREVIOUS = WORK / 'v163-runtime/host.py'
PREVIOUS_RUNTIME = runpy.run_path(str(PREVIOUS))
CLAUSE_JOIN = PREVIOUS_RUNTIME['CLAUSE_JOIN']
ORDER_STATUS = PREVIOUS_RUNTIME['ORDER_STATUS']
STOCK_QUERY = PREVIOUS_RUNTIME['STOCK_QUERY']
TRANSFER = PREVIOUS_RUNTIME['TRANSFER']
split_parts = PREVIOUS_RUNTIME['split_parts']

from commerce_api import CLAIM_STATUS, CommerceAPI, CommerceError, PRIVATE_ORDER, claim_kind, exact_keys
from commerce_mixed_authority import MixedAuthority, REPORTED, SECRET, SIGNED, transaction
from inquiry_parts import active_customer_text


AFTER_SALES = re.compile(
    r'(?:请|麻烦)?(?:帮我)?(?:再)?(?:查询|查一下|查查|查看|查|看一下|看看|看|核对|确认)?\s*'
    r'(?:我(?:本人)?的\s*)?(?:CO-[0-9]+\s*(?:订单\s*)?(?:的\s*)?)?'
    r'(?:(?P<day>当前|现在|今天|昨天|前天)\s*(?:的\s*)?)?'
    r'(?P<topic>售后|退货|换货|退款)(?:申请|单)?\s*(?:的\s*)?'
    r'(?:(?:申请(?:编号|号)\s*)?(?P<leading_id>[a-f0-9]{32})\s*(?:的\s*)?)?'
    r'(?:状态|进度|到哪(?:一步)?了?)\s*(?:吗|呢)?'
    r'(?:\s+(?:申请(?:编号|号)\s*)?(?P<trailing_id>[a-f0-9]{32}))?',
    re.IGNORECASE,
)
SELECTED_ORDER_STATUS = re.compile(
    r'(?:请|麻烦)?(?:帮我)?(?:查一下|查询|查|查看|看一下|看)?\s*(?:我(?:本人)?的|这笔)?'
    r'订单(?:的)?(?:状态|进度|到哪(?:一步)?了?)\s*(?:吗|呢)?'
)
SHIPMENT_REQUEST = r'(?:查一下|查询|查看|查查|查|看一下|看看|看|核对|确认)'
SHIPMENT_TARGET = (
    r'(?:我(?:本人)?的\s*)?'
    r'(?:(?:CO-[0-9]+\s*(?:订单\s*)?|我?这(?:一|笔)?(?:订单|单)\s*)(?:的\s*)?)?'
    r'(?:(?:现在|目前|当前)\s*(?:的\s*)?)?'
)
SHIPMENT_SUBJECT = r'(?:包裹物流|物流|快递|包裹|运单)'
SHIPMENT_STATE = (
    r'\s*(?:的\s*)?(?:(?:进度|状态|轨迹)(?:如何|怎么样)?|到(?:哪(?:儿|里)?|什么地方)(?:一步|一站)?了?|'
    r'走到哪(?:儿|里)?了?|签收了?|送到了?|发出了吗|发货了吗)'
)
SHIPMENT_READ = re.compile(
    r'(?:请|麻烦)?(?:帮忙|帮我)?(?:再)?\s*'
    rf'(?:{SHIPMENT_REQUEST}\s*{SHIPMENT_TARGET}{SHIPMENT_SUBJECT}'
    rf'(?:{SHIPMENT_STATE}|\s+(?:DEMO|PK)-[A-Z0-9-]+)?'
    rf'|{SHIPMENT_TARGET}{SHIPMENT_SUBJECT}{SHIPMENT_STATE})\s*(?:吗|呢)?',
    re.IGNORECASE,
)


def read_parts(question):
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1200:
        return None
    text = normalize('NFKC', question)
    if REPORTED.search(text) or SECRET.search(text) or SIGNED.search(text) or active_customer_text(text) != text:
        return None
    clauses = [clause.strip() for clause in CLAUSE_JOIN.split(text) if clause.strip()]
    if not 2 <= len(clauses) <= 4:
        return None
    parts = {}
    for clause in clauses:
        if AFTER_SALES.fullmatch(clause):
            kind = 'after_sales'
        elif SHIPMENT_READ.fullmatch(clause):
            kind = 'shipping'
        elif ORDER_STATUS.fullmatch(clause) or SELECTED_ORDER_STATUS.fullmatch(clause):
            kind = 'order'
        elif TRANSFER.fullmatch(clause):
            kind = 'transfer'
        elif STOCK_QUERY.search(clause) and not (PRIVATE_ORDER.search(clause) or transaction(clause)):
            kind = 'inventory'
        else:
            return None
        if kind in parts:
            return None
        parts[kind] = clause
    if 'after_sales' in parts or ('shipping' in parts and parts.keys() & {'inventory', 'transfer'}):
        return parts
    return None


def inventory_part(reply):
    if reply:
        parts = split_parts(reply)
        if len(parts) == 1 and parts[0].get('topic') == 'inventory':
            return parts[0]
    return None


def customer_reply(parts):
    actions = {item['action'] for item in parts}
    return {
        'action': 'clarify' if 'clarify' in actions else 'answer' if 'answer' in actions else 'uncovered',
        'text': '\n\n'.join(item['text'] for item in parts),
        'parts': parts,
        'facts': {},
        'citations': [citation for item in parts for citation in item.get('citations', [])],
        'missing': list(dict.fromkeys(key for item in parts for key in item.get('missing', []))),
        'next_actions': [item['next_action'] for item in parts if 'next_action' in item],
    }


def after_sales_reply(commerce, original_answer, customer, body, order_id):
    match = AFTER_SALES.fullmatch(body['question'])
    if not order_id:
        return {'topic': 'after_sales', 'action': 'clarify',
                'text': '请选择当前账户中要核对售后状态的订单。', 'missing': ['order_id']}
    if match['day'] in {'昨天', '前天'}:
        return {'topic': 'after_sales', 'action': 'uncovered',
                'text': '当前可核对售后申请的最新记录。此日期的售后状态缺少可查快照。'}
    ids = {value.lower() for value in (match['leading_id'], match['trailing_id']) if value}
    if len(ids) > 1:
        return {'topic': 'after_sales', 'action': 'clarify',
                'text': '请明确要核对的一份售后申请。', 'missing': ['claim_id']}
    identifier = next(iter(ids), None)
    query = f"查 {order_id} 的{match['topic']}申请进度"
    if identifier and identifier.isdigit():
        # The general chat scanner reserves digits-only input for other types
        # of records. Here the entire match already scoped it to a claim.
        kind = claim_kind(query)
        claims = [claim for claim in commerce.claims.for_order(customer, order_id)
                  if claim['id'] == identifier and (not kind or claim['kind'] == kind)]
        text = ('此售后申请' + CLAIM_STATUS[claims[0]['status']] + '。'
                if claims else '所问范围内暂无售后申请记录。')
        return {'topic': 'after_sales', 'action': 'answer', 'text': text,
                'source': {'kind': 'customer_order', 'id': order_id, 'as_of': commerce.catalog.shop.as_of},
                'facts': {'claims': claims}}
    if identifier:
        query += ' ' + identifier
    return original_answer(commerce, customer, dict(body, question=query, order_id=order_id))


def install():
    original_answer = CommerceAPI.answer
    original_public_chat = CommerceAPI.public_chat
    original_public_request = MixedAuthority.public_request

    def answer(self, customer, body):
        parts = read_parts(body.get('question')) if isinstance(body, dict) and 'as_of' not in body else None
        if not parts:
            return original_answer(self, customer, body)
        exact_keys(body, ('question',), ('order_id', 'product_id', 'slots'))
        selected = body.get('order_id')
        if isinstance(selected, str):
            selected = normalize('NFKC', selected)
        if selected is not None and (not isinstance(selected, str) or not PRIVATE_ORDER.fullmatch(selected)):
            raise CommerceError(400, 'invalid_order_id', '请选择有效的订单编号。')
        ids = {item.upper() for item in PRIVATE_ORDER.findall(normalize('NFKC', body['question']))}
        if selected is not None:
            ids.add(selected.upper())
        # Authorize all active references before returning any component.
        for order_id in sorted(ids):
            self.catalog.get_order(customer, order_id)
        if len(ids) > 1:
            return {'action': 'clarify', 'text': '请选择同一笔订单后再逐项核对记录。', 'missing': ['order_id']}
        order_id = next(iter(ids), None)
        results = {}
        if 'inventory' in parts:
            stock = self.stock_chat(parts['inventory'], {'guidance_product_id': body.get('product_id')})
            results['inventory'] = inventory_part(stock)
            if results['inventory'] is None:
                return original_answer(self, customer, body)
        for kind, question in parts.items():
            if kind == 'inventory':
                continue
            if kind == 'after_sales':
                results[kind] = after_sales_reply(self, original_answer, customer, dict(body, question=question), order_id)
            else:
                results[kind] = original_answer(self, customer, dict(body, question=question, order_id=order_id))
        return customer_reply([part for key in parts for part in split_parts(results[key])])

    def public_compound(commerce, question, context, history):
        parts = read_parts(question)
        if not parts or any(SECRET.search(row['content']) or SIGNED.search(row['content']) for row in history):
            return None
        shop = commerce.public_shop
        results = {}
        if 'inventory' in parts:
            if any(transaction(row['content']) for row in history):
                history = ()
                context = {key: value for key, value in context.items() if key == 'as_of'}
            stock = commerce.public_chat(parts['inventory'], context, history)
            results['inventory'] = inventory_part(stock)
            if results['inventory'] is None:
                return None
            context = stock.get('context', {}).copy()
        else:
            context = {}
        for kind in ('order', 'shipping', 'after_sales'):
            if kind in parts:
                result = MixedAuthority.authorization_required(parts[kind])
                results[kind] = dict(result, topic=kind)
        if 'transfer' in parts:
            draft = shop.resolve([{'role': 'user', 'content': parts['transfer']}], {})
            if not draft.get('handoff'):
                return None
            results['transfer'] = split_parts(draft)[0]
        reply = shop._reply([results[kind] for kind in parts], context)
        return dict(reply, mode={'generator': 'rules', 'reranker': 'none'})

    def public_chat(self, question, context, history=()):
        return public_compound(self, question, context, history) or original_public_chat(self, question, context, history)

    def public_request(self, route, payload, *, verified_page_sku=None):
        if route == '/api/chat' and verified_page_sku is None:
            *history, turn = payload['messages']
            if turn['role'] == 'user':
                reply = public_compound(self.commerce, turn['content'], payload.get('context', {}), history)
                if reply is not None:
                    return reply
        return original_public_request(self, route, payload, verified_page_sku=verified_page_sku)

    CommerceAPI.answer = answer
    CommerceAPI.public_chat = public_chat
    MixedAuthority.public_request = public_request


if __name__ == '__main__':
    install()
    runpy.run_path(str(PREVIOUS), run_name='__main__')
