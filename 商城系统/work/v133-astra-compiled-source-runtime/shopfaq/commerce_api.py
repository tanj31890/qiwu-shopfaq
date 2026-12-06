"""Loopback API contract for the versioned demo commerce workflows."""

from copy import copy
from datetime import date, timedelta
import re
from unicodedata import normalize
from urllib.parse import parse_qs

from commerce_errors import CommerceError
from market_purchases import purchased_spec, recorded_unit_request
from catalogue_contents import active_contents_focus, asks_actual_contents
from commerce_fulfillment import (IDENT as PARCEL_IDENTIFIER, ORDINAL as PARCEL_ORDINAL,
                                  parcel_answer, parcel_event_read, parcel_manifest_read, physical_record_gap)
from commerce_inventory import STOCK
from commerce_private_read import TICKET, ticket_reply, purchase_spec
from commerce_queries import recorded_refund_total
from engine import POLICY_TOPICS
from engine_dates import WHEN, date_role, number as date_number
from inquiry_parts import (CARD_CONTEXT, CARD_DEBIT, CHECKOUT, CHECKOUT_AMOUNT, LEDGER_MOVEMENT,
                           MONEY_QUESTION, ORDER_REFERENCE as PRIVATE_ORDER, RETURN_APPLICATION,
                           PAST_PURCHASE, PAYMENT, REFUND_AMOUNT_REQUEST, REFUND_MONEY, REFUND_RECEIPT, REQUEST_VERB,
                           STRONG_QUESTION,
                           active_customer_text, bound_lookup_items, claim_status_enquiry, current_policy_topics,
                           inquiry_partition, is_order_selector, model_identity_request, parts_service_request, private_order_topic,
                           refund_enquiry, shared_lookup_objects, turn_spans)
from product_guidance import MEASURE_NAMES, norm, quantities
from public_catalog import REVIEWED_FOLLOWUP
from transaction_target import transaction_target
from spec_intent import ASK, CORRECTION, needs_item, selection_text


PREFIX = "/api/commerce/"
PRIVATE_LOOKUP_OBJECT = re.compile(rf"(?:订单\s*)?{PRIVATE_ORDER.pattern}\s*(?:的\s*)?"
                                   r"(?:(?:当时|购买时|当前|原始)(?:的)?\s*)?"
                                   r"(?:实付(?:金额|数额)?|退款(?:金额|进度|状态)|订单状态|物流(?:进度|状态))", re.I)
REQUEST_CHANGE = re.compile(r"改.{0,16}(?:地址|收货|收件|电话)|取消订单|催发货")
ACTION_EDIT = r"(?:修改|更改|变更|修正|更新|换成|换掉|替换|重填|重设|改|换)"
DELIVERY_DETAIL = r"(?:配送地址|收(?:货|件)(?:的)?(?:地址|人|名|电话|手机|号码|信息|资料|地点)|收件人|联系人|签收人)"
ORDER_ACTION_OBJECT = re.compile(
    rf"{ACTION_EDIT}[^，,。]{{0,14}}{DELIVERY_DETAIL}|{DELIVERY_DETAIL}[^，,。]{{0,14}}{ACTION_EDIT}|"
    r"(?:撤销|撤掉|取消|关闭|作废|停止履行)[^，,。]{0,12}(?:订单|这(?:笔|张|一)?单)|"
    r"(?:加急|尽快|优先|提前|马上|催)[^，,。]{0,12}(?:出库|发出|寄出|发走|发货)|"
    r"(?:出库|发货|寄件)[^，,。]{0,8}(?:加急|优先|提前)"
)
OPERATOR_OBJECT = re.compile(r"人工客服|人工(?:服务|坐席)?|真人(?:客服)?|值班(?:人员|同事|客服)|(?:店铺|店里|商城)客服|工作人员")
OPERATOR_TRANSFER = re.compile(r"转|交给|转给|接(?:手|管|进来|一下|这个)|找|联系|安排|叫来|升级|请来")
ACTION_ACT = re.compile(r"麻烦|请|帮我|给我|能否|可否|可以|能不能|能让|(?:我|这单).{0,6}(?:想|希望|要|需要|得)|"
                        r"^(?:现在|当前|接下来|马上|重新|然后|先|再|也|另外)?\s*(?:把|给|替我|请|让|想|希望|需要)")
ACTION_RESULT = re.compile(r"(?:是否|有没有|有无)(?:已经|已)|(?:了吗|了没|成功(?:没有)?|结果|生效|状态|进度)[？?吗么呢\s]*$")
ACTION_BACKGROUND = re.compile(r"^(?:上次|以前|先前|之前|原先|原本|本来|前些天|曾经|前阵子|示例|例如|假设|假如)|"
                               r"(?:只是|仅仅|只当|当作).{0,6}(?:背景|例子|举例)|(?:已经|刚刚|早就|已)[^，,。]{0,8}(?:改过|催过|取消过|联系过|处理过)")
ACTION_NEGATED = re.compile(r"(?:不是要|不是想|不用|不必|不需要|不打算|不想|不要|不再|别)(?:再|立刻|马上|帮我|给我)?\s*"
                            r"(?:更改|修改|取消|撤销|改|换|催|加急|转|找|叫|联系|交给|升级|让)")
CLAIM_IDENTIFIER = re.compile(r"(?<![a-z0-9-])(?=[a-f0-9]{0,31}[a-f])([a-f0-9]{32})(?![a-z0-9-])", re.I)
RECORD_PROMPT = re.compile(r"(?:最近|最新|当前|现在).{0,12}(?:哪|什么|怎样|吗|么)|(?:记录|情况|结果|状态|进度)"
                           r".{0,7}(?:哪|什么|怎样|如何|吗|么)|麻烦|请|帮我")
REFUND = re.compile(r"退货|换货|售后|退款")
SHIPMENT = re.compile(r"物流|运单|快递|签收|发货|发出|寄出|到哪|送到|收到了吗|包裹")
SHIPMENT_SUBJECT = re.compile(r"物流|运单|快递|签收|发货|发出|寄出|送到|包裹|退件|换新|补寄|补发|承运|轨迹")
PARCEL_REQUEST_END = re.compile(r"(?:[吗么呢]|了没(?:有)?|了不|没发|没寄|是否|会不会|确认一下|查一下)[?？!！\s]*$")
PARCEL_TOPIC = re.compile(r"^(?:原(?:购|订单|单)的?|退件|退回的|换货的|补发的|我的)?(?:物流|快递|运单|包裹)(?:进度|状态|单号)?$")
PARCEL_EVIDENCE = re.compile(r"物流|运单|快递|单号|轨迹|承运|签收|派送|配送|寄出|(?:货|件|包裹)到(?:哪|哪里|了没|了吗)")
PARCEL_ETA = re.compile(r"(?:今天|明天|今晚).{0,5}(?:到|收)|(?:什么时候|几时|何时|多久).{0,5}(?:到|收)|"
                        r"几天.{0,5}(?:到|收)|预计.{0,7}(?:到|送)|哪天能到")
PARCEL_RECORDED_TIME = re.compile(
    r"(?:什么时候|几时|何时|哪[天日]).{0,8}(?:签收|妥投|揽收|实收|入库|入仓|送到的)"
)
PARCEL_PREDICTION = re.compile(r"预计|预估|估计|将(?:会)?|(?:什么时候|几时|何时|哪天)(?:能|会)|(?:还|大概)要?多久")
PARCEL_REQUEST_PREFIX = re.compile(
    r"^(?:我(?:这里|这边|这次|现在)(?:只|也)?(?:要|想)|请(?:你|您)?(?:同时|也|先|再))\s*"
)
PARCEL_RELATION = re.compile(
    r"(?P<returned>(?:我(?:方|这边)?)?(?:给|向)(?:你们|店家|卖家|商家|仓库)(?:退|寄回)|"
    r"(?:我(?:方|这边)?)?(?:退|寄)回给(?:你们|店家|卖家|商家|仓库))"
    r"(?:的)?(?:这|那)?个?(?=包裹|快递|运单)|"
    r"(?P<replacement>(?:你们|店家|卖家|商家|仓库)(?:后(?:来|续)|重新|再)?(?:补寄|补发|换发|重发)给我)"
    r"(?:的)?(?:这|那)?个?(?=包裹|快递|运单)"
)
WAREHOUSE_DESTINATION = r"(?:你们|店家|卖家|商家|仓库|收货仓|退货仓)"
CUSTOMER_TO_WAREHOUSE = re.compile(rf"(?:我(?:这边|方)?|买家)[^，,。]{{0,18}}(?:寄|发|送|交寄)(?:往|向|回|给|到){WAREHOUSE_DESTINATION}")
WAREHOUSE_TO_CUSTOMER_AGAIN = re.compile(
    r"(?:你们|店家|卖家|商家|仓库)[^，,。]{0,10}(?:另|再|重|重新|补|换)(?:寄|发|送)"
    r"[^，,。]{0,10}(?:给|到)(?:我|买家)"
)
UNCONFIRMED_TRANSFER = re.compile(r"(?:如果|假如|假设|准备|打算|计划|尚未|还没)[^，,。]{0,24}(?:寄|发|送)")
TRANSPORT_READ_SUBJECT = re.compile(r"承运(?:记录|编号)|运输(?:记录|进度|状态|轨迹)|(?:这|那)(?:段|一程)运输|扫描(?:动态|记录)")
ORIGINAL_TRANSPORT = re.compile(r"原单|原购|原订单|(?:当初|最初).{0,5}(?:寄|发|送)给我")
PARCEL_STATUS_QUESTION = re.compile(
    r"(?:发出|寄出|送到|送达|签收|入库|发|寄|送|收)(?:了没(?:有)?|没(?:有)?[发寄送收]?|了吗|了么)|"
    r"(?:谁|何时|几时|什么时候|多久)(?:.{0,4})(?:签收|发出|寄出|送到|收货)|"
    r"(?:送到|寄到|派送到)(?:哪(?:里|儿|一站)?|什么地方)|"
    r"(?:物流|快递|运单|包裹)(?:现在|究竟|到底)?(?:走|到|走到)(?:哪(?:里|儿|一站)?|什么地方)|"
    r"(?:运单|单号|轨迹|承运商)(?:是)?(?:多少|什么|哪家)"
)
INVOICE_ITEM = r"(?:电子发票|纸质发票|发票|开票|电子票)"
INVOICE_REQUEST = re.compile(
    rf"(?:能不能|可不可以|是否(?:可以|还能|能|可)?|能否|可否|还可不可以|还(?:能|可以)|可以|能|要不要|需要|怎么|如何)"
    r"\s*(?:(?:给|为)(?:我(?:的)?)?(?:(?:这|那|该)(?:笔|张)?(?:订单|单))?)?"
    rf"\s*(?:现在|再|补|申请)?(?:开(?:具)?|拿|补开具?|要|查看|下载|获取)?{INVOICE_ITEM}|"
    rf"(?<!不)可(?:再|补)?(?:开(?:具)?|申请|查看|下载|获取){INVOICE_ITEM}(?:么|吗|呢)?\s*$|"
    rf"{INVOICE_ITEM}[^，,。！？?!；;]{{0,10}}(?:怎么(?:开|看|下)|如何|在哪|有没有|能否|是否|"
    rf"能不能|可不可以|可否|可以(?:补开|下载|开具|开)|能(?:补?开)(?:具)?|开(?:了没|了吗|了没有|好了吗)|开票状态|开具进度)|"
    rf"(?:请|麻烦|帮我)(?:帮我)?(?:开|补开|申请|查询|下载|获取)(?:一下)?{INVOICE_ITEM}"
)
INVOICE_STATUS = re.compile(r"开票(?:状态|进度|结果)|开具(?:状态|进度|结果)|发票(?:的)?(?:状态|进度)|"
                            r"(?:开(?:具|好|出来)?了|开好|开出来)(?:吗|么|没有|没)|"
                            r"(?:是否|是不是|有没有)(?:已经|已)(?:开具|开好|开出来)")
INVOICE_STATUS_ASK = re.compile(r"(?:吗|么|没有|了吗|了没|怎样|怎么样|如何|到了哪|到哪)$|(?:是否|有没有)")
SCRIPT_EXAMPLE = re.compile(r"(?:带教|培训|演练)(?:稿|讲稿|提纲)(?:里|上|中)?(?:有|列出|写[了着]?)?"
                            r"(?:一?个|一条|一段)?(?:例句|例题)(?=\s*[:：]\s*[“「『《‘\x22])")
REPLACEMENT = re.compile(r"换新|换货|换发|换件|换来的|换回来的|换的.{0,6}(?:件|货|包裹)|补寄|补发|重发|重新寄|替换件|新件")
RETURN_PARCEL = re.compile(r"寄回|退回(?:去|的|了)|退件|回寄|退货.{0,10}(?:单号|运单|物流|包裹|快递|签收)|寄给你们")
SPLIT_PARCEL = re.compile(r"分[开批包].{0,4}(?:寄|发|送|到)|分成.{0,5}(?:包|单)|拆[成分].{0,5}包|"
                         r"另[一外].{0,7}(?:包|件|运单|单号)|第[二三23]个?包|几个包裹|几[个张]运单|分单|分包")
DELIVERY_ISSUE = re.compile(r"少[寄发装给]|漏[寄发装件]|缺[件配]|少[了件].{0,4}[件个]|"
                            r"只(?:收[到着]?|拿到|到[了货]?).{0,5}[件个盒]|买.{0,5}收到.{0,5}一|"
                            r"错[件货]|[寄发装送]错|收到.{0,8}(?:别人|不对|不一样)|空[包盒箱]|"
                            r"(?:没|未)(?:有)?收到(?:货|包裹|快递)|(?:签收|妥投).{0,25}(?:没(?:有)?(?:拿|收|见|人)|未[收拿]|无人|不是我)|"
                            r"(?:没收到|没拿到).{0,15}(?:签收|妥投)|谁签[收的]|被代签|冒签|破损|压坏|碎了")
MANUAL = re.compile(r"(?<!别)(?<!不要)(?<!不用)(?:转.{0,3}人工|人工客服|找.{0,4}(?:人工|真人)|找个人|联系.{0,4}值班)")
ITEM_SCOPE = re.compile(r"单价|每[件个根条副只]|[这那一]一?[件个根条副只](?!订单|交易|钱)|商品行|分[别开]多少|各.{0,3}多少")
ORDERED_ITEM = re.compile(
    r"(?:这(?:笔订单|笔单|单)|那(?:笔订单|笔单|单)|已购(?:商品)?)(?:里|内|中)(?:的)?"
    r"[^，,。；;！？?!]{0,6}(?:每[件个根条副只]|[这那]一?[件个根条副只]|这款|单件)"
)
LINE_TOTAL = re.compile(r"合计|一共|总共|小计|总价|加起来|总计")
ORDER_TOTAL = re.compile(r"整(?:笔(?:订单|交易|消费)?|张(?:订单|单)|个订单|单)|全单|订单(?:的)?总|总实付")
LEDGER_CONTEXT = re.compile(rf"对账|核账|账单|记账|{LEDGER_MOVEMENT}|当初|已经结清")
MONEY_WORDS = (rf"(?:{MONEY_QUESTION}|几多(?:元|钱)|几(?:个|文)钱|几块(?:大洋)?|几元|多少)"
               r"(?=\s*(?:[了呢吗嘛么啊呀哈么、，,。；;？?！!]|$))")
MONEY_MENTION = re.compile(MONEY_WORDS)
NET_PAYMENT = re.compile(r"净(?:实付|支付|支出|付款|花费)|(?:扣除|减去|减掉).{0,8}退款.{0,12}(?:净额|实付|花了|支出)")
EXTERNAL_NET_PAYMENT = re.compile(r"银行|原卡|支付渠道|支付宝|微信(?:支付|钱包)|实际到账|已到账|钱到(?:卡|账)上")
HYPOTHETICAL_NET_PAYMENT = re.compile(r"假设|假如|假定|如果|要是|预计|预估|将来|等.{0,8}(?:退款|退回|到账)")
CHARGE_MOVEMENT = (r"(?:走了|付出(?:去)?(?:了)?|给出(?:去)?(?:了)?|出去了|掏(?:掉|出(?:去)?|了)|"
                   r"划(?:出|走|掉)(?:了)?|刷(?:出去|走|掉)(?:了)?|扣(?:下|走|掉)(?:了)?|花(?:掉了?|了))")
BUYER_OUTFLOW = r"(?:出了(?:我)?|(?:从|由)(?:我(?:的)?|本人)钱包(?:里|上)?出去)"
PAID_HISTORY = r"(?:买(?:了|过|的|完|下(?:来)?)|成交|付完|给完|结清了?|结(?:完|过|了)账|已(?:经)?结账|当(?:时|初|日|口)|那(?:天|回|会儿))"
SETTLEMENT_CONTEXT = re.compile(
    rf"{PAID_HISTORY}|下单|那笔账|结算|摊下来|钱包(?:里|上)|(?:我(?:账[户上]|这[边儿])|买家)(?:这边)?|(?:^|\W)[Ll]\d+"
)
SETTLED_CHARGE = re.compile(rf"{CHARGE_MOVEMENT}[^，,。；;？?！!]{{0,9}}{MONEY_WORDS}")
COLLOQUIAL_OUTFLOW = re.compile(rf"{BUYER_OUTFLOW}[^，,。；;？?！!]{{0,9}}{MONEY_WORDS}")
HISTORIC_SETTLEMENT = re.compile(PAID_HISTORY)
FORWARD_SETTLEMENT = re.compile(r"(?:下次|以后|届时|今后|接下来|将来)|如果.{0,12}(?:要|得|需要|还会|将)")
SETTLED_UNIT = re.compile(
    rf"(?:分摊|均摊|摊(?:到|下来)|实际到手)(?:下来)?[^，,。；;？?！!]{{0,14}}{MONEY_WORDS}"
)
PAYMENT_DUE = re.compile(r"还(?:要|得|需|差|欠|剩)|尚欠|应付|待支付|需要(?:付|交|给|掏)|"
                         rf"将(?:要|会)?(?:从|扣|划|收)|(?:会|将)(?:直接|自动|再次|再)?{CHARGE_MOVEMENT}|预计|现价|标价|挂牌价|售价|原价")
