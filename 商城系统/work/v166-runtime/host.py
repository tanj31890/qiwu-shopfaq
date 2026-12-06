"""Keep independent manufacturer and storefront inventories in their own scopes."""
from pathlib import Path
import re
import runpy
import sys
from unicodedata import normalize


WORK = Path(__file__).resolve().parent.parent
PREVIOUS = WORK / 'v165-runtime/host.py'
runtime = runpy.run_path(str(PREVIOUS))

from commerce_api import CommerceAPI, CommerceError, PRIVATE_ORDER, exact_keys
from commerce_mixed_authority import REPORTED, SECRET, SIGNED, transaction
from inquiry_parts import active_customer_text
from product_guidance import norm


# Strong separators mark independent questions. Commas can introduce a
# condition or identify the intended variant inside one of the questions.
QUESTION_BREAK = re.compile(r'[。；;！？?!]+\s*(?:顺便|另外|同时|再)?')


def request_parts(commerce, question):
    authority = commerce.mixed_authority
    if not authority or not isinstance(question, str) or not 1 <= len(question.strip()) <= 1200:
        return None
    text = normalize('NFKC', question)
    if REPORTED.search(text) or SECRET.search(text) or SIGNED.search(text) or active_customer_text(text) != text:
        return None
    parts = [part.strip() for part in QUESTION_BREAK.split(text) if part.strip()]
    if len(parts) != 2 or any(transaction(part) for part in parts):
        return None
    stock_indexes = [i for i, part in enumerate(parts) if runtime['STOCK_QUERY'].search(part)]
    if len(stock_indexes) != 1:
        return None
    stock_index = stock_indexes[0]
    specification = parts[1 - stock_index]
    catalogue = authority.catalogue
    mentions = catalogue._dialogue_mentions(norm(specification))
    if len(mentions) != 1 or len(mentions[0][2]) != 1 or not catalogue.accepts(specification, {}):
        return None
    if catalogue._dialogue_mentions(norm(parts[stock_index])):
        return None
    return stock_index, parts[stock_index], specification, next(iter(mentions[0][2]))


def compose(commerce, plan, stock_context):
    stock_index, stock_question, spec_question, model = plan
    stock = commerce.stock_chat(stock_question, stock_context)
    inventory = runtime['inventory_part'](stock)
    if inventory is None:
        return None
    spec = commerce.mixed_authority.public_part(spec_question, [])
    if (spec is None or spec.get('action') != 'answer' or spec.get('topic') != 'public_specification' or
            spec.get('facts', {}).get('public_product_id') != model):
        return None
    refs = spec.get('citations', [])
    if not refs or any(commerce.public_catalog.docs.get(ref['id'][7:], {}).get('product_id') != model
                       for ref in refs):
        return None
    parts = [inventory, spec] if stock_index == 0 else [spec, inventory]
    return parts, stock['context']


def install():
    sys.path.insert(0, str(WORK / 'v140-commerce-context'))
    import web_overlay

    original_answer = CommerceAPI.answer
    original_enable = web_overlay.enable

    def answer(self, customer, body):
        if not isinstance(body, dict) or 'as_of' in body:
            return original_answer(self, customer, body)
        plan = request_parts(self, body.get('question'))
        if plan is None:
            return original_answer(self, customer, body)
        exact_keys(body, ('question',), ('order_id', 'product_id', 'slots'))
        if body.get('order_id') is not None:
            identifier = body['order_id']
            if isinstance(identifier, str):
                identifier = normalize('NFKC', identifier)
            if not isinstance(identifier, str) or not PRIVATE_ORDER.fullmatch(identifier):
                raise CommerceError(400, 'invalid_order_id', '请选择有效的订单编号。')
            self.catalog.get_order(customer, identifier.upper())
        composed = compose(self, plan, {'guidance_product_id': body.get('product_id')})
        return runtime['customer_reply'](composed[0]) if composed else original_answer(self, customer, body)

    def enable(server, site, finalize):
        def final(judge, commerce, route, payload, ordinary, page_sku):
            if not commerce or page_sku is not None:
                return finalize(judge, commerce, route, payload, ordinary, page_sku)
            if route == '/api/chat':
                messages = payload['messages']
                question = messages[0]['content'] if len(messages) == 1 and messages[0]['role'] == 'user' else None
            elif route == '/api/commerce/knowledge' and not payload.get('history') and 'variant' not in payload:
                question = payload['question']
            else:
                question = None
            plan = request_parts(commerce, question)
            if plan is not None:
                stock_context = {key: value for key, value in payload.get('context', {}).items()
                                 if key in ('as_of', 'product_id', 'guidance_product_id')}
                if composed := compose(commerce, plan, stock_context):
                    parts, stock_state = composed
                    reply = commerce.public_shop._reply(parts, stock_state.copy())
                    reply.update(mode={'generator': 'rules', 'reranker': 'none'})
                    if route == '/api/commerce/knowledge':
                        reply.update(decision='multi_scope', strategy='rules')
                    return reply
            return finalize(judge, commerce, route, payload, ordinary, page_sku)

        return original_enable(server, site, final)

    CommerceAPI.answer = answer
    web_overlay.enable = enable


if __name__ == '__main__':
    install()
    runpy.run_path(str(PREVIOUS), run_name='__main__')
