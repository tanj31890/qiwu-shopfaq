"""Compose up to three independent stock, order status, and transfer requests."""
from pathlib import Path
import runpy
import sys
from unicodedata import normalize

WORK = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(WORK / 'v162-runtime'), str(WORK / 'v133-astra-compiled-source-runtime/shopfaq')]
from host import CLAUSE_JOIN, ORDER_STATUS, STOCK_QUERY, TRANSFER, split_parts
from commerce_api import CommerceAPI, PRIVATE_ORDER
from commerce_mixed_authority import MixedAuthority, REPORTED, SECRET, SIGNED, transaction
from inquiry_parts import active_customer_text


def request_parts(question):
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1200:
        return None
    text = normalize('NFKC', question)
    if REPORTED.search(text) or SECRET.search(text) or SIGNED.search(text) or active_customer_text(text) != text:
        return None
    clauses = [clause.strip() for clause in CLAUSE_JOIN.split(text) if clause.strip()]
    if len(clauses) not in (2, 3):
        return None
    parts = {}
    for clause in clauses:
        if ORDER_STATUS.fullmatch(clause):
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
    return parts if 'inventory' in parts else None


def customer_reply(parts, results):
    ordered = [item for kind in parts for item in split_parts(results[kind])]
    actions = {item['action'] for item in ordered}
    return {
        'action': 'clarify' if 'clarify' in actions else 'answer' if 'answer' in actions else 'uncovered',
        'text': '\n\n'.join(item['text'] for item in ordered),
        'parts': ordered,
        'facts': {},
        'citations': results['inventory']['citations'],
        'missing': list(dict.fromkeys(key for item in ordered for key in item.get('missing', []))),
        'next_actions': [action for key in ('order', 'transfer') for action in results.get(key, {}).get('next_actions', [])]
                        or [item['next_action'] for item in ordered if 'next_action' in item],
    }


def install():
    original_answer = CommerceAPI.answer
    original_public_chat = CommerceAPI.public_chat
    original_public_request = MixedAuthority.public_request

    def answer(self, customer, body):
        parts = request_parts(body.get('question')) if isinstance(body, dict) and 'as_of' not in body else None
        if parts is None:
            return original_answer(self, customer, body)
        results = {}
        order_id = body.get('order_id')
        if 'order' in parts:
            order = original_answer(self, customer, dict(body, question=parts['order']))
            results['order'] = order
            if 'transfer' in parts:
                # Bind the draft only after a successful single-order read. The
                # original path has already verified the explicit and selected IDs.
                source = order.get('source', {})
                if order['action'] != 'answer' or source.get('kind') != 'customer_order':
                    return original_answer(self, customer, body)
                order_id = source['id']
        if 'transfer' in parts:
            transfer_body = dict(body, question=parts['transfer'])
            if order_id is not None:
                transfer_body['order_id'] = order_id
            results['transfer'] = original_answer(self, customer, transfer_body)
        stock = self.stock_chat(parts['inventory'], {'guidance_product_id': body.get('product_id')})
        if not stock or len(split_parts(stock)) != 1 or split_parts(stock)[0].get('topic') != 'inventory':
            return original_answer(self, customer, body)
        results['inventory'] = stock
        return customer_reply(parts, results)

    def public_compound(commerce, question, context, history):
        parts = request_parts(question)
        if not parts or any(SECRET.search(row['content']) or SIGNED.search(row['content']) for row in history):
            return None
        # A private turn cannot supply the subject of a public stock read.
        if any(transaction(row['content']) for row in history):
            history = ()
            context = {key: value for key, value in context.items() if key == 'as_of'}
        stock = commerce.public_chat(parts['inventory'], context, history)
        if not stock or len(split_parts(stock)) != 1 or split_parts(stock)[0].get('topic') != 'inventory':
            return None
        shop = commerce.public_shop
        results = {'inventory': split_parts(stock)}
        if 'order' in parts:
            results['order'] = [MixedAuthority.authorization_required(parts['order'])]
        if 'transfer' in parts:
            draft = shop.resolve([{'role': 'user', 'content': parts['transfer']}], {})
            if not draft.get('handoff'):
                return None
            results['transfer'] = split_parts(draft)
        reply = shop._reply([item for kind in parts for item in results[kind]], stock.get('context', {}).copy())
        return dict(reply, mode=stock['mode'])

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
    runpy.run_path(str(WORK / 'v162-runtime/host.py'), run_name='__main__')