PUBLIC_PRICE_REQUEST = re.compile(r"卖(?:的是|价|多少|几)|(?:现在|此刻|目前).{0,18}(?:多少钱|单价多少)")
PRIVATE_CLAUSE_BREAK = re.compile(r"[，,。；;？?！!]+|(?:另外|此外|顺便|顺带|顺手|另问|以及)(?=.{2,})")
RESUMED_READ = (r"(?=(?:(?:但(?:是)?|不过)(?:我)?(?:现在|这次)?(?:只|仅)?|(?:我)?(?:只|仅))"
                r"(?:想|要)?(?:查询|查|问|看|核对|核实|知道|了解))")
PRIVATE_SEGMENTS = re.compile(rf"({PRIVATE_CLAUSE_BREAK.pattern}|{RESUMED_READ})")
PAYMENT_PUNCTUATION = re.compile(r"([，,。；;？?！!]+)")
WITHDRAWAL_CONTEXT = r"(?:我|先|就|这次|这回|暂时|目前|这会儿|现在|今天|请|麻烦|已(?:经)?决定|不过|但是|但)*"
NEGATED_READ = (r"(?:不想|不打算|不需要|不必|不用|不劳|不再|不要|不|别)(?:再)?"
                r"(?:查询|查|看|问|核对|核实|回答|回复|答|提|追问|追|报|知道|了解)")
DEFERRED_READ = r"(?:搁(?:置|一搁|着)|放(?:到一边|一放|一边)|留空|算了|跳过|略过)"
RETIRED_WORD = r"(?:收回|撤回|撤销|划掉|作废)"
TOPIC_REFERENCE = r"(?:这|那|刚才的|前面那)(?:个(?:问题)?|件事|一?[条项块]|部分|句(?:话)?)"
NEGATED_READ_PREFIX = re.compile(rf"^\s*{WITHDRAWAL_CONTEXT}{NEGATED_READ}")
PRIVATE_RETIREMENT_TAIL = re.compile(
    rf"(?:{WITHDRAWAL_CONTEXT}(?:{NEGATED_READ}|{DEFERRED_READ})|"
    rf"{TOPIC_REFERENCE}{WITHDRAWAL_CONTEXT}{RETIRED_WORD})\s*(?:了|吧|啦|先)?\s*$"
)
ANAPHORIC_RETIREMENT = re.compile(
    rf"^\s*(?:{WITHDRAWAL_CONTEXT}{TOPIC_REFERENCE}|{TOPIC_REFERENCE}{WITHDRAWAL_CONTEXT})"
    rf"(?:{NEGATED_READ}|{DEFERRED_READ}|{RETIRED_WORD})(?:了|吧|啦)?\s*$|"
    rf"^\s*{WITHDRAWAL_CONTEXT}{NEGATED_READ}{TOPIC_REFERENCE}(?:了|吧|啦)?\s*$"
)
STANDALONE_READ_WITHDRAWAL = re.compile(rf"^\s*{WITHDRAWAL_CONTEXT}{NEGATED_READ}(?:了|吧|啦)?\s*$")
WITHDRAWN_READ_REFERENCE = (r"(?:我)?(?:刚才|刚刚|之前|前面)?(?:取消|撤回|暂停|跳过|不查)(?:了)?的"
                            r"(?:那(?:一?[项条件]|个)|(?:查询|问题|请求))(?:查询|问题|请求)?")
READ_RESUMPTION = re.compile(
    r"^(?:(?:我|那我|最后|现在|还是|麻烦|请|帮我|重新|再|接着|继续)\s*)*"
    rf"(?:(?:查(?:询|一下)?|恢复|继续)\s*{WITHDRAWN_READ_REFERENCE}|"
    rf"把\s*{WITHDRAWN_READ_REFERENCE}\s*(?:恢复|继续查))(?:吧|了)?$"
)
ORDER_LINE = re.compile(r"(?<![a-z0-9])L[0-9]+(?![a-z0-9])", re.I)
ORDER_LINE_JOIN = re.compile(rf"({ORDER_LINE.pattern})\s*(?:以及|和|与|及|，|,)\s*(?={ORDER_LINE.pattern})", re.I)
PAYMENT_LINE_EXCLUSION = re.compile(
    rf"(?:不(?:要|用|再)?(?:算|计入|包含)|排除|去掉)\s*(?P<after>{ORDER_LINE.pattern})"
    rf"|(?P<before>{ORDER_LINE.pattern})\s*(?:这(?:一)?行\s*)?(?:不(?:要|用|再)?(?:算|计入|包含)|排除|去掉)",
    re.I,
)
ORDER_SKU = re.compile(r"(?<![a-z0-9])SKU[0-9]+(?![a-z0-9])", re.I)
ITEM_FOCUS_CANCELED = re.compile(r"(?:不问|不查|不看|忽略|跳过|不用管|先放一边|不用核对|先略过)")
ORDER_LOCATION = re.compile(r"(?:这|那)(?:笔订单|笔单|一?单).{0,5}到哪")
CLAIM_SUBJECT = re.compile(r"退单|退的那(?:张|个|件|笔)(?:单|申请|请求)|退东西.{0,8}(?:申请|单|售后)|"
                           r"(?:退货|换货|退款|退回|售后).{0,7}(?:申请|那(?:份|张|笔)?单|办理|审批|售后单)|"
                           r"(?:售后单|退货单|换货单|退款单)")
POSTED_CLAIM = re.compile(r"申请.{0,12}(?:提交过|提交了?|交过|交了|发过|传了|作为背景|当背景)|"
                          r"(?:已(?:经)?|曾|刚|之前|先前|以前).{0,5}(?:提交|交上|交过|传了|发了|递了).{0,10}申请|"
                          r"申请.{0,6}(?:已(?:经)?|早就)?(?:上传|递上去|交上去|发过去)(?:过|了)")
CLAIM_FORM_DELIVERY = r"(?:递交|发|递|交)(?:一(?:张|份|笔))?(?:新(?:的|一份))?(?:退货|换货|退款|售后)(?:申请|单)"
NEW_CLAIM_REQUEST = re.compile(
    r"(?:想|要|准备|打算|能不能|能否|可不可以|还可以)(?:先|现在|重新|另)?(?:退货|换货|退款)|"
    r"(?:(?:想|要|准备|打算|能不能|能否|可不可以|还可以|可否|怎么|如何|请帮我)"
    r"(?:先|现在|重新|另行|另外|再次|从头|另|再)*|^(?:重新|再次|从头|另行|另|再))"
    r"(?:(?:申请|办理|发起|提交|另开|新开|另起|开|起)(?:一(?:张|份|笔))?"
    rf"(?:新(?:的|一份))?(?:退货|换货|退款|售后)|{CLAIM_FORM_DELIVERY})"
)
NEW_CLAIM_NEGATION = re.compile(
    r"(?:并不|不想|不准备|不打算|不要|不必|不用|不需要|别)(?:再|另|重新|现在|从头)*"
    rf"(?:申请|办理|发起|提交|另开|新开|另起|退货|换货|退款|{CLAIM_FORM_DELIVERY})"
)
PAST_CLAIM_INTENT = re.compile(
    r"(?:以前|之前|本来|原先|原本|此前|上次|当时|那时|刚才)(?:我)?(?:曾经|曾|也|还|仅|只)?\s*$"
)
RETURN_CLAIM = re.compile(r"退单|退东西")
RETURNED_TO_MERCHANT = re.compile(r"(?:退回|寄回|回寄)(?:去|给|到|到了|的)?(?:仓库|商家|店里|店家|售后)")
APPROVAL_DECISION = r"(?:批下(?:来)?|批妥|批好|核准|获批|审结|审完|(?:给|给出|出)(?:了)?(?:审核)?(?:结论|决定|结果))"
CLAIM_NEXT_STAGE = re.compile(r"轮到哪(?:一)?(?:步|关|个环节|个阶段)|(?:办|处理|走)到(?:哪(?:儿|里)|什么阶段)|"
                              r"(?:审(?:核|理|批)?|审批|审核|推进|受理|处理)(?:推进|进行|走)?到(?:了)?"
                              r"(?:第几|哪(?:一|个|儿|里)?|什么)(?:步|关|环(?:节)?|阶段)?|"
                              r"(?:批|通过|审核|受理)没(?:批|通过|审核|受理)|(?:批|通过|审核|受理)了没(?:有)?|"
                              rf"还在审批|有(?:结果|消息|进展)(?:了)?[吗么]|有没(?:有)?(?:结果|消息|进展)|"
                              rf"{APPROVAL_DECISION}(?:了)?(?:没(?:有)?|吗|么)|"
                              rf"(?:是否|是不是|有没有|还没(?:有)?)\s*(?:已经|都)?\s*{APPROVAL_DECISION}")
FLOW_STAGE_ASK = re.compile(r"(?:办理|流转|处理|推进|受理|审核|走|办|处于|处在|停在|卡在|排到)"
                            r"[^，,。]{0,10}(?:哪|什么|第几)(?:一|个|的){0,2}(?:步|阶段|节点|环节|状态|一档)")
ORDER_FLOW = re.compile(r"订单|[这那该](?:一|笔|张)?(?:单|交易)")
CLAIM_ELIGIBILITY_OBJECT = re.compile(r"退货|换货|售后(?:申请|资格|条件)")
CLAIM_ELIGIBILITY_ASK = re.compile(
    r"(?:是否|能否|可否|能不能|可不可以|还(?:能|可以))(?:(?:还|仍|现在|当前|直接|申请|能|可以)\s*){0,3}(?:退货|换货)|"
    r"(?:是否|能否|可否)[^，,。]{0,14}(?:资格|条件)|"
    r"(?:退货|换货)[^。；;？！?!]{0,45}[，,]\s*(?:还)?(?:能|可以)(?:退|换)[吗么]$|"
    r"(?:符合|具备|满足|够)[^，,。]{0,12}(?:资格|条件)[吗么呢]|(?:资格|条件).{0,6}(?:够不够|符合吗|满足吗)"
)
SHORT_ELIGIBILITY = re.compile(
    r"(?:还|仍|现在|直接)?(?:能不能|可不可以|能否|可否|是否(?:可以|能)?|能|可以)\s*"
    r"(?P<verb>退|换)(?:货|码|大一码|小一码)?(?:吗|么|呢)?\s*$"
)
APPLICATION_ELIGIBILITY = re.compile(
    r"(?:是否(?:可以|能)?|能不能|能否|可否|可不可以|还(?:能|可以))\s*(?:发起|提交|申请)(?:吗|么|呢)?\s*$"
)
CLAIM_LOCAL_SCOPE = re.compile(r"[这那一]一?[盒架双袋瓶套](?!装(?:规格|说明))")
CLAIM_INSPECTION_READ = re.compile(
    r"(?P<timing>(?:什么(?:时候|时间)|啥时候|哪天|几时|多久|何时)[^，,。]{0,10}(?:验货|质检|检查退件))|"
    r"(?:验货|质检)[^，,。]{0,8}(?:到哪|怎么样|了吗|了没|结束没有|结果如何|出结果没)"
)
INDIVIDUAL_REFUND_TOTALS = re.compile(
    rf"(?:请|帮我|查(?:一下)?|核对|\s)*(?P<lines>{ORDER_LINE.pattern}(?:\s*、\s*{ORDER_LINE.pattern})+)"
    rf"\s*(?:各(?:商品)?行|的|各自的)?\s*(?:退货)?退款(?:金额)?\s*(?:分别|各自|各)\s*(?:是|退了)?\s*{MONEY_WORDS}(?:[吗呢么])?\s*$",
    re.I,
)
ELIGIBILITY_COUNT = re.compile(r"(?<![\d.第])([1-9]\d{0,5}|[一二两三四五六七八九十]+)\s*(?:件|个|台|根|副|条|双|套|盒|瓶|架|袋|片|包)(?![行目])")
ELIGIBILITY_SEALED = re.compile(r"(?:未|没(?:有)?|没曾|尚未)(?:拆|开)(?:封|包装)")
ELIGIBILITY_OPENED = re.compile(r"(?:已(?:经)?(?:拆|开)(?:封|包装)|(?:拆|开)(?:封|包装)(?:过|了))")
ELIGIBILITY_UNCERTAIN = re.compile(r"(?:不确定|不清楚|不知道|尚待确认|可能|待核实).{0,12}(?:数量|件|拆封|开封)|"
                                   r"(?:拆封|开封|件数|数量).{0,6}(?:不清楚|不确定|待确认|待核实)")
ELIGIBILITY_BACKGROUND = re.compile(r"(?:以前|上次|当时|原先|曾经|前一次|前一份|旧的?|参考|举例|听说).{0,12}(?:申请|了解|退货|换货|拆|开|资格|条件)")
REFUND_CONTEXT = re.compile(r"(?:返还|退还|退回)(?:来|给我|的|了|过){0,3}(?:那(?:一)?笔|这(?:一)?笔)?"
                            r"(?:支付款|货款|款项|款|钱|金额)|(?:退回款|回款)")
REFUND_REVIEW = re.compile(r"(?:退款|退钱|返款).{0,12}(?:办完|办好|退好|批完|处理完|处理好)")
REFUND_BANK_POSTING = re.compile(
    r"(?:银行|银行卡|原卡|支付渠道|(?:账号|账户|账单)(?:上|里)?|卡[上里]|卡上|对账单).{0,18}"
    r"(?:记入|记进|入账|进账|入卡|账单查得到|查得到.{0,4}(?:回款|退的|这笔))|"
    r"(?:记入|记进|入账|进账|打回|入卡).{0,9}(?:账户|银行|卡里|卡上|账上)"
)
REFUND_DESTINATION = re.compile(r"(?:原(?:来)?(?:付(?:款|钱)?的)?(?:那个)?(?:账户|支付(?:渠道)?|卡)|"
                                r"(?:账[户上]|卡[里内中上]|钱包))[^，,。；;？?！!]{0,9}"
                                r"(?:进没进|收到没|进了没|入了没|有没(?:有)?进(?:账)?|接收了没|看得到|回来了没)")
REFUND_DISBURSED = re.compile(rf"(?:(?:退|返)(?:回|还)?(?:给|到)(?:了)?我"
                              rf"[^，,。；;？?！!]{{0,8}}{MONEY_WORDS}|"
                              rf"(?:返|退)(?:回|还|了)?[^，,。；;？?！!]{{0,9}}(?:几多钱|几个钱|几元))")
REFUND_REALIZED = re.compile(r"已经|已(?:经)?(?:返|退|打)|(?:返|退|打)了|(?:钱|元)了|实(?:际|退)|到账|入账")
PREVIOUS_REFUND_AMOUNT = re.compile(rf"(?:退|返)(?:回|还)?给我(?:的)?(?:货款|款项|钱|款)(?:有|是|为)?{MONEY_WORDS}")
PAYMENT_FRAME_WORDS = re.compile(
    rf"{CARD_DEBIT}|{CHECKOUT}(?:时|那会儿|的时候|那次)?|给出去|付出去|掏了|掏出去|花出去|花掉了?|{MONEY_QUESTION}|"
    r"请问|请|麻烦(?:你)?|劳驾|帮我|帮忙|想知道|想问|能不能|能否|可否|"
    r"查(?:一下|看|一查|询)?|核(?:对|实)(?:一下)?|确认(?:一下)?|"
    r"整笔订单|这个订单|这笔订单|这张订单|这笔买卖|这一单|订单|这(?:笔|张)?单|该单|整单|全单|总共|合计|一共|总计|总额|金额|"
    r"实际(?:上)?|实付|付款|支付|付了|花了|多少钱|多少|付|款|钱|状态|情况|截至|当时|当初|购买时|下单(?:时)?|目前|"
    r"人民币|从银行卡|扣(?:走|了|款)|几块(?:钱)?|结账(?:时|那会儿|的时候)?|买单|多大(?:一)?笔钱|"
    rf"{LEDGER_MOVEMENT}|对账|核账|总数|一笔交易|这笔交易|那天|从我这里|这次|已买的|你们|要|"
    r"那笔|这笔|那会儿|那次|最后|最终|究竟|到底|处在|(?:咱们|你们)(?:的)?(?:店|商城)|门店|店里|花掉|给了|看下|看|来着|"
    r"原来|那个时候|余额|那单|这一整笔|一整笔|买完了|我做对账|想知道|回头|翻账本|才想起来|问的是|"
    r"[我在共总已还是否过有没了的元呢么吗啊呀多少一笔几何\s，,。！？?!]"
)
FREIGHT_CHARGE = re.compile(
    r"运费|邮费|(?:快递|配送|物流|寄件|寄送|送件|送货|运输|发货|邮寄|邮递)(?:的)?"
    r"(?:服务(?:的|[这那](?:一)?(?:部分|项|笔))?)?(?:费(?:用)?|收费|收的钱)"
)
FREIGHT_ASIDE = re.compile(r"(?:不问|不查|不看|不用算|不计|不含|不包括|撇开|除外)|(?:先放|另说|不用管|不必问)")
AMOUNT_EXCLUDES_OTHER_FIGURES = re.compile(r"退款|能退|退了|可退|发票金额|赔付|赔偿|补差(?:价|额)")
CARD_BALANCE_LOOKUP = re.compile(rf"{CARD_CONTEXT}[^，,。；;？?！!]{{0,15}}(?:还剩|剩余(?:的钱)?|余额(?:有|为|是)?多少)")
PAYMENT_REPRICE = re.compile(
    rf"(?:如果|要是|假设|假如).{{0,45}}(?:优惠|折扣|满减|重买|再买|重新)|"
    rf"(?:现在|接下来|准备|打算).{{0,18}}(?:重买|再买|重新下单)|"
    rf"重新(?:下单|结账|买(?:完)?单)|试算|(?:优惠后|满减后)(?:还要|得|应付)|"
    rf"(?:会|还要|还得|需要|预计|将)(?:再)?{LEDGER_MOVEMENT}|"
    r"(?:会|还要|还得|将|预计)(?:再)?(?:少|扣|刷|划)(?:掉|走|去|了)?[^，,。；;？?！!]{0,10}(?:钱|金额|余额|元)|"
    r"(?:下次|明天|之后|以后|回头).{0,14}(?:买|结账|下单)")
