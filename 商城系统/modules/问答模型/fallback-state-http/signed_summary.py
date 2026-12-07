"""Project a two-field, whole-order summary from an already authorized read snapshot."""
import re

from commerce_api import (CommerceAPI, ITEM_SCOPE, ORDER_LINE, ORDER_SKU, PAYMENT_FRAME_WORDS,
                          PRIVATE_ORDER, order_parts_reply, purchase_payment)


STATUS = re.compile(r'状态|进度|进展|阶段|到(?:了)?哪一步|处理到哪')
PAID = re.compile(r'实付|已付|付款|支付|付了|实际[^，,。？！?]{0,3}付|实际花')
WHOLE = re.compile(r'订单|[整全这那本该]一?[笔张]?单|整笔|整张|总共|一共|合计|总计|总额|总金额')
OTHER = re.compile(r'商品行|每件|明细|快递|包裹|运费|退[换货款]|优惠|折扣|赔|发票|净额|余额|银行卡|扣款|预计|假[如设]|如果|撤回|别查|不查|不问|取消|改(?:价|为)|未付|应付|预付|尾款|补款|欠款|每笔|分别多少钱')
FRAME = re.compile(r'顺带|顺便|另外|同时|以及|还有|再告诉我|告诉我|一并|一起|再查|查下|目前|现在|当前|这份|'
                   r'到(?:了)?哪(?:个|一)?(?:步|阶段)|处于|进行到|进展到|处理到|状态|进度|进展|阶段|怎么样|是什么|什么|如何|'
                   r'合起来|总金额|实际花|实际|已付|记录里|记录中|记录|合计|共计|总计|显示|写的|看一下|再看|询问|'
                   r'[和与及并也再把将下给为是就说请均、:：;；]')


def summary_request(shop, text):
    if not STATUS.search(text) or not PAID.search(text) or OTHER.search(text):
        return False
    if not (WHOLE.search(text) or PRIVATE_ORDER.search(text)):
        return False
    if ITEM_SCOPE.search(text) or ORDER_LINE.search(text) or ORDER_SKU.search(text) or shop._product_mentions(text):
        return False
    if any(p['category'] in text for p in shop.products.values()):
        return False
    # A fully consumed conjunction precludes silently dropping an extra field,
    # account, named item, modified time, exclusion, refund, or write request.
    residue = FRAME.sub('',PRIVATE_ORDER.sub('',text))
    return not PAYMENT_FRAME_WORDS.sub('',residue).strip()


def install():
    original = CommerceAPI._answer_order

    def answer(self, customer, order, question, retired_topics, *, live=True):
        ordinary = original(self,customer,order,question,retired_topics,live=live)
        if retired_topics or not summary_request(self.public_shop,question):
            return ordinary
        parts = ordinary.get('parts') or [ordinary]
        if any(p.get('next_action') or p.get('action') not in ('answer','clarify') or
               p.get('action')=='clarify' and p.get('missing')!=['amount_scope'] for p in parts):
            return ordinary
        if isinstance(ordinary.get('facts'),dict) and {'status','paid_cents'}<=ordinary['facts'].keys():
            return ordinary
        if (type(order.get('paid_cents')) is not int or order['paid_cents']<0 or type(order.get('paid')) is not bool
                or not isinstance(order.get('status'),str) or not order['status']):
            return ordinary
        # CommerceAPI.answer has resolved and ownership-checked every order ID.
        # Both canonically scoped reads use this same as-of snapshot. No second
        # database query, token, customer-supplied amount, or default account.
        status = original(self,customer,order,'这笔订单目前的状态是什么？',(),live=live)
        source = status.get('source',{})
        if (status.get('action')!='answer' or source.get('kind')!='customer_order' or source.get('id')!=order['id']
                or status.get('facts',{}).get('status')!=order['status']):
            return ordinary
        text, facts, missing = purchase_payment(self.public_shop,order,'整单实付总额')
        if missing or not facts or facts.get('amount_scope')!='order' or facts.get('paid_cents')!=order['paid_cents']:
            return ordinary
        payment = dict(topic='payment',action='answer',source=source,facts=facts,text=text)
        ordered = [status,payment] if STATUS.search(question).start()<PAID.search(question).start() else [payment,status]
        return order_parts_reply(ordered)

    CommerceAPI._answer_order = answer
