"""Keep only the affirmed size in an explicit, local inventory correction."""

import re
from commerce_inventory import STOCK, VARIANT


SIZE = VARIANT.pattern
SEPARATOR = r'\s*[,，。；;?？!！、]\s*'
NEGATED_SIZE = re.compile(
    rf'(?:不是|并非|不查|别查|不要查)\s*{SIZE}{SEPARATOR}(?:只|仅|改|再)?查\s*(?={SIZE})',
    re.IGNORECASE,
)
RESTATED_SIZE = re.compile(
    rf'(?P<old>{SIZE})(?P<stock>[^,，。；;?？!！、]{{0,20}}(?:库存|现货|还有货|有货)[^,，。；;?？!！、]{{0,12}})'
    rf'{SEPARATOR}(?:说错了|我说错了|更正(?:一下)?|改口){SEPARATOR}(?:只|仅|改|再)?查\s*(?P<new>{SIZE})',
    re.IGNORECASE,
)
CHANGED_SIZE = re.compile(rf'{SIZE}\s*改(?:为查|成查|查)\s*(?={SIZE})', re.IGNORECASE)
TRANSACTION = re.compile(r'订单|退款|退货|换货|售后|包裹|快递|发票|实付|付款|运费')


def active_stock_question(question):
    if not STOCK.search(question):
        return question

    def restate(match):
        # Retain all time and availability wording from the original request.
        if TRANSACTION.search(match['stock']):
            return match[0]
        return f"{match['new']}{match['stock']}"

    question = RESTATED_SIZE.sub(restate, question)
    question = NEGATED_SIZE.sub('', question)
    return CHANGED_SIZE.sub('', question)