PUBLIC_CONTEXT_KEYS = {"as_of", "product_id", "public_product_id", "guidance_product_id",
                       "knowledge_product_id", "knowledge_variant"}
CLAIM_STATUS = {"submitted": "已提交，待审核", "approved": "已审核批准", "received": "已记录收件",
                "inspection_hold": "验收待复核", "replacement_shipped": "换发在途，待核实签收", "completed": "系统处理完成", "rejected": "未获批准", "cancelled": "已撤销"}


def reference_days(question, shop_day):
    reference = date.fromisoformat(shop_day)
    days = set()
    dated_shipment = bool((SHIPMENT.search(question) or RETURN_PARCEL.search(question))
                          and re.search(r"了吗|了没|吗|没有|到哪|处理", question))
    for match in WHEN.finditer(question):
        before, after = question[:match.start()].rstrip(), question[match.end():].lstrip()
        role = date_role(before, after, ["order"], None)
        explicit = re.search(r"(?:我说的是|我问的是|要查的是|参考日是)\s*$", before)
        describes_event = re.match(r"(?:已经|当时|才)?(?:寄回|制单|下单|付款|签收|收到|发出)(?:的|后)", after)
        if describes_event and not (explicit or re.search(r"(?:截至|截止(?:到)?)\s*$", before)):
            continue
        if not (role == "as_of" or explicit or dated_shipment and (match["month"] or match["relative"] in {"昨天", "前天"})):
            continue
        try:
            if match["month"]:
                year = date_number(match["year"]) if match["year"] else reference.year
                value = date(year, date_number(match["month"]), date_number(match["day"]))
            else:
                amount = date_number(match["ago"]) if match["ago"] else {"今天": 0, "昨天": 1, "前天": 2}[match["relative"]]
                value = reference - timedelta(days=amount)
            days.add(value.isoformat())
        except (ValueError, OverflowError):
            days.add(None)
    return days


def exact_keys(body, required, optional=()):
    if not isinstance(body, dict) or not set(required) <= body.keys() or body.keys() - set(required) - set(optional):
        raise CommerceError(400, "invalid_fields", "请求包含缺失或无效字段。")
    return body


def filters_for(query, allowed):
    if not allowed and not query:
        return {}
    try:
        input_fields = parse_qs(query, keep_blank_values=True, max_num_fields=len(allowed))
    except ValueError:
        raise CommerceError(400, "invalid_filter", "查询条件无效。") from None
    if input_fields.keys() - set(allowed) or any(len(values) != 1 for values in input_fields.values()):
        raise CommerceError(400, "invalid_filter", "查询条件无效或重复。")
    return {key: values[0] for key, values in input_fields.items()}


def _number(value):
    if len(value) > 9 or not value.isascii() or not value.isdecimal():
        raise CommerceError(400, "invalid_filter", "数量和价格筛选应使用非负整数。")
    return int(value)


def shipment_questions(question):
    """Identify which parcel the customer means before consulting the outbound record."""
    scopes = []
    milestone = parcel_event_read(question)
    if (RETURN_PARCEL.search(question) or milestone and milestone.actor == "warehouse"
            and not (ORIGINAL_TRANSPORT.search(question) or REPLACEMENT.search(question))):
        scopes.append(("return_shipping", "目前没有退回包裹的运单和承运轨迹，无法核实退件在途或仓库实收情况。"))
    replacement = REPLACEMENT.search(question)
    if replacement and (SHIPMENT.search(question) or re.search(r"补寄|补发|重发|新件|换新.*到|单号", question)):
        scopes.append(("replacement_shipping", "目前没有补换发新件的运单和承运轨迹，无法确认新件已发出或已送达。"))
    if SPLIT_PARCEL.search(question):
        scopes.append(("split_shipping", "这笔订单没有商品行与各包裹的对应记录，无法核实是否分包、第二个单号或哪件已送达。"))
    if DELIVERY_ISSUE.search(question) and not (milestone and milestone.actor == "warehouse"):
        scopes.append(("delivery_issue", "需要核对你反馈的实收异常。订单配送记录无法证明包裹里的件数、商品或本人已收货。"))
    return scopes


def claim_progress_request(question):
    if CLAIM_INSPECTION_READ.search(question) and (CLAIM_SUBJECT.search(question) or RETURN_PARCEL.search(question)
                                                    or REPLACEMENT.search(question)):
        return True
    return saved_claim_id_read(question) or claim_status_enquiry(question) or bool(
        (CLAIM_NEXT_STAGE.search(question) or FLOW_STAGE_ASK.search(question) and not PARCEL_EVIDENCE.search(question))
        and (CLAIM_SUBJECT.search(question)
             or "申请" in question and (RETURN_APPLICATION.search(question) or RETURNED_TO_MERCHANT.search(question))))


def mentions_refund(question):
    return bool(REFUND_MONEY.search(question) or REFUND_CONTEXT.search(question))


def requested_refund_amount(question):
    return bool(REFUND_AMOUNT_REQUEST.search(question) or (
        not (PAYMENT_DUE.search(question) or re.search(r"(?:能|可以|要|预计|应该)(?:退|返)", question))
        and (PREVIOUS_REFUND_AMOUNT.search(question) or REFUND_DISBURSED.search(question) and REFUND_REALIZED.search(question))))


def refund_receipt_question(question):
    return REFUND_RECEIPT.search(question) or REFUND_DESTINATION.search(question) or REFUND_BANK_POSTING.search(question)


def refund_record_request(question):
    return (refund_enquiry(question) or requested_refund_amount(question) or bool(REFUND_REVIEW.search(question))
            or mentions_refund(question) and bool(refund_receipt_question(question)
                                                 or FLOW_STAGE_ASK.search(question) and not PARCEL_EVIDENCE.search(question)))


def claim_kind(question):
    if refund_record_request(question):
        return "return"
    if "换货" in question:
        return "exchange"
    if (RETURN_APPLICATION.search(question) or RETURN_CLAIM.search(question) or RETURNED_TO_MERCHANT.search(question)
            or re.search(r"退货(?:申请|单)", question)
            or CLAIM_INSPECTION_READ.search(question) and "退货" in question):
        return "return"
    return None


def starts_claim(question):
    return not NEW_CLAIM_NEGATION.search(question) and any(
        not PAST_CLAIM_INTENT.search(question[:match.start()]) for match in NEW_CLAIM_REQUEST.finditer(question)
    )


def claim_eligibility_request(text):
    explicit = CLAIM_ELIGIBILITY_OBJECT.search(text)
    short = SHORT_ELIGIBILITY.search(text)
    scoped = ORDER_LINE.search(text) or ORDER_SKU.search(text) or ORDER_FLOW.search(text)
    return bool((explicit and (CLAIM_ELIGIBILITY_ASK.search(text) or APPLICATION_ELIGIBILITY.search(text))
                 or short and (explicit or scoped or ELIGIBILITY_COUNT.search(text)
                               or CLAIM_LOCAL_SCOPE.search(text)))
                and not (NEW_CLAIM_NEGATION.search(text) or ELIGIBILITY_BACKGROUND.search(text)
                         or claim_progress_request(text) or refund_record_request(text)))


def order_flow_request(text):
    return bool(ORDER_FLOW.search(text) and FLOW_STAGE_ASK.search(text) and not (
        CLAIM_SUBJECT.search(text) or REFUND.search(text) or PARCEL_EVIDENCE.search(text) or PAYMENT.search(text)
        or TICKET.search(text) or re.search(INVOICE_ITEM, text)))


def saved_claim_id_read(text):
    return bool(CLAIM_IDENTIFIER.search(text) and not (ACTION_BACKGROUND.search(text) or ACTION_NEGATED.search(text)
                or PARCEL_EVIDENCE.search(text) or PAYMENT.search(text) and not CLAIM_SUBJECT.search(text)
                or re.search(r"取消|撤销|提交|创建|修改", text))
                and (ASK.search(text) or REQUEST_VERB.search(text) or RECORD_PROMPT.search(text)))


def order_operation(text):
    if REQUEST_CHANGE.search(text) or ORDER_ACTION_OBJECT.search(text):
        return "order_change"
    if MANUAL.search(text) or OPERATOR_OBJECT.search(text) and OPERATOR_TRANSFER.search(text):
        return "order_handoff"
    return None


def requested_order_operations(text):
    """Project actions from active spans. The caller may offer confirmation only."""
    operations = set()
    for span in turn_spans(text):
        if span.kind == "inactive":
            continue
        for raw in PRIVATE_CLAUSE_BREAK.split(text[span.start:span.end]):
            piece = raw.strip(" ，,。；;？！!?\t\r\n")
            kind = order_operation(piece)
            if not kind or ACTION_BACKGROUND.search(piece) or ACTION_NEGATED.search(piece) or ACTION_RESULT.search(piece):
                continue
            if (span.kind == "request" or ACTION_ACT.search(piece) or
                    REQUEST_CHANGE.match(PRIVATE_ORDER.sub("", piece).strip()) or MANUAL.fullmatch(piece)):
                operations.add(kind)
    return operations


def private_read_topics(text):
    topics = set()
    if net_payment_request(text):
        return {"payment"}
    if operation := order_operation(text):
        if not (ACTION_BACKGROUND.search(text) or ACTION_RESULT.search(text)):
            return {operation}
    if FREIGHT_CHARGE.search(text):
        topics.add("freight")
    elif PAYMENT.search(text) or paid_outflow(text):
        topics.add("payment")
    if mentions_refund(text):
        topics.add("refund")
    if starts_claim(text) or claim_eligibility_request(text):
        topics.add("claim_start")
    elif claim_progress_request(text) or CLAIM_SUBJECT.search(text) or re.search(r"审批|审核|售后进度|(?:之前|前一|这|那|旧的?)份?申请", text):
        topics.add("claim_status")
    if INVOICE_REQUEST.search(text) or re.search(INVOICE_ITEM, text):
        topics.add("invoice")
    if (SHIPMENT_SUBJECT.search(text) or ORDER_LOCATION.search(text) or order_flow_request(text) or parcel_event_read(text)
            or not topics and PARCEL_IDENTIFIER.search(text)):
        if RETURN_PARCEL.search(text):
            topics.add("return_shipping")
        elif REPLACEMENT.search(text):
            topics.add("replacement_shipping")
        else:
            topics.add("shipping")
    if TICKET.search(text):
        topics.add("ticket")
    return topics


def current_private_reads(question):
    """Fold cancellations and explicit resumes over ordered, same-turn read requests."""
    fragments = PRIVATE_SEGMENTS.split(question)
    active = []
    withdrawn = []
    retired = set()
    for position in range(0, len(fragments), 2):
        phrase = fragments[position].strip()
        if not phrase:
            continue
        if withdrawn and READ_RESUMPTION.fullmatch(phrase):
            original, topics = withdrawn.pop()
            fragments[position] = original
            active.append((position, topics))
            retired.difference_update(topics)
            continue
        topics = private_read_topics(phrase)
        canceled = topics and (NEGATED_READ_PREFIX.match(phrase) or PRIVATE_RETIREMENT_TAIL.search(phrase))
        anaphoric = not topics and (
            ANAPHORIC_RETIREMENT.fullmatch(phrase) or active and STANDALONE_READ_WITHDRAWAL.fullmatch(phrase)
        )
        if not (canceled or anaphoric):
            if topics:
                active.append((position, topics))
            continue
        line = {item.upper() for item in ORDER_LINE.findall(phrase)}
        order = {item.upper() for item in PRIVATE_ORDER.findall(phrase)}
        retired.update(topics)
        for earlier, prior_topics in reversed(active):
            prior = fragments[earlier]
            if (not prior or (topics and not prior_topics <= topics)
                    or line and not line.intersection(item.upper() for item in ORDER_LINE.findall(prior))
                    or order and not order.intersection(item.upper() for item in PRIVATE_ORDER.findall(prior))):
                continue
            withdrawn.append((prior, prior_topics))
            fragments[earlier] = ""
            retired.update(prior_topics)
            break
        fragments[position] = ""
    active_text = "".join(fragments).strip()
    if not active_text.strip(" \t\r\n，,。；;？！?!"):
        active_text = ""
    return active_text, retired


def claim_inquiries(shop, question):
    pieces = []
    premise = []
    eligibility_premise = []
    fragments = re.split(rf"({PRIVATE_CLAUSE_BREAK.pattern})", question)
    for position in range(0, len(fragments), 2):
        piece = fragments[position].strip()
        if not piece:
            continue
        if position and not re.fullmatch(r"[，,]+", fragments[position - 1]):
            eligibility_premise.clear()
        if scoped_refunds := INDIVIDUAL_REFUND_TOTALS.fullmatch(piece):
            for line in dict.fromkeys(item.upper() for item in ORDER_LINE.findall(scoped_refunds["lines"])):
                pieces.append(f"{line} 的退款金额是多少")
            premise.clear()
            eligibility_premise.clear()
            continue
        bound_eligibility = "，".join([*eligibility_premise, piece])
        if claim_eligibility_request(piece) or eligibility_premise and claim_eligibility_request(bound_eligibility):
            pieces.append(bound_eligibility)
            eligibility_premise.clear()
            premise.clear()
            continue
        if (not (ELIGIBILITY_BACKGROUND.search(piece) or CLAIM_SUBJECT.search(piece) or PARCEL_EVIDENCE.search(piece)
                 or REQUEST_VERB.search(piece) or STRONG_QUESTION.search(piece))
                and (ORDER_LINE.search(piece) or ORDER_SKU.search(piece) or ELIGIBILITY_COUNT.search(piece)
                     or ELIGIBILITY_OPENED.search(piece) or ELIGIBILITY_SEALED.search(piece)
                     or ELIGIBILITY_UNCERTAIN.search(piece))):
            eligibility_premise = [*eligibility_premise[-2:], piece]
        else:
            eligibility_premise.clear()
        if starts_claim(piece):
            pieces.append(piece)
            premise.clear()
            continue
        if (PARCEL_EVIDENCE.search(piece) and not (claim_progress_request(piece) or refund_record_request(piece))
                and (ASK.search(piece) or STRONG_QUESTION.search(piece) or REQUEST_VERB.search(piece))):
            premise.clear()
            continue
        # A named object starts a new read. An unqualified follow-up may reuse the prior object.
        own_scope = (ORDER_LINE.search(piece) or ORDER_SKU.search(piece) or CLAIM_IDENTIFIER.search(piece)
                     or ORDER_TOTAL.search(piece) or shop._product_mentions(piece))
        bound = "，".join([*premise, piece]) if not own_scope else piece
        if claim_progress_request(bound) or refund_record_request(bound):
            pieces.append(bound)
            premise = [bound] if mentions_refund(bound) and not refund_receipt_question(piece) else []
        elif MONEY_MENTION.search(piece):
            premise.clear()
        elif (mentions_refund(piece) or RETURN_APPLICATION.search(piece) or RETURNED_TO_MERCHANT.search(piece)
              or RETURN_PARCEL.search(piece) or CLAIM_SUBJECT.search(piece)
              or "申请" in piece or ORDER_LINE.search(piece) or ORDER_SKU.search(piece)):
            premise = [*premise[-1:], piece]
        elif REQUEST_VERB.search(piece) or STRONG_QUESTION.search(piece) or ASK.search(piece):
            premise.clear()
    kinds = {claim_kind(piece) for piece in pieces} - {None}
    if pieces and len(kinds) <= 1 and not any(starts_claim(piece) or claim_eligibility_request(piece) or ORDER_LINE.search(piece)
            or CLAIM_IDENTIFIER.search(piece) or ORDER_SKU.search(piece) or shop._product_mentions(piece) for piece in pieces):
        return ["，".join(pieces)]
    return pieces


def claim_line(shop, order, question):
    """Return the selected order line or an explicit signal to clarify its identity."""
    products = set(shop._product_mentions(question))
    products.update(value.upper() for value in ORDER_SKU.findall(question))
    lines = {value.upper() for value in ORDER_LINE.findall(question)}
    if not (products or lines or ITEM_SCOPE.search(question) or CLAIM_LOCAL_SCOPE.search(question)):
        return None, False
    selected = [line["line_id"] for line in order["lines"] if (not products or line["product_id"] in products)
                and (not lines or line["line_id"] in lines)]
    if len(selected) != 1 or len(lines) > 1 or len(products) > 1:
        return None, True
    return selected[0], False


def claim_facts(claims, question, line_id):
    """Return only records bound to the requested order line and claim kind."""
    if line_id is not None:
        claims = [claim for claim in claims if claim["line_id"] == line_id]
    if kind := claim_kind(question):
        claims = [claim for claim in claims if claim["kind"] == kind]
    if identifiers := {value.lower() for value in CLAIM_IDENTIFIER.findall(question)}:
        claims = [claim for claim in claims if claim["id"] in identifiers]
    return claims


