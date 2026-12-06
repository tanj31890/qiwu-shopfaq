"""Guide anonymous, explicit own-order refund status reads to account orders."""
import re

from authority_route import PUBLIC, SIGNED, requests
from catalogue_candidate_plan import SECRET
from commerce_mixed_authority import MixedAuthority
from inquiry_parts import ORDER_REFERENCE

OWNER = re.compile(r"我(?:本人|自己)?(?:的|这|那|下的|买的|之前买的)?(?:这|那|一)?(?:笔|张|个)?(?:订单|单子)|我(?:的|这|那)(?:一)?单|我(?:的|这|那)(?:一)?笔(?:订单|退款)|本人(?:的|这|那)?(?:一)?(?:笔)?订单")
REFUND = re.compile(r"退款|退的钱|退回的款|退回的这笔钱")
STATUS = re.compile(r"进度|状态|[到入]账(?:了没|了吗|没有|没|了吗|情况)?|到帐|退到哪|退好了?吗|退了没|退了吗|处理到|有没有退回|退回来了?吗|退回了没|退回没")
THIRD_PARTY = re.compile(r"(?:他|她|他们|她们|别人|他人|朋友|同事|对方)(?:自己)?(?:的|这|那)?(?:一)?(?:笔|张|个)?(?:订单|单子|单|退款)")
REFUND_READ = re.compile(r"是否.{0,8}退款|(?:有没(?:有)?|是否有).{0,8}退款|查|核实|看|确认")
GENERAL_OR_MIXED = re.compile(
    r"政策|规则|一般|通常|普遍|时效|多久到账|几(?:个工作)?天|顺便|另外|分别|并且|以及|"
    r"物流|快递|运费|规格|尺寸|库存|保修|帮.{0,8}申请退款|撤回|取消申请"
)
PAGE_CONTEXT = re.compile(
    r"(?:只(?:凭|靠)|我(?:现在|刚才)?(?:在|从)|(?:现在|刚才)?(?:从|在))"
    r"[^，,。！？!?；;]{0,20}?(?:商品页|产品页)(?:里|上|进入|点进来|进来的)?(?=[，,。！？!?；;])"
)
EXCLUDE = re.compile(
    r"政策|规则|一般|通常|普遍|所有订单|时效|多久到账|多长时间|几(?:个工作)?天|"
    r"他人|别人|朋友|同事|家人|我妈|我爸|我妻|我夫|我哥|我姐|对方|代查|替人|"
    r"顺便|另外|同时|并且|以及|分别|还想|再问|再查|"
    r"物流|运费|快递|实付|总额|金额|多少钱|地址|库存|保修|什么型号|尺寸|参数|规格|"
    r"帮我(?:申请|发起|提交|办理|取消|改|撤回|催|加急)|"
    r"(?:我要|我想|请你|请帮忙|如何|怎么|能不能|可以)(?:现在|马上|直接|帮我)?(?:申请|发起|提交|办理|取消|撤回|退款|退货)|"
    r"退货申请|补差价|赔偿|退款到哪里|退到哪张"
)


def guide(commerce, route, payload, ordinary):
    if route not in ("/api/chat", "/api/commerce/knowledge"):
        return ordinary
    context = payload.get("context") or {}
    if not isinstance(context, dict) or any(value is not None for key,value in context.items()
            if key not in {"as_of", "pending", "public_product_id"}):
        return ordinary
    if any(payload.get(k) is not None for k in ("order_id", "authorization", "variant")):
        return ordinary
    messages = payload.get("messages") or [] if route == "/api/chat" else [
        *payload.get("history", []), {"role":"user","content":payload.get("question","")}
    ]
    if not messages or messages[-1].get("role") != "user":
        return ordinary
    text = messages[-1].get("content","")
    if not isinstance(text,str) or not REFUND.search(text):
        return ordinary
    if len(requests([text])) != 1 or len(re.findall(r"[？?]",text))>1:
        return ordinary
    if any(pattern.search(text) for pattern in (SIGNED, SECRET, ORDER_REFERENCE)):
        return ordinary
    third_party = (THIRD_PARTY.search(text) and not OWNER.search(text) and not GENERAL_OR_MIXED.search(text)
                   and (STATUS.search(text) or REFUND_READ.search(text)))
    if third_party:
        part = MixedAuthority.authorization_required(text)
        part.update(topic="refund", missing=["authorization"],
                    text="退款进度仅可由订单所属账户核实。请让订单本人登录店铺并进入该笔订单，查看退款处理和到账状态。")
        return reply(commerce,route,part)
    if not (OWNER.search(text) and STATUS.search(text)):
        return ordinary
    if PUBLIC.search(PAGE_CONTEXT.sub("", text)):
        return ordinary
    if EXCLUDE.search(text):
        return ordinary
    parts = ordinary.get("parts") or [ordinary]
    if len(parts)!=1 or any(part.get("citations") or part.get("order") or part.get("action") not in
                             ("clarify", "uncovered", "handoff") for part in parts):
        return ordinary
    part = MixedAuthority.authorization_required(text)
    part.update(topic="refund", missing=["authorization","order_id"],
                text="请先在店铺登录已授权的顾客账户，打开该笔本人订单，在订单详情查看退款处理和到账状态。")
    return reply(commerce,route,part)


def reply(commerce,route,part):
    response = commerce._public_catalogue_response(dict(parts=[part],facts={}))
    if route=="/api/commerce/knowledge":
        response.update(decision="private_order",strategy="rules")
    return response
