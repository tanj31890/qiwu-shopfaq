"""Run the simulated shop with authenticated compound order reads."""

from pathlib import Path
import re
import runpy
import sys


WORK = Path(__file__).resolve().parent.parent
COMPILED = WORK / 'v133-astra-compiled-source-runtime' / 'shopfaq'
sys.path.insert(0, str(COMPILED))
from commerce_api import CommerceAPI, order_parts_reply


ORDER = r'(?P<order>CO-[0-9]+)'
STATUS = r'(?:现在|目前|已经)?(?:到哪一步(?:了)?|什么状态|订单状态|订单进度|到哪了)'
AMOUNT = r'(?:整[单笔](?:订单)?(?:的)?\s*)?(?:实际(?:上)?付了多少|实付(?:金额)?(?:是多少|多少)?|付了多少钱|付款金额)'
JOIN = r'(?:[，,、；;]\s*(?:和|以及|并且)?|和|以及|还有|并且)'
REQUEST = re.compile(
    rf'(?:我(?:本人)?(?:想|要)?\s*)?(?:请\s*)?(?:帮我\s*)?'
    rf'(?:查(?:一下|查)?|核(?:对|实)?(?:一下)?|看(?:一下|看)?|确认(?:一下)?)?\s*'
    rf'(?:我(?:的|本人)\s*)?(?:这笔\s*)?(?:订单\s*)?{ORDER}\s*(?:的\s*)?'
    rf'(?:{STATUS}\s*{JOIN}\s*{AMOUNT}|{AMOUNT}\s*{JOIN}\s*{STATUS})\s*[。？?！!]?',
    re.IGNORECASE,
)


def install():
    original = CommerceAPI._answer_order

    def answer_order(self, customer, order, question, retired_topics, *, live=True):
        # This entry point receives an already authenticated and date-scoped order.
        target = REQUEST.fullmatch(question.strip())
        if retired_topics or not target or target['order'].upper() != order['id'].upper():
            return original(self, customer, order, question, retired_topics, live=live)

        status = original(self, customer, order, '查询我的订单状态', retired_topics, live=live)
        payment = original(self, customer, order, '核对整单实付金额', retired_topics, live=live)
        status_part = next((p for p in status.get('parts', [status]) if 'status' in p.get('facts', {})), None)
        payment_part = next((p for p in payment.get('parts', [payment])
                             if p.get('facts', {}).get('amount_scope') == 'order'), None)
        if status_part and payment_part and status_part.get('source') == payment_part.get('source'):
            return order_parts_reply([status_part, payment_part])
        return original(self, customer, order, question, retired_topics, live=live)

    CommerceAPI._answer_order = answer_order


if __name__ == '__main__':
    install()
    runpy.run_path(str(WORK / 'v152-sim-combined' / 'host.py'), run_name='__main__')