def claim_eligibility_inputs(shop, order, question):
    """Only explicit, non-conflicting checkout inputs reach the quote engine."""
    line_ids = {value.upper() for value in ORDER_LINE.findall(question)}
    product_ids = set(shop._product_mentions(question)) | {value.upper() for value in ORDER_SKU.findall(question)}
    lines = [row["line_id"] for row in order["lines"] if (line_ids or product_ids)
             and (not line_ids or row["line_id"] in line_ids) and (not product_ids or row["product_id"] in product_ids)]
    operands = ORDER_LINE.sub(" ", ORDER_SKU.sub(" ", question))
    counts = {date_number(value) for value in ELIGIBILITY_COUNT.findall(operands)}
    if len(lines) == 1:
        purchase = next(row for row in order["lines"] if row["line_id"] == lines[0]).get("purchase")
        if purchase:
            quantities = re.findall(r"(?<![\d.第])([1-9]\d{0,5}|[一二两三四五六七八九十]+)\s*([件个台根副条双套盒瓶架袋片包])(?![行目])", operands)
            counts = ({date_number(value) for value, _ in quantities}
                      if all(unit == purchase["unit"] for _, unit in quantities) else set())
    sealed = bool(ELIGIBILITY_SEALED.search(question))
    opened = bool(ELIGIBILITY_OPENED.search(ELIGIBILITY_SEALED.sub("", question)))
    kinds = {kind for term, kind in (("退货", "return"), ("换货", "exchange")) if term in question}
    if ELIGIBILITY_UNCERTAIN.search(question):
        counts = set() if re.search(r"件数|数量", question) else counts
        sealed = opened = False
    if short := SHORT_ELIGIBILITY.search(question):
        kinds.add("return" if short["verb"] == "退" else "exchange")
    missing = [name for name, allowed in (("line_id", len(lines) == 1 and len(line_ids) <= 1 and len(product_ids) <= 1),
                                          ("quantity", len(counts) == 1), ("opened", sealed != opened),
                                          ("kind", len(kinds) == 1)) if not allowed]
    if missing:
        return None, missing
    return {"order_id": order["id"], "line_id": lines[0], "quantity": next(iter(counts)),
            "opened": opened, "kind": next(iter(kinds))}, []


def invoice_inquiries(question):
    """Eligibility comes from payment policy. Issuance requires an invoice record."""
    requests = set()
    pending = False
    for clause in PRIVATE_CLAUSE_BREAK.split(question):
        clause = clause.strip()
        if not clause:
            continue
        named = bool(re.search(INVOICE_ITEM, clause))
        status = (INVOICE_STATUS.search(clause) and (INVOICE_STATUS_ASK.search(clause)
                  or REQUEST_VERB.search(clause) or INVOICE_STATUS.fullmatch(clause)))
        eligible = INVOICE_REQUEST.search(clause) or re.fullmatch(INVOICE_ITEM, clause)
        if (named or pending) and status:
            requests.add("status")
        elif eligible:
            requests.add("eligibility")
        pending = named and not (status or eligible)
    return requests


def requested_shipments(question, *, other_requests, purchased_units=False):
    """Pass delivery requests without unrelated claim or payment qualifiers."""
    parts = []
    pending_subject = ""
    for value in PRIVATE_CLAUSE_BREAK.split(question):
        if order_operation(value):
            pending_subject = ""
            continue
        piece = REQUEST_CHANGE.sub("", value).strip()
        if not piece:
            continue
        piece = PARCEL_RELATION.sub(lambda item: "退件" if item["returned"] else "补寄", piece)
        if (mentions_refund(piece) or refund_record_request(piece) or FREIGHT_CHARGE.search(piece)
                or claim_eligibility_request(piece) or order_flow_request(piece)
                or (claim_progress_request(piece) or CLAIM_NEXT_STAGE.search(piece))
                and not PARCEL_STATUS_QUESTION.search(piece)):
            pending_subject = ""
            continue
        milestone = parcel_event_read(piece)
        incident = DELIVERY_ISSUE.search(piece) and not (milestone and milestone.actor == "warehouse")
        explicit_target = PARCEL_IDENTIFIER.search(piece) or PARCEL_ORDINAL.search(piece)
        parties = [role for role, pattern in (("退件", CUSTOMER_TO_WAREHOUSE), ("补发", WAREHOUSE_TO_CUSTOMER_AGAIN))
                   if pattern.search(piece)]
        parcel = (milestone or parcel_manifest_read(piece) or SHIPMENT_SUBJECT.search(piece) or RETURN_PARCEL.search(piece) or REPLACEMENT.search(piece)
                  or ORDER_LOCATION.search(piece) or explicit_target or parties or TRANSPORT_READ_SUBJECT.search(piece))
        eta = PARCEL_ETA.search(piece)
        focused = PARCEL_REQUEST_PREFIX.sub("", piece)
        command = REQUEST_VERB.match(focused)
        ask = (milestone or command or ASK.search(piece) or STRONG_QUESTION.search(piece) or PARCEL_REQUEST_END.search(piece)
               or PARCEL_TOPIC.fullmatch(PRIVATE_ORDER.sub("", piece).strip())
               or purchased_units and recorded_unit_request(piece))
        if ask and pending_subject and not (incident or explicit_target or parties or RETURN_PARCEL.search(piece)
                                           or REPLACEMENT.search(piece)) and (milestone or eta or TRANSPORT_READ_SUBJECT.search(piece)):
            parts.append(f"{pending_subject} {piece}")
        elif incident or (parcel or not other_requests and SHIPMENT.search(piece)) and ask:
            text = focused[command.end():].strip() if command and not milestone else piece
            parts.append(f"{parties[0]} {text}" if len(parties) == 1 else text)
        elif parcel or ORDER_LINE.fullmatch(piece) or ORDER_SKU.fullmatch(piece):
            pending_subject = f"{parties[0]} {piece}" if len(parties) == 1 else piece
            continue
        pending_subject = ""
    return "，".join(parts)


def plan_parcel_reads(order, phrases):
    """Keep each explicit transport request tied to its authorized record or role."""
    by_identifier = {str(parcel[key]).upper(): parcel["direction"] for parcel in order.get("parcels", ())
                     for key in ("id", "tracking")}
    direction_topic = {"outbound": "shipping", "return": "return_shipping", "replacement": "replacement_shipping"}
    plan = []
    bound = False
    for phrase in phrases:
        identifiers = {identifier.upper() for identifier in PARCEL_IDENTIFIER.findall(phrase)}
        ordinal = PARCEL_ORDINAL.search(phrase)
        party = CUSTOMER_TO_WAREHOUSE.search(phrase) or WAREHOUSE_TO_CUSTOMER_AGAIN.search(phrase)
        milestone = parcel_event_read(phrase)
        if (identifiers or ordinal or party or TRANSPORT_READ_SUBJECT.search(phrase)
                or milestone or parcel_manifest_read(phrase)
                or any(line.get("purchase") for line in order["lines"]) and recorded_unit_request(phrase)):
            bound = True
        explicit = dict(shipment_questions(phrase))
        directional = {topic for topic in explicit if topic != "split_shipping"}
        if "delivery_issue" in directional or len(directional) > 1:
            return []
        if directional:
            topic, = directional
        elif ORIGINAL_TRANSPORT.search(phrase):
            topic = "split_shipping" if ordinal and ordinal[1] not in {"1", "一"} else "shipping"
            if not re.search(r"原单|原购|原订单", phrase):
                phrase = "原购 " + phrase
        elif identifiers:
            topic = (direction_topic.get(by_identifier.get(next(iter(identifiers))), "shipping")
                     if len(identifiers) == 1 else "shipping")
        elif "split_shipping" in explicit or ordinal and ordinal[1] not in {"1", "一"}:
            topic = "split_shipping"
        else:
            topic = "shipping"
        if (party or milestone) and not identifiers and UNCONFIRMED_TRANSFER.search(phrase):
            plan.append((topic, "这段寄送安排尚未确认，无法匹配到实际承运记录。", None))
        else:
            plan.append((topic, explicit.get(topic, "本次范围内没有可核对的承运记录。"), phrase))
    return plan if bound else []


def dated_order_reads(question, shop_day):
    """Partition independently anchored reads across two or more order snapshots."""
    if not WHEN.search(question) or re.search(r"假设|假如|假定|如果|要是", question):
        return []

    def is_read(text):
        if REQUEST_CHANGE.search(text) or MANUAL.search(text):
            return False
        return bool(starts_claim(text) or claim_eligibility_request(text) or order_flow_request(text)
                    or claim_progress_request(text) or refund_record_request(text)
                    or invoice_inquiries(text) or net_payment_request(text)
                    or paid_outflow(text) or requested_shipments(text, other_requests=True))

    clauses = inquiry_partition(question, is_read, follows=lambda text: bool(
        re.fullmatch(rf"(?:截至|截止(?:到)?|按|在)\s*(?:{WHEN.pattern})\s*", text)))
    reads = []
    for clause in clauses:
        if not is_read(clause):
            return []
        days = reference_days(clause, shop_day)
        if len(days) > 1 or None in days:
            return []
        if not days and not re.search(r"现在|目前|当前|此刻|今天", clause):
            return []
        reads.append((clause, next(iter(days), shop_day)))
    return reads if len({day for _, day in reads}) > 1 else []


def order_parts_reply(parts):
    actions = {part["action"] for part in parts}
    reply = {"action": "clarify" if "clarify" in actions else "answer" if "answer" in actions else "uncovered",
             "text": "\n".join(part["text"] for part in parts), "parts": parts, "facts": {},
             "next_actions": [part["next_action"] for part in parts if "next_action" in part]}
    if any(part["source"] != parts[0]["source"] for part in parts):
        return reply
    facts = {key: value for part in parts for key, value in part.get("facts", {}).items()}
    shipment_facts = [part["facts"] for part in parts if "direction" in part.get("facts", {})]
    if len(shipment_facts) > 1:
        facts = {key: value for part in parts if "direction" not in part.get("facts", {})
                 for key, value in part.get("facts", {}).items()}
        directions = {shipment["direction"]: shipment for shipment in shipment_facts}
        if len(directions) == len(shipment_facts):
            facts["shipments_by_direction"] = directions
    claim_facts_by_part = [part.get("facts", {}) for part in parts if part.get("topic") == "after_sales"]
    if len(claim_facts_by_part) > 1:
        # The parts keep their line scope. A flat amount must never represent two different reads.
        for key in {key for scoped in claim_facts_by_part for key in scoped}:
            facts.pop(key, None)
    return dict(reply, source=parts[0]["source"], facts=facts)


def asks_arrival_estimate(question):
    return bool(PARCEL_ETA.search(question) and (
        PARCEL_PREDICTION.search(question) or not (PARCEL_RECORDED_TIME.search(question) or parcel_event_read(question))
    ))


def paid_outflow(question, context=""):
    contextual = f"{context} {question}"
    if (SETTLED_CHARGE.search(question) or SETTLED_UNIT.search(question)) and SETTLEMENT_CONTEXT.search(contextual):
        return True
    return bool(COLLOQUIAL_OUTFLOW.search(question) and HISTORIC_SETTLEMENT.search(contextual)
                and not FORWARD_SETTLEMENT.search(question))


def net_payment_request(text):
    return bool(NET_PAYMENT.search(text) and (MONEY_MENTION.search(text) or REQUEST_VERB.search(text)))


def bind_net_payment_premises(question):
    fragments = PAYMENT_PUNCTUATION.split(question)
    for index in range(2, len(fragments), 2):
        if fragments[index - 1] not in {",", "，"} or not net_payment_request(fragments[index]):
            continue
        previous = fragments[index - 2].strip()
        if (previous and not MONEY_MENTION.search(previous) and not REQUEST_VERB.search(previous)
                and (AMOUNT_EXCLUDES_OTHER_FIGURES.search(previous) or EXTERNAL_NET_PAYMENT.search(previous)
                     or HYPOTHETICAL_NET_PAYMENT.search(previous) or ORDER_LINE.search(previous))):
            # Place the authority after the read so a resumed-read marker at
            # the start of the question cannot sever its own premise.
            fragments[index] = f"{fragments[index].strip()}、{previous}"
            fragments[index - 2:index] = ["", ""]
    return "".join(fragments)


def separate_net_payment(question):
    fragments = PRIVATE_SEGMENTS.split(question)
    requests = []
    for index in range(0, len(fragments), 2):
        if net_payment_request(fragments[index]):
            requests.append(fragments[index].strip())
            fragments[index] = ""
    return "".join(fragments), requests


def payment_inquiries(shop, question):
    segments = [value.strip() for value in PRIVATE_CLAUSE_BREAK.split(question) if value.strip()]
    selectors = {name for product in shop.products.values() for name in (product["name"], product["category"])}
    clauses = []
    freight = False
    pending_freight = False
    pending_item = ""
    for index, clause in enumerate(segments):
        previous = segments[index - 1] if index else ""
        if PAYMENT_LINE_EXCLUSION.search(clause) and not MONEY_MENTION.search(clause):
            pending_item = ""
            continue
        explicit_line = bool(ORDER_LINE.search(clause) or ORDER_SKU.search(clause))
        direct_item = explicit_line or bool(shop._product_mentions(clause))
        if direct_item or ORDER_TOTAL.search(clause):
            pending_item = ""
        premise = previous if not (ASK.search(previous) or REQUEST_VERB.search(previous)
                                   or mentions_refund(previous) or MONEY_MENTION.search(previous)) else ""
        outflow = paid_outflow(clause, f"{pending_item} {premise}")
        named_freight = FREIGHT_CHARGE.search(clause) and not FREIGHT_ASIDE.search(clause)
        asks_amount = bool(MONEY_MENTION.search(clause))
        if named_freight:
            freight |= asks_amount
            pending_freight = not asks_amount
            pending_item = ""
            continue
        if pending_freight:
            if (ORDER_TOTAL.search(clause) or ITEM_SCOPE.search(clause) or ORDER_LINE.search(clause)
                    or shop._product_mentions(clause) or AMOUNT_EXCLUDES_OTHER_FIGURES.search(clause)):
                pending_freight = False
            elif asks_amount:
                freight = True
                pending_freight = False
                continue
            elif ASK.search(clause) or REQUEST_VERB.search(clause):
                pending_freight = False
        if (AMOUNT_EXCLUDES_OTHER_FIGURES.search(clause) or PAYMENT_REPRICE.search(clause) or PUBLIC_PRICE_REQUEST.search(clause)
                or PAYMENT_DUE.search(clause) or CARD_BALANCE_LOOKUP.search(clause)
                or mentions_refund(clause) or refund_record_request(clause) or claim_progress_request(clause)
                or REFUND_BANK_POSTING.search(clause) or mentions_refund(previous) and refund_receipt_question(clause)):
            pending_item = ""
            continue
        if not (PAYMENT.search(clause) or CHECKOUT_AMOUNT.search(clause) or outflow):
            selector_only = not (ASK.search(clause) or STRONG_QUESTION.search(clause) or PARCEL_EVIDENCE.search(clause)
                                 or ITEM_FOCUS_CANCELED.search(clause) or ORDER_TOTAL.search(clause))
            if direct_item and selector_only and (explicit_line or not REQUEST_VERB.search(clause)):
                pending_item = clause
            elif STRONG_QUESTION.search(clause) or PARCEL_EVIDENCE.search(clause) or ITEM_FOCUS_CANCELED.search(clause):
                pending_item = ""
            continue
        if pending_item and (ORDER_LINE.search(pending_item) or ORDER_SKU.search(pending_item)
                             or ITEM_SCOPE.search(clause) or SETTLED_UNIT.search(clause)):
            clause = f"{pending_item}，{clause}"
        elif not ORDER_TOTAL.search(clause) and (previous in selectors or re.fullmatch(r"(?:L|SKU)[0-9]+", previous, re.I)
                or outflow and premise and not paid_outflow(clause)
                or (CHECKOUT_AMOUNT.search(clause) and not (SHIPMENT.search(previous) or mentions_refund(previous)
                                                            or CHECKOUT_AMOUNT.search(previous) or ASK.search(previous))
                    and (LEDGER_CONTEXT.search(previous) or ITEM_SCOPE.search(previous)
                         or shop._product_mentions(previous)))):
            clause = f"{previous}，{clause}"
        clauses.append(clause)
        pending_item = ""
    return clauses, freight


