"""Classify which record a single live shipping/refund question asks to consult."""
from dataclasses import dataclass
import re
from inquiry_parts import (ORDER_REFERENCE, PERSONAL_ORDER, REFUND_MONEY,
                           REFUND_RECEIPT, active_customer_text)


@dataclass(frozen=True)
class TransactionTarget:
    scope: str
    topic: str
    target_span: tuple[int,int]
    event_span: tuple[int,int]


# A demonstrative, possessive or accomplished purchase identifies an instance.
# A first-person speech verb ("我想知道") alone has no such interpretation.
ORDER_NOUN=r"(?:订单|单子?|包裹|快递|退件|退款|运单)"
POINT=r"(?:[这那](?:一)?[笔张个件只票批份]?|[本该])"
PERSON=r"(?:我(?:们|自己)?|本人)"
BOUGHT=r"(?:付(?:过|了)?款|下(?:过|了)?单|下的|买(?:过|了|的)|订(?:过|了|的)|退(?:过|了|的)|申请(?:了|的)?)"
INSTANCE=re.compile(rf"{PERSON}(?:的)?(?:{POINT})?{ORDER_NOUN}|{POINT}{ORDER_NOUN}|"
                    rf"{PERSON}(?:刚才|刚刚|昨天|先前|上次|已经|之前)?{BOUGHT}(?:的)?(?:{POINT})?(?:单|包裹|退件|货|款)|"
                    rf"{PERSON}(?:的)?[这那](?:一)?(?:只|件|个|份|笔|箱|票)(?:[\u3400-\u9fff]{{1,6}}?)(?=有没|是不是|是否|已经|到底|现在|何时|什么时|几时|到哪|发|寄|送|退|跟|和)")
PAST_PURCHASE=re.compile(rf"{PERSON}(?:们)?(?:昨天|前天|刚刚|刚才|已经|早就|上周|之前|上次)?(?:下(?:过|了)单|下单了|付(?:过|了)款|付完款|付款了|申请了退款|已申请退款|寄回了退件)")
SHIP=re.compile(r"发货|发出|寄出|寄走|出库|揽(?:收|件)|取件|交(?:给|到)(?:了)?(?:快递|承运)|承运|运单|派(?:送|件)|"
                r"配送|签收|发运|物流|到货|送[达到了]|合(?:并)?寄|合包|同(?:一)?包|分包|包裹")
REFUND=re.compile(REFUND_MONEY.pattern+"|"+REFUND_RECEIPT.pattern+r"|退款|退回(?:货)?款|返款")
QUERY=re.compile(r"\?|？|(?:请|帮我|能否|麻烦|想)(?:帮我)?(?:看|查|核对|确认)|有没有|是否|是不是|了没|没[有吗]|"
                 r"吗|么|哪|什么时候|何时|几时|多[久少]|时间|状态|进度|单号|记录|结果")
POLICY_WINDOW=re.compile(r"多久|多长|几(?:个)?(?:天|小时|工作日)|多少(?:天|小时)|什么时候|何时|几时|时[限效间]|期限|政策|规则|规定")
DISPATCH=re.compile(r"发货|发出|发运|寄出|寄走")
ARRIVAL=re.compile(r"送达|到货|签收|送到|派送|到手|收货")
REIMBURSEMENT=re.compile(REFUND_RECEIPT.pattern+r"|退回(?:款项|货款)|原路退(?:款|回)")
GENERIC=re.compile(r"一般|通常|往常|正常(?:情况|来说|要|是|会)|按(?:照)?(?:你们|店里|店铺|商城)?(?:的)?(?:规定|规则|政策)|"
                   r"(?:规则|政策|标准时效|承诺时效|发货时限|退款时限|工作日内)")
HYPOTHETICAL=re.compile(r"如果|假如|假设|要是|比如|举例|打个比方|倘若|假定")
REPORTED=re.compile(r"[“”「」『』\"]|(?:别人|朋友|同事|对方)(?:在)?(?:说|问|提到|举例)")
RETIRE=re.compile(r"(?:不(?:是要|是想|是|再|用|想)?(?:问|查|看|核对)|不用管|先不管|撤回|不讨论)[^，,。；;？?]{0,20}$")

def transaction_target(text, history=()):
    """Return a selector for one original clause. Authorization is evaluated elsewhere."""
    if not isinstance(text,str):return None
    live=active_customer_text(text).strip()
    if not live or any(c in live.rstrip("。?!？！；; ") for c in "。?!？！；;"):return None
    event=REFUND.search(live) or SHIP.search(live)
    if not event or not (QUERY.search(live) or POLICY_WINDOW.search(live)):return None
    topic="refund" if REFUND.search(live) else "shipping"
    generic=GENERIC.search(live);target=ORDER_REFERENCE.search(live) or PERSONAL_ORDER.search(live) or INSTANCE.search(live)
    if HYPOTHETICAL.search(live) or REPORTED.search(live) or RETIRE.search(live[:event.start()]):
        if not generic:return None
        target=None
    start=text.find(live)
    if start<0:return None
    def witness(m):return (start+m.start(),start+m.end())
    if generic:
        return TransactionTarget("policy",topic,witness(generic),witness(event))
    if target:return TransactionTarget("order_record",topic,witness(target),witness(event))
    if history:
        # Only a fresh, unambiguous declaration by the buyer can ground a
        # follow-up. Never mine an order number or SKU from a previous reply.
        previous=next((m["content"] for m in reversed(history) if m["role"]=="user"),"").strip()
        if (PAST_PURCHASE.search(previous) and not QUERY.search(previous) and not GENERIC.search(previous)
                and not HYPOTHETICAL.search(previous) and not REPORTED.search(previous)
                and active_customer_text(previous).strip()==previous and not RETIRE.search(previous)):
            return TransactionTarget("order_record",topic,(-1,-1),witness(event))
    return None

def published_time_rule(topic,text):
    """The store records dispatch delay and post-approval reimbursement delay only."""
    if not POLICY_WINDOW.search(text):return False
    if topic=="shipping":
        return bool(DISPATCH.search(text) and not ARRIVAL.search(text))
    return bool(REIMBURSEMENT.search(text) or REFUND.search(text) and not re.search(r"审核|审批|受理|退件|寄回|验收",text))
