"""Resolve focused size follow-ups against the prior simulated stock listing."""

from pathlib import Path
import re
import runpy
import sys


WORK = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(WORK / 'v160-runtime'), str(WORK / 'v133-astra-compiled-source-runtime/shopfaq')]
from commerce_api import CommerceAPI
from commerce_inventory import VARIANT
from inquiry_parts import active_customer_text
from stock_correction import active_stock_question


SIZE = VARIANT.pattern
SIZE_FOLLOWUP = re.compile(
    rf'(?:我)?(?:(?:说错了|更正一下|更正|改口)[，,。；;！!\s]*)?'
    rf'(?:(?:不是|并非|不查|别查|不要查)\s*{SIZE}\s*[，,。；;]\s*)?'
    rf'(?:(?:只查|仅查|改查|再查|查查|查一下|查|换成|换到|改成|改为|那|还有)\s*)?'
    rf'(?P<sizes>{SIZE}(?:\s*(?:和|以及|、)\s*{SIZE})?)\s*'
    rf'(?:(?:现在|目前)\s*)?(?:都\s*)?'
    rf'(?:库存|现货|有货|还有货|有没有货|没货|缺货|(?:有|还有|有没有)(?:库存|现货))?'
    rf'\s*(?:呢|吗|怎么样|多少)?\s*[。？?！!]*',
    re.IGNORECASE,
)
RETIRED_STOCK = re.compile(
    r'(?:库存|现货)(?:问题|的事)?\s*(?:不用|不必|先不|不再|别|不想)\s*(?:查|问|看|核对)'
    r'|(?:不用|不必|先不|不再|别|不想)\s*(?:查|问|看|核对)[^，,。；;？！?!]{0,24}(?:库存|现货)'
)


def followup_stock_question(inventory, question, context, history):
    current = SIZE_FOLLOWUP.fullmatch(question.strip())
    if inventory is None or current is None:
        return question

    # Only a contiguous stock discussion can supply the missing product.
    for turn in reversed(history[-8:]):
        if turn['role'] != 'user':
            continue
        previous = turn['content'].strip()
        if SIZE_FOLLOWUP.fullmatch(previous):
            continue
        active = active_stock_question(active_customer_text(previous))
        if RETIRED_STOCK.search(active):
            break
        established = inventory.answer(active, {})
        if not established or established['action'] != 'answer':
            break
        product_id = established['facts']['inventory_product_id']
        if any(context.get(key) not in (None, product_id)
               for key in ('product_id', 'guidance_product_id', 'public_product_id', 'knowledge_product_id')):
            break
        # Query only the affirmed sizes through the ordinary inventory path.
        return f"{product_id} {current['sizes']}库存？"
    return question


if __name__ == '__main__':
    original_public_chat = CommerceAPI.public_chat

    def public_chat(self, question, context, history=()):
        question = followup_stock_question(self.inventory, question, context, history)
        return original_public_chat(self, question, context, history)

    CommerceAPI.public_chat = public_chat
    runpy.run_path(str(WORK / 'v160-runtime/host.py'), run_name='__main__')