def purchase_payment(shop, order, question, excluded_lines=()):
    """Keep private purchase amounts scoped to the actual line or whole-order snapshot."""
    lines = order["lines"]
    mentioned = set(shop._product_mentions(question))
    mentioned.update(match.upper() for match in ORDER_SKU.findall(question))
    categories = {p["category"] for p in shop.products.values() if p["category"] in question}
    line_ids = {m.upper() for m in ORDER_LINE.findall(question)}
    wants_line = bool(mentioned or categories or line_ids or ITEM_SCOPE.search(question))
    if ORDER_TOTAL.search(question) and wants_line:
        return "请确认是要看商品行的实付，还是整笔订单的实付总额。", {}, ["amount_scope"]
    amount_text = PRIVATE_ORDER.sub("", question)
    unmapped = PAYMENT_FRAME_WORDS.sub("", WHEN.sub("", amount_text))
    unnamed_total = CHECKOUT_AMOUNT.search(amount_text) or re.search(
        r"付款|支付|实付|实际(?:上)?付|付了多少|花了多少|付了没|有没有付|整单|订单|这单|合计|一共|总共|扣(?:走|了|款)", amount_text)
    explicit_outflow = paid_outflow(question)
    if (not wants_line and not ORDER_TOTAL.search(question) and not explicit_outflow and not net_payment_request(question)
            and (unmapped or not unnamed_total)):
        return "请确认要核对的订单商品行，或说明要查整单实付。", {}, ["amount_scope"]
    if not wants_line:
        cents = order["paid_cents"]
        message = f"整笔订单记录实付 {cents // 100}.{cents % 100:02d} 元（模拟）。"
        if re.search(CARD_CONTEXT, question):
            message += "银行卡实际扣款以银行账单为准。"
        facts = {"paid": order["paid"], "paid_cents": cents, "amount_scope": "order"}
    else:
        candidates = [row for row in lines if (not line_ids or row["line_id"] in line_ids)
                      and (not mentioned or row["product_id"] in mentioned)
                      and (not categories or shop.products[row["product_id"]]["category"] in categories)]
        group_total = (len(line_ids) > 1 and LINE_TOTAL.search(question)
                       and not re.search(r"各(?:自|花|付)|分别|每(?:行|件|个)|单价", question))
        if group_total and {row["line_id"] for row in candidates} == line_ids:
            totals = {row["line_id"]: row["quantity"] * row["paid_unit_cents"] for row in candidates
                      if row["line_id"] not in excluded_lines}
            if not totals:
                return "请确认本次参与合计的已购商品行。", {}, ["line_id"]
            subtotal = sum(totals.values())
            names = "、".join(totals)
            message = (f"{names} 所选各行合计实付 {subtotal // 100}.{subtotal % 100:02d} 元（模拟）。"
                       if order["paid"] else "截至咨询参考日，订单暂无付款记录。")
            return message, {"paid": order["paid"], "line_ids": list(totals), "line_totals_cents": totals,
                             "line_paid_cents": subtotal, "amount_scope": "line_group"}, []
        named_category = not mentioned and any(
            not re.search(r"(?:^|[\s，。？、]|的|[这那][个副条根款件]|订单[里中]|买了)$", question.split(category, 1)[0])
            for category in categories)
        uniquely_owned = len(lines) == 1 and ORDERED_ITEM.search(question)
        if (line_ids.intersection(excluded_lines)
                or not (line_ids or mentioned or categories or uniquely_owned) or len(candidates) != 1 or len(mentioned) > 1
                or len(categories) > 1 or len(line_ids) > 1 or named_category):
            choices = "、".join(f'{row["line_id"]} {shop.products[row["product_id"]]["name"]}' for row in lines)
            return f"未能唯一对应所问的已购商品。请从订单中确认商品行（{choices}）。", {}, ["line_id"]
        line = candidates[0]
        count, unit = line["quantity"], line["paid_unit_cents"]
        name = shop.products[line["product_id"]]["name"]
        subtotal = unit * count
        message = (f'{name}（{line["line_id"]}）每件实付 {unit // 100}.{unit % 100:02d} 元，'
                   f'{count} 件共实付 {subtotal // 100}.{subtotal % 100:02d} 元（模拟）。')
        facts = {"paid": order["paid"], "line_id": line["line_id"], "product_id": line["product_id"],
                 "quantity": count, "paid_unit_cents": unit, "line_paid_cents": subtotal, "amount_scope": "line"}
    if not order["paid"]:
        message = "截至咨询参考日，订单暂无付款记录。"
    return message, facts, []


def net_purchase_payment(shop, order, question, applications, excluded_lines):
    if EXTERNAL_NET_PAYMENT.search(question):
        return "商城账本无法确认银行卡或支付渠道的实际净扣款。请核对该渠道的账单。", None, []
    if HYPOTHETICAL_NET_PAYMENT.search(question):
        return "尚未确认或记账的退款无法用于核对这笔订单的净实付。结算后可再查询。", None, []
    if applications is None:
        return "当前资料没有所选历史日期的完整退款账本，无法核对当日净实付。", None, []
    text, facts, missing = purchase_payment(shop, order, question, excluded_lines)
    if missing:
        return text, facts, missing
    line_ids = facts.get("line_ids") or ([facts["line_id"]] if "line_id" in facts else [])
    entries = [claim for claim in applications if not line_ids or claim["line_id"] in line_ids]
    gross = facts.get("line_paid_cents", order["paid_cents"])
    refunded = recorded_refund_total(order, entries)
    if refunded > gross:
        raise CommerceError(503, "ledger_inconsistent", "所选商品行的模拟退款超过实付金额，请核对本地账本。")
    net = gross - refunded
    scope = "整笔订单" if not line_ids else "、".join(line_ids) + " 所选商品行"
    message = (f"{scope}的商城模拟账本净实付为 {net // 100}.{net % 100:02d} 元，"
               "按原实付减已记账退款计算。")
    result = {"amount_scope": facts["amount_scope"] + "_net", "gross_paid_cents": gross,
              "mock_refunded_cents": refunded, "net_paid_cents": net}
    if line_ids:
        result["line_ids"] = line_ids
    return message, result, []


