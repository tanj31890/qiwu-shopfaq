"""Keep independent inventory and customer requests visible in the same reply."""

from pathlib import Path
import re
import runpy
import sys
from unicodedata import normalize


WORK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WORK / 'v133-astra-compiled-source-runtime/shopfaq'))
from commerce_api import CommerceAPI, PRIVATE_ORDER


CLAUSE_JOIN = re.compile(r'[。?!,;，；！？]+\s*(?:顺便|另外|同时|再)?|(?:顺便|另外|同时)')
ORDER_STATUS = re.compile(
    r'(?:请|麻烦)?(?:帮我)?(?:再)?(?:查(?:一下|查)?|看(?:一下|看)?|核对|确认)?\s*'
    r'(?:我的|我本人(?:的)?|本人(?:的)?)?(?:这笔\s*)?(?:订单\s*)?'
    r'CO-[0-9]+\s*(?:的\s*)?(?:订单\s*)?(?:状态|进度|到哪(?:一步)?了?|什么状态)\s*(?:吗|呢)?',
    re.IGNORECASE,
)
TRANSFER = re.compile(
    r'(?:请|麻烦)?(?:帮我)?(?:能不能|可以)?\s*(?:转(?:接)?|找|联系|接|要)\s*人工(?:客服|服务)?\s*(?:吗|吧)?'
)
STOCK_QUERY = re.compile(
    r'(?:库存|现货|有货|没货|缺货|可售|能买到)\s*(?:吗|呢|多少|怎样|怎么样)?$'
)


def split_requests(text):
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 1200:
        return None
    normalized = normalize('NFKC', text)
    clauses = [value.strip() for value in CLAUSE_JOIN.split(normalized) if value.strip()]
    if len(clauses) != 2:
        return None
    for index, part in enumerate(clauses):
        other = clauses[1 - index]
        if ((ORDER_STATUS.fullmatch(part) or TRANSFER.fullmatch(part)) and STOCK_QUERY.search(other)
                and not PRIVATE_ORDER.search(other)):
            return index, part, other
    return None


def split_parts(reply):
    return reply.get('parts') or [reply]


def mix_private(stock, private, private_index):
    parts = split_parts(stock) + split_parts(private) if private_index else split_parts(private) + split_parts(stock)
    actions = {part['action'] for part in parts}
    return {
        'action': 'clarify' if 'clarify' in actions else 'answer' if 'answer' in actions else 'uncovered',
        'text': '\n\n'.join(part['text'] for part in parts),
        'parts': parts,
        'facts': {},
        'citations': stock.get('citations', []),
        'missing': list(dict.fromkeys(key for part in parts for key in part.get('missing', []))),
        'next_actions': private.get('next_actions') or [part['next_action'] for part in parts if 'next_action' in part],
    }


def install():
    original_answer = CommerceAPI.answer
    original_public = CommerceAPI.public_chat

    def answer(self, customer, body):
        match = split_requests(body.get('question')) if isinstance(body, dict) and 'as_of' not in body else None
        if match is None:
            return original_answer(self, customer, body)
        index, private_question, stock_question = match
        verified = self.inventory.answer(stock_question, {}) if self.inventory is not None else None
        if not verified or verified['action'] != 'answer':
            return original_answer(self, customer, body)
        # The unchanged answer path validates the body, authenticates all active
        # order references and returns its existing 404 for a foreign order.
        private = original_answer(self, customer, dict(body, question=private_question))
        stock = self.stock_chat(stock_question, {})
        return mix_private(stock, private, index)

    def public_chat(self, question, context, history=()):
        match = split_requests(question)
        if match is not None:
            index, transfer, stock_question = match
            if TRANSFER.fullmatch(transfer):
                stock = original_public(self, stock_question, context, history)
                if stock and len(split_parts(stock)) == 1 and split_parts(stock)[0].get('topic') == 'inventory':
                    draft = self.public_shop.resolve([{'role': 'user', 'content': transfer}], {})
                    if draft.get('handoff'):
                        parts = split_parts(stock) + split_parts(draft) if index else split_parts(draft) + split_parts(stock)
                        reply = self.public_shop._reply(parts, stock.get('context', {}).copy())
                        return dict(reply, mode=stock.get('mode', reply.get('mode')))
        return original_public(self, question, context, history)

    CommerceAPI.answer = answer
    CommerceAPI.public_chat = public_chat


if __name__ == '__main__':
    install()
    runpy.run_path(str(WORK / 'v161-runtime/host.py'), run_name='__main__')