class CommerceAPI:
    def __init__(self, catalog, claims, access, guidance, handoff=None, *, inventory=None, knowledge=None,
                 public_catalog=None):
        self.catalog, self.claims, self.access = catalog, claims, access
        self.guidance = guidance
        self.handoff = handoff
        self.inventory = inventory
        self.knowledge = knowledge
        self.public_catalog = public_catalog
        self.operator_storefront = None
        self.mixed_authority = None
        public = getattr(catalog, "public_shop", catalog.shop)
        self.public_shop = copy(public)
        self.public_shop.orders = {}
        self.public_shop.sources = {key: row for key, row in public.sources.items() if key[1] != "orders"}

    def dispatch(self, method, url, authenticate, authorize_operator, read_body, authorization):
        route = url.path[len(PREFIX):].split("/")
        if any(not segment for segment in route):
            raise CommerceError(404, "not_found", "未找到业务接口。")
        if method == "GET" and route == ["catalog"]:
            options = filters_for(url.query, ("q", "category", "available", "max_price_cents", "limit", "offset"))
            for key in ("max_price_cents", "limit", "offset"):
                if key in options:
                    options[key] = _number(options[key])
            if "available" in options:
                value = options["available"]
                if value not in ("true", "false"):
                    raise CommerceError(400, "invalid_filter", "available 应为 true 或 false。")
                options["available"] = value == "true"
            options["query"] = options.pop("q", "")
            result = self.catalog.search(**options)
            if not {"available", "max_price_cents"} & options.keys():
                result["guidance_items"] = self.guidance.search(
                    query=options["query"], category=options.get("category"))["items"]
            return 200, result
        if method == "GET" and len(route) == 2 and route[0] == "catalog":
            filters_for(url.query, ())
            return 200, {"product": self.catalog.get_product(route[1])}
        if method == "GET" and len(route) == 2 and route[0] == "inventory" and self.inventory is not None:
            filters_for(url.query, ())
            record = self.inventory.product(route[1])
            if record is None:
                raise CommerceError(404, "inventory_not_found", "暂无该款的库存记录。")
            name, variants = record
            return 200, {"product_id": route[1], "name": name, "variants": variants,
                         "as_of": self.inventory.as_of, "source": self.inventory.source(route[1])}
        if method == "POST" and route == ["compatibility"]:
            filters_for(url.query, ())
            return 200, {"compatibility": self.catalog.compatibility(read_body())}
        if method == "GET" and route == ["guidance"]:
            options = filters_for(url.query, ("q", "category"))
            return 200, self.guidance.search(query=options.pop("q", ""), **options)
        if method == "POST" and route == ["guidance"]:
            filters_for(url.query, ())
            return 200, self.guidance.answer(read_body())
        if self.knowledge is not None and route == ["knowledge"]:
            if method == "GET":
                options = filters_for(url.query, ("q",))
                return 200, self.knowledge.listing(options.get("q", ""))
            if method == "POST":
                filters_for(url.query, ())
                return 200, self.knowledge_chat(read_body())
        if self.public_catalog is not None and route == ["public-specs"]:
            if method == "GET":
                options = filters_for(url.query, ("q",))
                return 200, self.public_catalog.listing(options.get("q", ""))
            if method == "POST":
                filters_for(url.query, ())
                body = exact_keys(read_body(), ("question",), ("product_id",))
                return 200, self.public_catalog.answer(body["question"], body.get("product_id"))
        if route[:1] == ["operator"]:
            authorize_operator()
            if method == "GET" and self.handoff is not None and len(route) == 4 and route[:2] == ["operator", "order-line-tickets"] and route[3] == "product":
                from operator_products import ticket_product

                filters_for(url.query, ())
                return 200, {"id": route[2], "product_detail": ticket_product(self.handoff, self.operator_storefront, route[2])}
            if self.handoff is not None and len(route) == 4 and route[:2] == ["operator", "order-line-tickets"] and route[3] == "review":
                from manual_reviews import preview, settle
                filters_for(url.query, ())
                if method == "GET":
                    return 200, {"review": preview(self.claims,self.handoff,route[2])}
                if method == "POST":
                    return 200, {"decision": settle(self.claims,self.handoff,route[2],read_body())}
            if method == "GET" and route == ["operator", "customers"]:
                filters_for(url.query, ())
                return 200, {"customers": sorted(self.access.customer_ids)}
            if method == "POST" and len(route) == 4 and route[1] == "customers" and route[3] == "invites":
                filters_for(url.query, ())
                payload = exact_keys(read_body(), ("ttl_minutes",))
                return 201, {"invite": self.access.invite(route[2], payload["ttl_minutes"])}
            if len(route) >= 4 and route[1] == "customers" and route[3] == "sessions":
                filters_for(url.query, ())
                customer_id = route[2]
                if method == "GET" and len(route) == 4:
                    return 200, {"sessions": self.access.sessions(customer_id)}
                if method == "POST" and len(route) == 4:
                    payload = read_body()
                    exact_keys(payload, ("ttl_minutes",))
                    return 201, {"session": self.access.issue(customer_id, payload["ttl_minutes"])}
                if method == "POST" and len(route) == 6 and route[5] == "revoke":
                    exact_keys(read_body(), ())
                    self.access.revoke_session(route[4], customer_id=customer_id)
                    return 200, {"revoked": True}
            if method == "GET" and route == ["operator", "claims"]:
                options = filters_for(url.query, ("status",))
                return 200, {"claims": self.claims.operator_list(options.get("status"))}
            if method == "GET" and len(route) == 3 and route[:2] == ["operator", "claims"]:
                from operator_products import claim_product

                filters_for(url.query, ())
                claim = self.claims.operator_detail(route[2])
                claim["product_detail"] = claim_product(self.catalog, self.operator_storefront, claim)
                return 200, {"claim": claim}
            if method == "POST" and len(route) == 4 and route[:2] == ["operator", "claims"] and route[3] == "transition":
                from operator_products import claim_product

                filters_for(url.query, ())
                claim = self.claims.transition(route[2], read_body())
                claim["product_detail"] = claim_product(self.catalog, self.operator_storefront, claim)
                return 200, {"claim": claim}
            raise CommerceError(404, "not_found", "未找到值班业务接口。")
        if method == "POST" and route == ["session", "redeem"]:
            filters_for(url.query, ())
            body = exact_keys(read_body(), ("code",))
            return 200, self.access.redeem(body["code"])
        customer = authenticate()
        if method == "GET" and len(route) == 2 and route[0] == "orders":
            options = filters_for(url.query, ("as_of",))
            return 200, {"order": self.catalog.get_order(customer, route[1], **options)}
        if method == "GET" and len(route) == 3 and route[0] == "orders" and route[2] == "service":
            from commerce_queries import order_service_summary

            filters_for(url.query, ())
            return 200, {"service": order_service_summary(self.catalog, self.claims, customer, route[1])}
        filters_for(url.query, ())
        if method == "GET" and route == ["session"]:
            return 200, {"customer_id": customer}
        if method == "POST" and route == ["session", "revoke"]:
            exact_keys(read_body(), ())
            self.access.revoke(authorization)
            return 200, {"revoked": True}
        if method == "GET" and route == ["orders"]:
            return 200, {"orders": self.catalog.list_orders(customer)}
        if method == "POST" and route == ["chat"]:
            return 200, self.answer(customer, read_body())
        if self.handoff is not None and route[:2] == ["support", "order-line-tickets"]:
            from order_line_tickets import dispatch_line_tickets
            from manual_reviews import attach_decisions
            status, response = dispatch_line_tickets(self.handoff, customer, method, route[2:], read_body)
            if "tickets" in response:
                response["tickets"] = attach_decisions(self.handoff,response["tickets"])
            elif response.get("ticket"):
                response["ticket"], = attach_decisions(self.handoff,[response["ticket"]])
            return status,response
        if self.handoff is not None and route[:2] == ["support", "tickets"]:
            if method == "GET" and len(route) == 2:
                return 200, {"tickets": self.handoff.list(customer)}
            if method == "POST" and len(route) == 2:
                ticket, created = self.handoff.create(customer, read_body())
                return (201 if created else 200), {"ticket": ticket}
            if method == "POST" and len(route) == 4 and route[3] == "cancel":
                exact_keys(read_body(), ())
                return 200, {"ticket": self.handoff.cancel(customer, route[2])}
        if method == "POST" and route == ["after-sales", "recover"]:
            payload = read_body()
            exact_keys(payload, ("request_id",))
            return 200, {"claim": self.claims.recover(customer, payload["request_id"])}
        if method == "GET" and len(route) == 3 and route[:2] == ["after-sales", "order-context"]:
            from parcel_context import order_context
            return 200, order_context(self.catalog, customer, route[2])
        if method == "POST" and route == ["after-sales", "service-guide"]:
            from service_guide import lookup, recommend
            payload = read_body()
            exact_keys(payload, ("order_id", "line_id", "question"),
                       ("prior", "multiple", "line_navigation", "confirm_line", "plan_queries", "cross_orders", "explain",
                        "product_answers", "confirmed_product_query", "previous_question"))
            result = recommend(self.catalog, customer, payload)
            if payload.get("product_answers") and result.get("intent") in ("claim", "settlement", "parcel"):
                scope = result["scope"]
                result["service_record"] = lookup(self.catalog, self.claims, customer, scope["order_id"],
                                                  scope["line_id"], result["intent"])
            return 200, result
        if method == "GET" and len(route) == 5 and route[:2] == ["after-sales", "line-service"]:
            from service_guide import lookup
            return 200, lookup(self.catalog, self.claims, customer, *route[2:])
        if method == "POST" and route == ["after-sales", "quote"]:
            return 200, {"quote": self.claims.quote(customer, read_body())}
        if method == "POST" and len(route) == 4 and route[:2] == ["after-sales", "claims"] and route[3] == "handoff":
            return 200, {"claim": self.claims.record_handoff(customer, route[2], read_body())}
        if route[:2] == ["after-sales", "claims"]:
            if method == "GET" and len(route) == 2:
                return 200, {"claims": self.claims.list(customer)}
            if method == "POST" and len(route) == 2:
                claim, created = self.claims.create(customer, read_body())
                return (201 if created else 200), {"claim": claim}
            if method == "GET" and len(route) == 3:
                return 200, {"claim": self.claims.detail(customer, route[2])}
            if method == "POST" and len(route) == 4 and route[3] == "cancel":
                return 200, {"claim": self.claims.cancel(customer, route[2], read_body())}
        raise CommerceError(404, "not_found", "未找到业务接口。")

    def guidance_chat(self, question, selected=None, slots=None):
        if PRIVATE_ORDER.search(normalize("NFKC", question)):
            return None
        if selected is not None and (not isinstance(selected, str) or selected not in self.guidance.products):
            raise CommerceError(400, "invalid_product_id", "请选择在册的商品编号。")
        matches = self.guidance.mentions(question)
        electronic = self.public_shop._product_mentions(question)
        if electronic:
            if matches:
                return {"action": "clarify", "topic": "product", "text": "这句话提到了不同类目的商品。请先确认每个问题对应哪一款。",
                        "product_id": None, "slots": {}, "missing": ["product_id"], "evidence": []}
            return None
        if not (matches or selected):
            return None
        if selected and not matches:
            fit = self.guidance.products[selected].get("fit")
            has_measurement = fit and quantities(norm(question), fit)
            follow_up = re.search(
                rf"{MEASURE_NAMES}|这款|这把|这件|这只|这双|同款|它|怎么装|怎么用|操作|(?:能用|合适|选哪个|装得下)", question)
            if not (has_measurement or follow_up or slots):
                return None
        payload = {"question": question}
        if selected:
            payload["product_id"] = selected
        if slots is not None:
            payload["slots"] = slots
        return self.guidance.answer(payload)

    def evidence(self, identifier, version):
        for service in (self.guidance, self.inventory, self.knowledge, self.public_catalog):
            if service is not None and (source := service.evidence(identifier, version)) is not None:
                return source
        return None

    def stock_chat(self, question, context):
        stock = self.inventory.answer(question, context) if self.inventory else None
        if stock is None:
            return None
        parts = [stock]
        questions = [part for part in re.split(r"[，,。；;!?！？]|顺便|另外", question)
                     if part.strip() and (not STOCK.search(part) or PAYMENT.search(part))]
        state = {key: value for key, value in context.items() if key in {"as_of", "product_id", "guidance_product_id"}}
        product_id = stock["facts"].get("inventory_product_id")
        if product_id in self.public_shop.products:
            state["product_id"] = product_id
        if product_id in self.guidance.products:
            state["guidance_product_id"] = product_id
        if questions and product_id is not None:
            rest = "，".join(questions)
            guidance = self.guidance_chat(rest, state.get("guidance_product_id"))
            if guidance:
                for item in guidance.get("parts", [guidance]):
                    if item["action"] != "uncovered" or not STOCK.search(item["text"]):
                        parts.append({"topic": item["topic"], "action": item["action"], "text": item["text"],
                                      "facts": item["slots"], "missing": item["missing"], "citations": item["evidence"]})
            elif product_id in self.public_shop.products:
                rules = copy(self.public_shop)
                rules.classify = rules.dense = rules.rerank = None
                result = rules.resolve([{"role": "user", "content": rest}], state)
                parts.extend(item for item in result["parts"] if item["topic"] != "unknown")
        reply = self.public_shop._reply(parts, state)
        # Structural inventory and catalogue replies do not call a learned router.
        reply["mode"] = {"generator": "rules", "reranker": "none"}
        return reply

    def _public_sources(self, question, history=(), context=None):
        normalized = norm(question)
        if private_order_topic(question):
            return {"private_order"}
        key = (context or {}).get("public_product_id")
        if (self.public_catalog and key in self.public_catalog.products and not self.public_catalog._mentions(normalized)
                and self.public_catalog._asks_contents(key, normalized)):
            return {"public_specification"}
        sources = set()
        if self.public_catalog and self.public_catalog.accepts(question, {}):
            sources.add("public_specification")
        if self.knowledge and (self.knowledge.accepts(question, {})
                               or history and self.knowledge.is_return_request(question)):
            sources.add("specification")
        if self.guidance.identifies(question) or not sources and self.guidance.mentions(question):
            sources.add("product_guidance")
        if self.public_shop._product_mentions(normalized):
            sources.add("merchant_catalogue")
        if not sources and current_policy_topics(question, POLICY_TOPICS):
            sources.add("policy")
        if not sources and context and self.public_catalog and self.public_catalog.accepts(question, context):
            sources.add("public_specification")
        if not sources and context and self.knowledge and self.knowledge.accepts(question, context):
            sources.add("specification")
        return sources

    def _is_public_selector(self, question):
        if self.public_catalog and self.public_catalog.selects_model(question):
            return True
        if self.knowledge and self.knowledge.selects_model(question):
            return True
        text = selection_text(norm(question))
        for catalog in (self.guidance.products, self.public_shop.products):
            if any(text in (norm(key), norm(product["name"])) for key, product in catalog.items()):
                return True
        return False

    def _public_clauses(self, question, history, context):
        def request(text):
            return text.endswith(("?", "？")) or ASK.search(text) or STRONG_QUESTION.search(text) or REQUEST_VERB.search(text)

        def command(text):
            verb = REQUEST_VERB.match(text)
            return bool(verb and text[verb.end():].strip(" ?？:："))

        def coordinated(before, after):
            left, right = self._public_sources(before, history, context), self._public_sources(after, history, context)
            return (left and right and left.isdisjoint(right)
                    and ({"policy"} in (left, right) or {"public_specification"} in (left, right))
                    and (request(before) or parts_service_request(before))
                    and (request(after) or parts_service_request(after)))

        return inquiry_partition(
            question,
            lambda text: (private_order_topic(text) and not is_order_selector(text)
                          or request(text) and self._public_sources(text, history, context)),
            preserve=lambda text: bool(CORRECTION.search(norm(text)) and not parts_service_request(text)),
            selector=lambda text: (is_order_selector(text) or self._is_public_selector(text)
                                   or history and self.knowledge and self.knowledge.is_return_request(text)),
            coordinated=coordinated,
            follows=lambda text: bool(self._public_sources(text, (), {}) & {
                "specification", "public_specification", "product_guidance", "merchant_catalogue",
            }),
            keep_question_marks=True,
            command=command,
        )

    def _public_request_plan(self, question, history, context):
        clauses = self._public_clauses(question, history, context)
        groups = [self._public_sources(clause, history, context) for clause in clauses]
        # A transaction request is gated on its own span. If the intact plan
        # already binds another request, do not turn its explicit model name
        # into a shared selection and require the field to recover it again.
        if {"private_order"} in groups and any(group & {"public_specification", "specification"} for group in groups):
            return clauses, groups, context

        # A leading model selection can qualify a later spec without swallowing a preceding policy request.
        prefix = re.match(r"^([^，,。；;!?！？]{1,100})[，,。；;]\s*(.+)", question, re.S)
        if prefix and self.knowledge and self.knowledge.selects_model(prefix[1]):
            selector = selection_text(norm(prefix[1]))
            product = self.knowledge._products_in(selector)[0]
            variants = self.knowledge._variants_in(selector, product)
            state = dict(context, knowledge_product_id=product,
                         knowledge_variant=variants[0] if len(variants) == 1 else None)
            selected_clauses = self._public_clauses(prefix[2], history, state)
            selected_groups = [self._public_sources(clause, history, state) for clause in selected_clauses]
            if {"policy"} in selected_groups and {"specification"} in selected_groups:
                return selected_clauses, selected_groups, state
        if prefix and self.public_catalog and self.public_catalog.selects_model(prefix[1]):
            selection = self.public_catalog.answer(prefix[1])
            product = selection["facts"].get("public_product_id")
            if product:
                state = dict(context, public_product_id=product)
                selected_clauses = self._public_clauses(prefix[2], history, state)
                selected_groups = [self._public_sources(clause, history, state) for clause in selected_clauses]
                if {"public_specification"} in selected_groups and any(
                        group in ({"policy"}, {"private_order"}, {"specification"}) for group in selected_groups):
                    return selected_clauses, selected_groups, state
        return clauses, groups, context

    def _knowledge_public_product(self, question, history, selected, variant):
        if (self.public_catalog is None or variant is not None
                or selected is not None and selected not in self.public_catalog.products):
            return None, False
        return self.public_catalog.dialogue_product(question, history, selected)

    def _public_identity_clarification(self, current):
        # Preserve the existing routing for explicit goods, business and private requests.
        if not current or self._public_sources(current) or not (
                STRONG_QUESTION.search(current) or ASK.search(current) or self.public_catalog._is_request(current)):
            return None
        answer = self.public_catalog._reply("clarify", "请确认这次要查的实际商品型号。", missing=["product_id"])
        return self._public_catalogue_response(answer)

    def _resume_public_model(self, question, history):
        if self.public_catalog and history:
            prior = next((row["content"] for row in reversed(history) if row["role"] == "user"), "")
            if prior:
                resumed = self.public_catalog.recovery(question, prior, confirmation_only=True)
                if (resumed != question and self._public_sources(prior) == {"public_specification"}
                        and not self._public_clauses(prior, (), {})):
                    return resumed
        return question

    def _confirm_reviewed_catalogue(self, question, history, selected=None):
        catalogue = self.public_catalog
        if catalogue is None:
            return None
        normalized = norm(question)
        scoped = normalized.startswith(REVIEWED_FOLLOWUP)
        if not scoped and not catalogue.is_reviewed_field_selection(question):
            return None
        turns = [row for row in history if row["role"] == "user"]
        prior_confirmations = []
        while turns:
            last = norm(turns[-1]["content"])
            if last.startswith(REVIEWED_FOLLOWUP):
                prior_confirmations.append(last)
            elif not scoped or not catalogue.is_reviewed_field_selection(last):
                break
            turns.pop()
        previous = turns.pop()["content"] if turns else ""
        explicit = catalogue._mentions(active_customer_text(norm(previous)))
        original_owner = None if explicit else self._reviewed_history_model(turns)
        consistent = explicit or original_owner and selected in (None, original_owner)
        if not scoped and not prior_confirmations and consistent:
            old = catalogue.confirm_reviewed_field(question, previous, original_owner, history=turns)
            if old is not None and old["action"] == "answer":
                return self._public_catalogue_response(old)
        else:
            old = None

        choices = {}
        parts = self._reviewed_prior_parts(previous, turns, original_owner or selected, choices)
        if not scoped:
            offered = self.public_shop.public_clarification_actions(parts)
            if any(item["text"].startswith(REVIEWED_FOLLOWUP) for item in offered):
                notice = catalogue._reply("clarify", "请使用对应商品和原问的选项确认要核对的字段。", missing=["field"])
                result = self._public_catalogue_response(notice)
                result["next_actions"] = offered
                return result
            return self._public_catalogue_response(old) if old else None

        completed = set()

        def remaining_parts():
            pending = []
            for part in parts:
                facts = part["facts"]
                fields = [option for option in facts.get("field_options", ()) if not (
                    len(records := choices.get(norm(option.get("followup", {}).get("text", "")), {})) == 1
                    and next(iter(records)).subquestion in completed)]
                pending.append(dict(part, facts=dict(facts, field_options=fields)))
            return pending

        for reply_text in [*reversed(prior_confirmations), normalized]:
            offered = self.public_shop.public_clarification_actions(remaining_parts())
            matches = choices.get(reply_text, {})
            if len(matches) != 1 or not any(norm(item["text"]) == reply_text for item in offered):
                notice = catalogue._reply("clarify", "这项选择已失效或无法区分。请明确商品型号和要核对的原问题。", missing=["field"])
                return self._public_catalogue_response(notice)
            choice = next(iter(matches))
            completed.add(choice.subquestion)
        result = self._public_catalogue_response(catalogue.resolve_reviewed_choice(choice, history=turns))
        result["next_actions"].extend(self.public_shop.public_clarification_actions(remaining_parts()))
        return result

    def _reviewed_history_model(self, history):
        catalogue = self.public_catalog
        for entry in reversed(history[-8:]):
            text = active_customer_text(norm(entry["content"]))
            if 1 <= len(text) <= 1200 and not private_order_topic(text) and catalogue._mentions(text):
                answer = catalogue.answer(text)
                owners = {part["facts"].get("public_product_id") for part in answer.get("parts", [answer])}
                if len(owners) == 1 and None not in owners:
                    return next(iter(owners))
                return None
        return None

    def _reviewed_prior_parts(self, previous, history, selected, choices):
        if not 1 <= len(previous.strip()) <= 1200:
            return []
        catalogue = self.public_catalog
        state = {"public_product_id": selected} if selected in catalogue.products else {}
        current = catalogue.project_dialogue(self._resume_public_model(active_customer_text(previous), history), selected)
        if named := catalogue.named_dialogue_answer(current, scope_source=previous, review_choices=choices, history=history):
            return named.get("parts", [named])
        clauses, groups, state = self._public_request_plan(current, history, state)
        if any(group != {"public_specification"} for group in groups) and {"public_specification"} in groups:
            parts = []
            for clause, group in zip(clauses, groups, strict=True):
                if group == {"public_specification"}:
                    reply = catalogue.answer(clause, None if catalogue.accepts(clause, {}) else state.get("public_product_id"),
                                             scope_source=previous, review_choices=choices,
                                             changed_item=catalogue.modified_dialogue_item(history))
                    parts.extend(reply.get("parts", [reply]))
                    state["public_product_id"] = reply["facts"].get("public_product_id")
                else:
                    # Count sibling slots without re-running their policy, order or write paths.
                    parts.append({"action": "uncovered", "topic": "other", "facts": {}})
            return parts
        if not current or private_order_topic(current) or not catalogue.accepts(current, state):
            return []
        reply = catalogue.answer(current, None if catalogue.accepts(current, {}) else state.get("public_product_id"),
                                 scope_source=previous, review_choices=choices, changed_item=catalogue.modified_dialogue_item(history))
        return reply.get("parts", [reply])

    def _catalogue_question(self, question):
        """Resolve ownership before selecting between two explicitly named catalogues."""
        public, shop = self.public_catalog, self.knowledge
        if not (public and shop and public.accepts(question, {}) and shop.accepts(question, {})):
            return question
        query = norm(question)
        scoped = model_identity_request(query, lambda clause: public.accepts(clause, {}) or shop.accepts(clause, {}))
        if scoped is None:
            return None
        if public.accepts(scoped, {}) != shop.accepts(scoped, {}):
            return scoped
        return question

    def _shared_public_lookup(self, question, context, history, *, knowledge_route=False, scope_source=None):
        def known_object(subject, field):
            return sum(bool(catalogue and catalogue.exact_lookup_field(subject, field))
                       for catalogue in (self.public_catalog, self.knowledge)) == 1

        def private_object(text):
            return bool(PRIVATE_LOOKUP_OBJECT.fullmatch(text) and private_order_topic(text))

        def bind_subject(subject):
            public = self.public_catalog and self.public_catalog.lookup_subject(subject)
            shop = self.knowledge and self.knowledge.lookup_subject(subject)
            if bool(public) != bool(shop):
                return ("public", public) if public else ("shop", shop)
            return None

        bound = bound_lookup_items(question, bind_subject, private_object)
        if bound:
            owners, clauses = zip(*bound)
            return self._public_mixed_chat(clauses, context, history, knowledge_route=knowledge_route,
                                           bound_objects=True, owners=owners, scope_source=scope_source)

        clauses = shared_lookup_objects(question, known_object, private_object)
        if not clauses or all(private_object(clause) for clause in clauses):
            return None
        return self._public_mixed_chat(clauses, context, history, knowledge_route=knowledge_route,
                                       bound_objects=True, scope_source=scope_source)

    def knowledge_chat(self, payload):
        question, history, selected, chosen = self.knowledge.request_inputs(payload)
        buyer_history = [row for row in history if row["role"] == "user"]
        if ((chosen is None or norm(question).startswith(REVIEWED_FOLLOWUP))
                and (confirmed := self._confirm_reviewed_catalogue(question, buyer_history, selected))):
            return dict(confirmed, decision="public_specification", strategy="rules")
        current = self._resume_public_model(active_customer_text(question), buyer_history)
        if not current:
            reply = self.public_shop._reply([self.public_shop._part("general", "answer", "好的。你接下来想了解什么？")], {})
            return dict(reply, decision="general", strategy="rules", mode={"generator": "rules", "reranker": "none"})
        public_product, conflicting = self._knowledge_public_product(current, buyer_history, selected, chosen)
        if chosen is None and (reply := self._contents_chat(current, public_product, buyer_history)):
            return dict(reply, decision="multi_scope" if len(reply["parts"]) > 1 else reply["parts"][0]["topic"],
                        strategy="rules")
        if conflicting and (clarification := self._public_identity_clarification(current)):
            return dict(clarification, decision="clarify_product", strategy="rules")
        if self.public_catalog:
            current = self.public_catalog.project_dialogue(current, public_product)
            if named := self.public_catalog.named_dialogue_answer(current, scope_source=question, history=buyer_history):
                return dict(self._public_catalogue_response(named, question=question, history=buyer_history),
                            decision="multi_scope", strategy="rules")
        context = {"public_product_id": public_product} if public_product else {
            "knowledge_product_id": selected, "knowledge_variant": chosen}
        if reply := self._shared_public_lookup(current, context, buyer_history, knowledge_route=True, scope_source=question):
            reply.update(decision="multi_scope", strategy="learned" if reply["mode"]["reranker"] == "semantic-field" else "rules")
            return reply
        clauses, groups, context = self._public_request_plan(current, buyer_history, context)
        sources = self._public_sources(current, buyer_history, context)
        if (groups and all(group == {"public_specification"} for group in groups) and public_product
                and any(self.public_catalog._asks_contents(public_product, norm(c)) for c in clauses)):
            return dict(self._public_mixed_chat(clauses, context, buyer_history, knowledge_route=True, scope_source=question),
                        decision="multi_scope", strategy="rules")
        if sources == {"private_order"} and parts_service_request(current) and not any(
                group and group != {"private_order"} for group in groups):
            reply = self._public_single_chat(current, context, buyer_history, knowledge_route=True)
            return dict(reply, decision="private_order", strategy="rules")
        if all(group == {"policy"} for group in groups) and sources == {"policy"}:
            reply = self.public_shop.resolve([*buyer_history, {"role": "user", "content": current}], {},
                                             require_current_policy=True)
            reply.update(decision="policy", strategy="rules")
            return reply
        allowed = ({"policy"}, {"specification"}, {"private_order"}, {"public_specification"})
        mixed_specification = {"specification"} in groups and any(
            group in ({"policy"}, {"private_order"}) for group in groups)
        mixed_catalogue = {"public_specification"} in groups and any(
            group and group != {"public_specification"} for group in groups)
        if (mixed_specification or mixed_catalogue) and all(not group or group in allowed for group in groups):
            reply = self._public_mixed_chat(clauses, context, buyer_history, knowledge_route=True, scope_source=question)
            reply["decision"] = "multi_scope"
            reply["strategy"] = "learned" if reply["mode"]["reranker"] == "semantic-field" else "rules"
            return reply
        scoped = self._catalogue_question(current)
        if scoped is None:
            return dict(self._public_single_chat(current, context, buyer_history, knowledge_route=True, scope_source=question),
                        decision="clarify_product", strategy="rules")
        if scoped != current:
            current = scoped
            sources = self._public_sources(current, buyer_history, context)
            payload = dict(payload, question=current)
        if sources == {"public_specification"}:
            reply = self._public_single_chat(current, context, buyer_history, knowledge_route=True, scope_source=question)
        elif not sources and public_product and self.public_catalog._is_request(current):
            reply = self._public_catalogue_reply(current, public_product, scope_source=question, history=buyer_history)
        else:
            return self.knowledge.answer(payload)
        reply.update(decision="multi_scope" if len(reply["parts"]) > 1 else "public_specification", strategy="rules")
        return reply

    def public_chat(self, question, context, history=()):
        if confirmed := self._confirm_reviewed_catalogue(question, history, context.get("public_product_id")):
            return confirmed
        current = self._resume_public_model(active_customer_text(question), history)
        if self.public_catalog:
            selected, conflicting = self.public_catalog.dialogue_product(current, history, context.get("public_product_id"))
            if reply := self._contents_chat(current, selected, history):
                return reply
            if conflicting and (clarification := self._public_identity_clarification(current)):
                return clarification
            context = {key: value for key, value in context.items() if key != "public_product_id"}
            if selected:
                context["public_product_id"] = selected
        if not current:
            state = {key: value for key, value in context.items() if key in PUBLIC_CONTEXT_KEYS}
            return self.public_shop._reply([self.public_shop._part(
                "general", "answer", "好的。你接下来想了解什么？")], state)
        if self.public_catalog:
            current = self.public_catalog.project_dialogue(current, context.get("public_product_id"))
            if named := self.public_catalog.named_dialogue_answer(current, scope_source=question, history=history):
                return self._public_catalogue_response(named, question=question, history=history)
        if reply := self._shared_public_lookup(current, context, history, scope_source=question):
            return reply
        clauses, sources, context = self._public_request_plan(current, history, context)
        explicit = {next(iter(group)) for group in sources if len(group) == 1}
        if (sources and all(group == {"public_specification"} for group in sources) and self.public_catalog and selected
                and any(self.public_catalog._asks_contents(selected, norm(c)) for c in clauses)):
            return self._public_mixed_chat(clauses, context, history, scope_source=question)
        private_and_public = {"private_order"} in sources and any(group - {"private_order"} for group in sources)
        if not private_and_public and (len(explicit) < 2 or any(len(group) > 1 for group in sources)):
            reply = self._public_single_chat(current, context, history, scope_source=question)
            if reply is None and current != question:
                return self.public_shop.resolve([*history, {"role": "user", "content": current}], context,
                                                require_current_policy=True)
            return reply
        return self._public_mixed_chat(clauses, context, history, scope_source=question)

    def _contents_chat(self, question, selected, history):
        catalogue = self.public_catalog
        question = catalogue.project_dialogue(question, selected) if catalogue else question
        plan = catalogue.package_questions(question, selected) if catalogue else None
        if not plan:
            return None
        key, questions = plan
        if model_identity_request(norm(question), catalogue._dialogue_mentions) is None:
            return self._public_catalogue_response(catalogue._reply("clarify", "请核对这件商品的完整型号或销售配置。",
                                                                    missing=["product_id"]))
        parts = []
        changed = catalogue.modified_dialogue_item(history)
        for clause in questions:
            focus = active_contents_focus(clause)
            service = parts_service_request(focus)
            if service:
                result = self._public_single_chat(focus, {"public_product_id": key}, history)
                part = dict(result["parts"][0])
                if service == "receipt":
                    part["action"] = "uncovered"
            elif asks_actual_contents(focus):
                part = catalogue._reply("uncovered", "原厂清单记录出厂配置。请清点手头实物以核对当前部件和数量。", key)
            else:
                part = catalogue._single(focus, key, scope_source=clause, changed_item=changed)
            parts.append(part)
        reply = self.public_shop._reply(parts, {"public_product_id": key})
        reply["mode"] = {"generator": "rules", "reranker": "none"}
        return reply

    def _public_mixed_chat(self, clauses, context, history, *, knowledge_route=False, bound_objects=False, owners=(),
                           scope_source=None):
        parts = []
        state = dict(context)
        conversation = list(history)
        routed = False
        for index, clause in enumerate(clauses):
            turn = {"role": "user", "content": clause}
            gated = (knowledge_route or bound_objects) and private_order_topic(clause)
            reply = None
            if owners and owners[index]:
                domain, key = owners[index]
                if domain == "public":
                    answer = self.public_catalog.answer_lookup(key, clause, scope_source=active_customer_text(norm(scope_source or "")),
                                                              history=history)
                    reply = self._public_catalogue_response(answer, question=scope_source or clause, history=history)
                else:
                    reply = self._knowledge_reply(self.knowledge.answer_lookup(key, clause))
            local_state, local_history = ({}, ()) if bound_objects else (state, conversation)
            if reply is None and self._public_sources(clause, local_history, local_state) != {"policy"}:
                reply = self._public_single_chat(clause, local_state, local_history, knowledge_route=knowledge_route,
                                                 scope_source=scope_source)
            if reply is None:
                reply = self.public_shop.resolve([*local_history, turn], local_state, require_current_policy=True)
            parts.extend(reply["parts"])
            routed |= reply["mode"].get("reranker") == "semantic-field"
            next_state = reply["context"]
            if gated or all(part["topic"] in POLICY_TOPICS for part in reply["parts"]):
                next_state = {**{key: value for key, value in state.items() if key in PUBLIC_CONTEXT_KEYS},
                              **next_state}
            elif "as_of" in state and "as_of" not in next_state:
                next_state = {**next_state, "as_of": state["as_of"]}
            state = next_state
            conversation.extend((turn, {"role": "assistant", "content": reply["text"]}))
        answer = self.public_shop._reply(parts, state)
        answer["mode"] = {"generator": "rules", "reranker": "semantic-field" if routed else "none"}
        return answer

    def _public_single_chat(self, question, context, history=(), *, knowledge_route=False, scope_source=None):
        if topic := private_order_topic(question):
            if service := parts_service_request(question):
                if service == "receipt":
                    text = "公开规格只能说明标准包装。请在店铺用已授权的顾客会话选择自己的订单和对应订单行，核对实收配件、数量及开箱记录。"
                else:
                    text = ("公开资料无法确认包裹实收。请在店铺用已授权的顾客会话选择自己的订单和对应订单行，"
                            "核对商品货号、缺件名称、编号及实收数量。")
                    if re.search(r"(?:已|刚|之前|上次).{0,12}(?:提交|登记|报过)|两(?:回|次)|重复|别再|进度|已有", question):
                        text += "请先查该订单已有的售后申请或工单及处理记录，避免重复登记。"
                    else:
                        text += "先查看有无既有工单。如需新申请，请核对资料后在订单入口确认提交。"
                sku = None
                if self.public_catalog:
                    sku, conflict = self.public_catalog.dialogue_product(question, history, context.get("public_product_id"))
                    if not conflict:
                        sku = self.public_catalog._buyer_subject(norm(question)) or sku
                part = self.public_shop._part(topic, "clarify", text,
                                              {"public_product_id": sku} if sku else {}, missing=["order_id", "order_line"])
            elif knowledge_route:
                part = self.public_shop._part(topic, "uncovered", "这项交易需要从已授权的订单入口查询。")
                part.update(decision="unknown_field", strategy="rules")
            else:
                purpose = "核对购买时的实际付款" if topic == "payment" else "核对该订单的业务记录"
                part = self.public_shop._part(topic, "clarify", f"请先使用顾客会话并选择自己的订单，再{purpose}。",
                                              missing=["order_id"])
            part["next_action"] = {"kind": "customer_portal"}
            state = {key: value for key, value in context.items() if key in PUBLIC_CONTEXT_KEYS}
            reply = self.public_shop._reply([part], state)
            reply["mode"] = {"generator": "rules", "reranker": "none"}
            return reply
        question = self._catalogue_question(question)
        if question is None:
            clarification = self.public_shop._clarify("specs", "product_id", text="请确认这次要查的实际商品型号。")
            reply = self.public_shop._reply([clarification], {})
            reply["mode"] = {"generator": "rules", "reranker": "none"}
            return reply
        previous = (history[-2]["content"] if len(history) >= 2 and history[-2]["role"] == "user"
                    and history[-1]["role"] == "assistant" and len(history[-2]["content"]) <= 650 else "")
        pending = context.get("pending") or []
        public_model = self.public_catalog is not None and self.public_catalog.accepts(question, {})
        inherited_public_model = (self.public_catalog is not None and not public_model
                                  and (self.public_catalog.accepts(question, context) or
                                       context.get("public_product_id") in self.public_catalog.products
                                       and self.public_catalog._is_request(question) and not self._public_sources(question))
                                  and not self.guidance.identifies(question)
                                  and not self._public_sources(question) & {"specification", "merchant_catalogue"})
        contents_owner = context.get("public_product_id")
        if (public_model or inherited_public_model or self.public_catalog and contents_owner in self.public_catalog.products
                and self._public_sources(question, history, context) == {"public_specification"}):
            if previous and {"specs", "public_specification"}.intersection(pending):
                question = self.public_catalog.recovery(question, previous)
            selected = None if public_model else context.get("public_product_id")
            return self._public_catalogue_reply(question, selected, scope_source=scope_source, history=history)
        stock = self.stock_chat(question, context)
        if stock is not None:
            return stock
        if self.knowledge is not None and previous and {"specs", "specification"}.intersection(pending):
            question = self.knowledge.recovery(question, previous, context)
        if self.knowledge is not None:
            buyer_history = [{"role": "user", "content": item["content"]} for item in history
                             if item["role"] == "user" and len(item["content"]) <= 1200][-8:]
            if self.knowledge.is_return_request(question):
                if answer := self.knowledge.continue_dialogue(question, buyer_history):
                    return self._knowledge_reply(answer)
            if self.knowledge.accepts(question, context):
                payload = {"question": question, "history": buyer_history}
                if not self.knowledge.accepts(question, {}):
                    payload.update(product_id=context.get("knowledge_product_id"), variant=context.get("knowledge_variant"))
                return self._knowledge_reply(self.knowledge.answer(payload))
            if not self.guidance.mentions(question) and not self.public_shop._product_mentions(question):
                if answer := self.knowledge.continue_dialogue(question, buyer_history):
                    return self._knowledge_reply(answer)
        chosen = context.get("guidance_product_id")
        if not isinstance(chosen, str) or chosen not in self.guidance.products:
            chosen = None
        mentions = self.guidance.mentions(question)
        if chosen and mentions and chosen not in mentions:
            chosen = None
        answer = self.guidance_chat(question, chosen)
        if answer is None:
            if (needs_item(norm(question)) and not self.public_shop._product_mentions(question)
                    and context.get("product_id") not in self.public_shop.products
                    and not PRIVATE_ORDER.search(question) and not re.search(r"物流|发[货票]|退货|售后|签收|订单|付款|退款", question)
                    ):
                clarification = self.public_shop._clarify("specs", "product_id", text="请先提供商品的完整名称或型号。")
                reply = self.public_shop._reply([clarification], {})
                reply["mode"] = {"generator": "rules", "reranker": "none"}
                return reply
            return None
        parts = []
        for part in answer.get("parts", [answer]):
            parts.append({"topic": part["topic"], "action": part["action"], "text": part["text"],
                          "facts": part["slots"], "missing": part["missing"], "citations": part["evidence"]})
        state = {key: context[key] for key in ("as_of",) if context.get(key) is not None}
        if answer["product_id"]:
            state["guidance_product_id"] = answer["product_id"]
        reply = self.public_shop._reply(parts, state)
        reply["mode"] = {"generator": "rules", "reranker": "none"}
        return reply

    def _public_catalogue_reply(self, question, selected, *, scope_source=None, history=()):
        return self._public_catalogue_response(self.public_catalog.continued_answer(question, selected, history, scope_source=scope_source),
                                               question=scope_source or question, history=history)

    def _public_catalogue_response(self, answer, *, question="", history=()):
        if history:
            answer = self.public_catalog.bind_registry_followup(answer, question, history)
        state = {key: value for key, value in answer["facts"].items() if key == "public_product_id"}
        parts = answer.get("parts", [answer])
        reply = self.public_shop._reply(parts, state)
        ranked = any(part.get("strategy") == "ranked-catalogue" for part in parts)
        reply["mode"] = {"generator": "rules", "reranker": "bge-field" if ranked else "none"}
        return reply

    def _knowledge_reply(self, answer):
        state = {key: value for key, value in answer["facts"].items()
                 if key in {"knowledge_product_id", "knowledge_variant"} and value is not None}
        reply = self.public_shop._reply(answer.get("parts", [answer]), state)
        reply["mode"] = {"generator": "rules", "reranker": "semantic-field" if answer["strategy"] == "learned" else "none"}
        return reply

    def answer(self, customer, body):
        exact_keys(body, ("question",), ("order_id", "as_of", "product_id", "slots"))
        question = body["question"]
        manual_order = body.get("order_id")
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1200:
            raise CommerceError(400, "invalid_question", "请输入 1 至 1200 字的问题。")
        question = normalize("NFKC", question)
        if isinstance(manual_order, str):
            manual_order = normalize("NFKC", manual_order)
        if manual_order is not None and (not isinstance(manual_order, str) or not PRIVATE_ORDER.fullmatch(manual_order)):
            raise CommerceError(400, "invalid_order_id", "请选择有效的订单编号。")

        question = active_customer_text(SCRIPT_EXAMPLE.sub("培训话术示例", question))
        question = bind_net_payment_premises(ORDER_LINE_JOIN.sub(r"\1、", question))
        # Verify every active order reference before rendering any private information.
        ids = list(dict.fromkeys([*(word.upper() for word in PRIVATE_ORDER.findall(question)),
                                  *([manual_order.upper()] if manual_order else [])]))
        question, retired_topics = current_private_reads(question)
        options = {}
        if "as_of" in body:
            if not ids or not isinstance(body["as_of"], str):
                raise CommerceError(400, "invalid_as_of", "历史查询需要订单及有效日期。")
            options["as_of"] = body["as_of"]
        elif len(ids) == 1 and (reads := dated_order_reads(question, self.catalog.shop.as_of)):
            snapshots = {day: self.catalog.get_order(customer, ids[0], as_of=day)
                         for day in dict.fromkeys(day for _, day in reads)}
            parts = []
            for clause, day in reads:
                order = snapshots[day]
                result = self._answer_order(customer, order, clause, retired_topics, live=False)
                if "source" not in result:
                    if result["action"] != "clarify":
                        result = {"topic": "order_read", "action": "uncovered", "text": f"无法按 {day} 核对此项订单记录。"}
                    result["source"] = {"kind": "customer_order", "id": order["id"], "as_of": day}
                parts.extend(result.get("parts", [result]))
            return order_parts_reply(parts)
        if ids:
            dates = reference_days(question, self.catalog.shop.as_of)
            if "as_of" in options:
                dates.add(options["as_of"])
            if len(dates) > 1 or None in dates:
                for key in ids:
                    self.catalog.get_order(customer, key)
                return {"action": "clarify", "text": "请确认要核对订单的日期。", "missing": ["as_of"]}
            if dates:
                options["as_of"] = next(iter(dates))
        orders = [self.catalog.get_order(customer, key, **options) for key in ids]
        if not question:
            return {"action": "uncovered", "text": "这一项已结束。需要时可以继续询问自己的订单。", "missing": []}
        if self.mixed_authority and not retired_topics and not SCRIPT_EXAMPLE.search(body["question"]):
            # Every active order ID has already passed get_order(customer, ...).
            available = {order["id"].upper(): order for order in orders}

            def read_part(clause):
                selected = set(key.upper() for key in PRIVATE_ORDER.findall(normalize("NFKC", clause)))
                if not selected:
                    selected = set(available)
                if len(selected) != 1 or not selected.issubset(available):
                    return {"topic": "order", "action": "clarify", "missing": ["order_id"],
                            "text": "请选择当前账户中与这项问题对应的一笔订单。"}
                order = available[next(iter(selected))]
                return self._answer_order(customer, order, normalize("NFKC", clause), retired_topics, live=not options)

            composed = self.mixed_authority.compose(body["question"], private_read=read_part)
            if composed is not None:
                return composed
            target=transaction_target(question)
            if target and target.scope=="policy" and not PRIVATE_ORDER.search(question):
                return self.mixed_authority.policy_part(target.topic,question)
            if target and target.scope=="order_record" and not orders:
                return {"topic":"order","action":"clarify","text":"请选择当前账户中要核对的订单。","missing":["order_id"]}
        if len(orders) > 1:
            return {"action": "clarify", "text": "请先选定本次咨询的一笔订单。", "missing": ["order_id"]}
        if orders:
            return self._answer_order(customer, orders[0], question, retired_topics, live=not options)

        question, net_queries = separate_net_payment(question)
        invoice = invoice_inquiries(question)
        if net_queries:
            return {"action": "clarify", "text": "请选择当前账户的一笔订单后再查询。", "missing": ["order_id"]}
        record = ticket_reply(self.handoff, customer, question)
        if record is not None:
            message, facts, missing = record
            action = "clarify" if missing else "answer" if facts is not None else "uncovered"
            return {"topic": "ticket_status", "action": action, "text": message,
                    "missing": missing, "facts": facts or {}}
        if (re.search(r"我的订单|这单|我的物流|订单状态|到哪了|查订单|我的退款|我的发票|退款.{0,10}到账|我(?:当时|之前|上次)?买的", question)
                or (PAST_PURCHASE.search(question) and PAYMENT.search(question))
                or private_order_topic(question) in {"payment", "after_sales"} or paid_outflow(question)
                or refund_record_request(question) or claim_progress_request(question) or claim_eligibility_request(question)
                or order_flow_request(question) or "status" in invoice
                or DELIVERY_ISSUE.search(question) or RETURN_PARCEL.search(question) or requested_order_operations(question)
                or parcel_event_read(question) or parcel_manifest_read(question)):
            return {"action": "clarify", "text": "请选择当前账户的一笔订单后再查询。", "missing": ["order_id"]}
        if "slots" in body and not isinstance(body["slots"], dict):
            raise CommerceError(400, "invalid_slot", "请提供有效的商品测量值。")
        if self.public_catalog is not None and self.public_catalog.accepts(question, {}):
            return self.public_catalog.answer(question)
        stock = self.stock_chat(question, {"guidance_product_id": body.get("product_id")})
        if stock is not None:
            return stock
        if self.knowledge is not None and self.knowledge.accepts(question, {}):
            return self.knowledge.answer({"question": question})
        guidance = self.guidance_chat(question, body.get("product_id"), body.get("slots"))
        if guidance is not None:
            return guidance
        return self.public_shop.resolve([{"role": "user", "content": question}], {})

    def _answer_order(self, customer, order, question, retired_topics, *, live=True):
        excluded_lines = {(found["after"] or found["before"]).upper()
                          for found in PAYMENT_LINE_EXCLUSION.finditer(question)}
        question, net_queries = separate_net_payment(question)
        invoice = invoice_inquiries(question)
        if re.search(r"旧件", question) and re.search(r"新件", question) and SHIPMENT.search(question) and not re.search(
                r"原购|原单|原订单|退回|退件", question):
            return {"action": "clarify", "text": "请确认旧件指原购包裹还是寄回退件。", "missing": ["parcel_direction"]}
        source = {"kind": "customer_order", "id": order["id"], "as_of": order.get("as_of", self.catalog.shop.as_of)}
        target=transaction_target(question) if self.mixed_authority else None
        if target and target.scope=="order_record" and target.topic=="shipping":
            if re.search(r"合寄|合包|一起(?:寄|发|送)|同(?:一个|一)?包裹",question):
                lines={s.upper() for s in ORDER_LINE.findall(question)}
                if len(lines)==2:
                    same=[p["id"] for p in order.get("parcels",[]) if p["direction"]=="outbound" and
                          lines<={i["line_id"] for i in p["items"]}]
                    if same:
                        return {"topic":"shipping","action":"answer","source":source,
                                "facts":{"shared_parcel_ids":same,"line_ids":sorted(lines)},
                                "text":"已登记的出库包裹清单在同一包裹列出了这两件商品："+ "、".join(same)+"。"}
                    return {"topic":"shipping","action":"uncovered","source":source,
                            "text":"当前订单的包裹清单无法证明这两件商品在同一包裹寄出。"}
                return {"topic":"shipping","action":"clarify","missing":["order_lines"],"source":source,
                        "text":"请指出要对照的两件商品或订单行，以便核对它们的包裹记录。"}
            if "出库" in question and re.search(r"时间|几点|几时|何时|什么时候|哪[天日]",question):
                return {"topic":"shipping","action":"uncovered","source":source,
                        "text":"当前订单接口没有可独立核实的仓库出库时间。"}
        if not net_queries and (gap := physical_record_gap(question)):
            return order_parts_reply([{"topic":"order_read","action":"uncovered","text":gap,"source":source}])
        if self.mixed_authority and self.mixed_authority.dispatched_contents(question):
            # This object has already passed ownership and as-of checks.
            # Purchase lines and a delivery status do not prove what shipped.
            shipment=parcel_answer(self.catalog.shop,order,question,"shipping")
            text,facts,missing=shipment or ("该订单没有可核对的逐包裹装箱记录。",None,[])
            part={"topic":"shipping","action":"uncovered","text":text,"source":source}
            if facts is not None:
                part.update(action="answer",facts=facts,text="据订单装箱记录，"+text)
            elif missing:part.update(action="clarify",missing=missing)
            return order_parts_reply([part])
        parts = []

        def add(topic, text, facts=None, next_action=None, missing=()):
            part = {"topic": topic, "action": "answer" if facts is not None else "uncovered", "text": text, "source": source}
            if facts is not None:
                part["facts"] = facts
            if next_action is not None:
                part["next_action"] = next_action
            if missing:
                part.update(action="clarify", missing=list(missing))
            parts.append(part)

        def add_order_shipping(note=""):
            add("shipping", f'订单 {order["id"]} 的记录状态为{order["status"]}。' + note,
                {"status": order["status"], "events": order["events"], "shipment_scope": "original_order"})

        operations = requested_order_operations(question)
        change = "order_change" in operations
        enquiries = claim_inquiries(self.catalog.shop, question)
        refund = bool(enquiries or any(REFUND.search(piece) and not (POSTED_CLAIM.search(piece)
                                      or NEW_CLAIM_NEGATION.search(piece) or NEW_CLAIM_REQUEST.search(piece)
                                      or ELIGIBILITY_BACKGROUND.search(piece))
                                      for piece in PRIVATE_CLAUSE_BREAK.split(question)))
        asks_order_flow = any(order_flow_request(piece) for piece in PRIVATE_CLAUSE_BREAK.split(question))
        if asks_order_flow:
            add_order_shipping()
        # A refund, invoice or freight amount needs its own evidence source.
        payment_clauses, asks_freight = payment_inquiries(self.catalog.shop, question)
        shipping_question = requested_shipments(question, other_requests=enquiries or payment_clauses or asks_freight,
                                                purchased_units=any(line.get("purchase") for line in order["lines"]))
        shipping = SHIPMENT.search(REQUEST_CHANGE.sub("", shipping_question))
        generic_status = not TICKET.search(question) and re.search(r"订单(?:进度|状态)|进度|状态|这单.{0,8}怎么样", question)
        scopes = shipment_questions(shipping_question)
        phrases = [phrase for phrase in re.split(r"[，,；;？?。]|另外|顺便", shipping_question) if phrase]
        segmented = [(phrase, {topic for topic, _ in shipment_questions(phrase)}) for phrase in phrases]
        parcel_plan = plan_parcel_reads(order, phrases)
        parcel_reads = parcel_plan or [
            (topic, explanation, "，".join(phrase for phrase, topics in segmented if topic in topics) or shipping_question)
            for topic, explanation in scopes
        ]
        operator_request = "order_handoff" in operations
        handoff = {"kind": "order_handoff", "order_id": order["id"]} if self.handoff is not None else None
        needs_review = False
        for topic, explanation, scoped_question in parcel_reads:
            if scoped_question is None:
                add(topic, explanation)
                continue
            asks_eta = asks_arrival_estimate(scoped_question)
            scoped_question = WHEN.sub("", scoped_question).lstrip(" 的，,")
            if topic == "return_shipping":
                scoped_question = re.sub(
                    r"^(?:商家|仓库|你们仓库)|^(?:返|送还|寄|退)给(?:商家|店家|卖家)(?:的)?"
                    r"(?=退件|包裹|物流|运单|快递)", "", scoped_question,
                )
            elif topic == "replacement_shipping":
                scoped_question = scoped_question.replace("换件", "换新")
            shipment = parcel_answer(self.catalog.shop, order, scoped_question, topic)
            local, tracking_history = self.replacement_delivery(customer, order, scoped_question) if live and topic == "replacement_shipping" else ([], [])
            if local or tracking_history:
                notices = [
                    f'{item["line_id"]} 换发运单 {item["tracking"]}，{item["carrier"]}，'
                    + ("值班已核实签收" if item["delivered_at"] else "已登记发出，签收待核实")
                    for item in local
                ]
                for item in tracking_history:
                    old = item["previous_tracking"]
                    notices.append(f'旧运单 {old} 已更正为 {item["tracking"]}' if item["action"] == "correct_replacement_tracking"
                                   else f'旧运单 {old} 已核实未交寄并作废')
                message = "；".join(notices) + "。"
                if asks_eta:
                    message += "当前记录没有预计送达时间。"
                add(topic, message, {"replacement_shipments": local, "replacement_tracking_history": tracking_history})
                if shipment is None or shipment[1] is None:
                    continue
            if shipment is None:
                milestone = parcel_event_read(scoped_question)
                if (topic == "shipping" and not parcel_manifest_read(scoped_question)
                        and (milestone is None or milestone.actor == "carrier")):
                    add_order_shipping("该订单未登记逐包裹承运节点。" if milestone else "")
                    continue
                incident = topic in {"split_shipping", "delivery_issue"}
                next_action = handoff if not (incident or change or operator_request) else None
                add(topic, explanation, next_action=next_action)
                needs_review |= incident
                if (live and topic in {"return_shipping", "replacement_shipping"} and not enquiries
                        and not (PARCEL_IDENTIFIER.search(scoped_question) or PARCEL_ORDINAL.search(scoped_question))
                        and not retired_topics & {"claim_start", "claim_status", "refund"}
                        and source["as_of"] == self.catalog.shop.as_of):
                    completed = self.completed_parcel_context(customer, order, scoped_question, topic)
                    if completed:
                        parts[-1]["text"] += "相关商城售后已办结，承运状态仍待核实。"
                        parts[-1]["facts"] = {"claims": completed}
            else:
                text, values, missing = shipment
                if asks_eta and values is not None:
                    text += "当前记录没有预计送达时间。"
                review = values is None and not missing
                incident = topic in {"split_shipping", "delivery_issue"}
                next_action = handoff if review and not (incident or change or operator_request) else None
                add(topic, text, values, next_action=next_action, missing=missing)
                needs_review |= review and incident
        original_and_other = "，".join(phrase for phrase, topics in segmented if scopes and not topics
                                      and re.search(r"原(?:购|单|订单|来的)", phrase) and SHIPMENT.search(phrase))
        if not parcel_plan and (original_and_other or (not scopes and (shipping or (generic_status and not asks_order_flow and not (
                change or refund or payment_clauses or invoice or operator_request))))):
            scoped_question = original_and_other or shipping_question
            shipment = (parcel_answer(self.catalog.shop, order, scoped_question, "shipping")
                        if original_and_other or shipping else None)
            if shipment is None:
                add_order_shipping()
            else:
                text, values, missing = shipment
                if asks_arrival_estimate(scoped_question) and values is not None:
                    text += "当前记录没有预计送达时间。"
                add("shipping", text, values, missing=missing)
                needs_review |= values is None and not missing
        emitted_payments = set()
        current_claims = None
        for payment_clause in payment_clauses:
            text, values, missing = purchase_payment(self.catalog.shop, order, payment_clause, excluded_lines)
            if text in emitted_payments:
                continue
            add("payment", text, values, missing=missing)
            emitted_payments.add(text)
        if net_queries:
            if (source["as_of"] == self.catalog.shop.as_of
                    and any(not (EXTERNAL_NET_PAYMENT.search(item) or HYPOTHETICAL_NET_PAYMENT.search(item))
                            for item in net_queries)):
                current_claims = self.claims.for_order(customer, order["id"])
            for net_query in net_queries:
                text, values, missing = net_purchase_payment(
                    self.catalog.shop, order, net_query, current_claims, excluded_lines)
                if text not in emitted_payments:
                    add("payment", text, values, missing=missing)
                    emitted_payments.add(text)
        if asks_freight:
            add("freight_charge", "当前记录没有这笔运费明细。请查看当时的订单结算或承运方账单。")
        if "eligibility" in invoice:
            eligible = order.get("invoice_eligible", bool(order["paid"]))
            text = "订单已有付款记录，可按店铺政策申请发票。" if eligible else "当前记录未满足付款后申请发票的条件。"
            add("invoice", text, {"invoice_eligible": eligible}, {"kind": "invoice_policy"})
        if "status" in invoice:
            add("invoice", "当前订单记录未提供发票开具状态。请在订单详情核对，或联系人工客服。")
        tracking_ticket = ticket_reply(self.handoff, customer, question, order,
                                       historical=source["as_of"] != self.catalog.shop.as_of)
        if tracking_ticket is not None:
            text, values, missing = tracking_ticket
            add("ticket_status", text, values, missing=missing)
        purchase_reads = []
        if any(line.get("purchase") for line in order["lines"]):
            for clause in PRIVATE_CLAUSE_BREAK.split(question):
                result = purchased_spec(self.catalog.shop, order, clause)
                if result is not None:
                    purchase_reads.append(result)
        for text, values, missing in purchase_reads:
            add("purchased_product", text, values, missing=missing)
        if not purchase_reads and not (asks_order_flow or parcel_reads or shipping or refund or change or operator_request or tracking_ticket):
            specification = purchase_spec(self.catalog, order, question)
            if specification is not None:
                text, values, missing = specification
                add("purchased_product", text, values, missing=missing)
        if refund and (not scopes or enquiries or re.search(r"退款|申请.{0,5}(?:状态|进度)", question)):
            if source["as_of"] != self.catalog.shop.as_of:
                add("after_sales", "历史订单可核对当日订单和物流记录。售后申请请查询当前进度。")
            else:
                for enquiry in enquiries or [question]:
                    if claim_eligibility_request(enquiry):
                        quote_action = {"kind": "after_sales_quote", "order_id": order["id"]}
                        inputs, missing = claim_eligibility_inputs(self.catalog.shop, order, enquiry)
                        if missing:
                            message = "请确认本次申请的商品行、件数、拆封情况及退换类型。"
                            if "quantity" in missing and any(line.get("purchase") for line in order["lines"]):
                                message += "数量按成交档案的售卖单位填写，内装小包装不单独计为可退数量。"
                            add("after_sales", message, next_action=quote_action, missing=missing)
                            continue
                        quote = self.claims.quote(customer, inputs)
                        keys = ("eligible", "line_id", "kind", "quantity", "opened", "available_quantity", "as_of", "deadline",
                                "requires_quality_verification", "reason_codes", "policy")
                        record = {key: quote[key] for key in keys}
                        text = ("按已提供条件和当前记录，可进入申请流程。" if quote["eligible"] else
                                "按已提供条件和当前记录，暂不能申请。" + "".join(quote["reasons"]))
                        if quote["eligible"] and quote["requires_quality_verification"]:
                            text += "换货仍需核实质量问题。"
                        add("after_sales", text, {"eligibility": record}, quote_action)
                        continue
                    amounts = refund_record_request(enquiry)
                    lookup = amounts or claim_progress_request(enquiry)
                    if not lookup and starts_claim(enquiry):
                        add("after_sales", "可先核对这次申请的商品、数量和资格，再确认提交。", {},
                            {"kind": "after_sales_quote", "order_id": order["id"]})
                        continue
                    if current_claims is None:
                        current_claims = self.claims.for_order(customer, order["id"])
                    if len(set(CLAIM_IDENTIFIER.findall(enquiry.lower()))) > 1:
                        add("after_sales", "请明确这项查询要核对的一份售后记录。", missing=["claim_id"])
                        continue
                    line_id, ambiguous = claim_line(self.catalog.shop, order, enquiry)
                    if ambiguous:
                        add("after_sales", "请确认要核对的已购商品行。", missing=["line_id"])
                        continue
                    claims = claim_facts(current_claims, enquiry, line_id) if lookup or line_id else current_claims
                    subject = f"该订单的 {line_id} 商品行" if line_id else "该订单"
                    if claims:
                        details = "；".join(f'{claim["line_id"]}{("退货" if claim["kind"] == "return" else "换货")}申请'
                                           f'{CLAIM_STATUS[claim["status"]]}'
                                           + (f'，仓库累计实收 {claim["received_quantity"]}/{claim["quantity"]} '
                                              f'{claim.get("purchase", {}).get("unit", "件")}'
                                              if 0 < claim.get("received_quantity", 0) < claim["quantity"] else '')
                                           + (f'，{claim["held_quantity"]} {claim.get("purchase", {}).get("unit", "件")}原商品去向待核对'
                                              if claim.get("held_quantity", 0) else '')
                                           for claim in claims)
                        text = f"{subject}的售后进度：{details}。"
                    else:
                        text = (f"{subject}暂无关联的退货退款申请记录。" if amounts else "所问范围内暂无售后申请记录。")
                        if not lookup:
                            text += "可先核对资格再确认提交。"
                    facts = {"claims": claims}
                    if line_id:
                        facts["claim_scope"] = {"line_id": line_id}
                    if (inspection := CLAIM_INSPECTION_READ.search(enquiry)) and inspection["timing"]:
                        text += "当前记录没有可核对的预计验货时间。"
                    if requested_refund_amount(enquiry):
                        refunded = recorded_refund_total(order, claims)
                        text += f"本地模拟账本累计记录退款 {refunded // 100}.{refunded % 100:02d} 元。"
                        facts["mock_refunded_cents"] = refunded
                    receipt = refund_receipt_question(enquiry)
                    if amounts or receipt or "退款" in enquiry:
                        text += "本地模拟账本只能确认商城记录阶段，实际到账以支付渠道或银行账单为准。"
                    if amounts and receipt:
                        facts["bank_receipt_status"] = "unverified"
                    start_claim = not lookup and not claims and not (POSTED_CLAIM.search(enquiry)
                                                                     or NEW_CLAIM_NEGATION.search(enquiry))
                    quote = {"kind": "after_sales_quote", "order_id": order["id"]} if start_claim else None
                    add("after_sales", text, facts, quote)
        if change or needs_review or operator_request:
            text = ("请核对订单和问题说明，确认后可提交给值班人员处理。" if handoff is not None
                    else "请联系值班人员核对订单和问题说明。")
            if change:
                add("order_change", text, next_action=handoff)
            if operator_request or needs_review and not change:
                add("order_handoff", text, next_action=handoff)
        if len(parts) == 1:
            return parts[0]
        if parts:
            return order_parts_reply(parts)
        if target and target.scope=="order_record":
            return {"topic":target.topic,"action":"uncovered","source":source,
                    "text":"当前订单资料没有能核对这一项实际状态的记录。"}
        return self.catalog.shop.resolve([{"role": "user", "content": question}], {})

    def replacement_delivery(self, customer, order, question):
        if PARCEL_ORDINAL.search(question):
            return [], []
        lines = {item.upper() for item in ORDER_LINE.findall(question)}
        products = set(self.catalog.shop._product_mentions(question)) | {item.upper() for item in ORDER_SKU.findall(question)}
        relevant = {row["line_id"] for row in order["lines"] if (not lines or row["line_id"] in lines)
                    and (not products or row["product_id"] in products)}
        identifiers = {item.upper() for item in PARCEL_IDENTIFIER.findall(question)}
        shipments, history = [], []
        for record in self.claims.for_order(customer, order["id"]):
            if record["line_id"] not in relevant:
                continue
            shipment = record.get("replacement_shipment")
            if shipment and (not identifiers or shipment["tracking"].upper() in identifiers):
                shipments.append(dict(shipment, line_id=record["line_id"], claim_id=record["id"]))
            for event in record["timeline"]:
                if event["action"] not in ("correct_replacement_tracking", "void_unshipped_replacement"):
                    continue
                old = event["previous_tracking"]
                if old.upper() in identifiers or (not identifiers and not shipment and event["revision"] == record["revision"]):
                    history.append(dict(line_id=record["line_id"], action=event["action"], previous_tracking=old,
                                        tracking=event.get("tracking")))
        return shipments, history

    def completed_parcel_context(self, customer, order, question, topic):
        """Return a linked completion summary when the carrier has no corresponding record."""
        products = set(self.catalog.shop._product_mentions(question))
        products.update(item.upper() for item in ORDER_SKU.findall(question))
        lines = {item.upper() for item in ORDER_LINE.findall(question)}
        relevant = {line["line_id"] for line in order["lines"]
                    if (not lines or line["line_id"] in lines)
                    and (not products or line["product_id"] in products)}
        completed = [{key: record[key] for key in ("id", "line_id", "kind", "status")}
                     for record in self.claims.for_order(customer, order["id"])
                     if record["line_id"] in relevant and record["status"] == "completed"
                     and (topic == "return_shipping" or record["kind"] == "exchange")]
        return completed if len(completed) == 1 else []
