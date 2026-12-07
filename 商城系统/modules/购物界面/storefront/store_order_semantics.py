"""Resolve purchase and documentation questions without supplying any facts."""

import re

from consultation_topics import requested_property

HISTORY_LIMIT = 64
LEGACY_HISTORY_LIMIT = 12
RECENT_CONTEXT_LIMIT = 12
WINDOW_ORDINAL = re.compile(r"(?:最近|当前|目前|已?保留|现有|这些|这段).{0,8}(?:记录|窗口|保留的|这.{0,4}轮)")


class HistoryWindow:
    """Translate references into retained positions without renumbering the dialogue."""

    def __init__(self, entries, start):
        records = entries or []
        self.entries = tuple(records[-HISTORY_LIMIT:])
        if start is None:
            self.start = 1 if len(records) < LEGACY_HISTORY_LIMIT else None
        else:
            self.start = start + len(records) - len(self.entries) if start > 0 else None

    def index(self, mode, number, question):
        count = len(self.entries)
        if not number or not count:
            return None, "当前商品的咨询记录里没有可对应的那一轮。"
        if mode != "absolute":
            if number <= count:
                return count - number, None
            return None, f"当前保留了最近 {count} 轮，没有可对应的倒数第 {number} 轮。"
        local = WINDOW_ORDINAL.search(question)
        start = 1 if local else self.start
        if start is None:
            return None, f"只能确认最近 {count} 轮的顺序，无法确认整段对话的起始轮次。请说主题或最近记录里的第几轮。"
        if start <= number < start + count:
            return number - start, None
        if number < start:
            return None, f"第 {number} 轮已超出保留范围。目前可核对第 {start} 至 {start + count - 1} 轮。"
        return None, (f"当前保留的 {count} 轮中没有第 {number} 项记录。" if local else
                      f"当前商品的咨询记录里没有第 {number} 轮。目前可核对第 {start} 至 {start + count - 1} 轮。")

    def round_label(self, positions):
        numbers = (str(i + (self.start or 1) - 1) for i in dict.fromkeys(positions))
        return ("第 " if self.start is not None else "当前记录里的第 ") + "、".join(numbers) + " 轮"

RETURN = re.compile(r"退货|换货|退换|退回|退掉|办退|怎么退|还能退|能退|退几|退多少|能不能退|可不可以退|可以退|退不了|给退|让退|不给退|不让退|寄回|送回去|退回去|退得")
WHEN = re.compile(r"时间|日期|何时|什么时候|多久|多长时间|哪[天日]|哪一[天日]|几[天日号点]|几号|最[晚迟早]|截止|期限|过期|时限|有效期|时间窗")
QUANTITY = re.compile(r"几[件份套双盒个]|多少[件份套双盒个]|件数|数量|名额|全退|退完|还剩几")
SUMMARY = re.compile(r"总结|归纳|概括|梳理|概览|小结|大概情况|过一遍|捋一遍|盘一[下遍]|全貌|来龙去脉|整理.{0,5}(?:要点|一遍)")
ORDER = re.compile(r"订单|本单|这单|整单|每单|一单|订了|下单|这笔|那笔|成交|购物记录|这次买卖|这场买卖")
MANUAL = re.compile(r"使用说明|说明书|操作说明|商品说明|商品介绍|官方说明|使用指南|品牌说明|"
                    r"怎么用|如何用|怎样用|使用方法|怎么操作|如何操作|用法|怎么[洗装穿开关冲泡拨]|"
                    r"如何[洗装穿开关冲泡]|(?:怎么|如何|怎样)(?:保存|存放|储存|收纳|加热|烹煮|拼装|冲调|食用)|"
                    r"洗护|怎么保养|清洁|洗碗机|充电|续航|调光|亮度|"
                    r"电池.{0,8}(?:多久|能用|撑)|(?:能|可)(?:用|亮|撑|点亮)多久|调节.{0,6}高度|怎么.{0,3}调高|包装清单|盒里都|每[盒套].{0,6}(?:有|装|带|配|含)|"
                    r"说明.{0,12}(?:怎么|如何|用法|要点)|开封后怎么保存|上手|操作步骤|怎么弄|(?:充|补).{0,4}(?:几|多少|多长).{0,4}(?:分|小时)|充满")
SPEC = re.compile(r"成交规格|下单规格|核对规格|买的.{0,4}(?:啥|什么|哪[个种款])规格|选的什么配置|选[了的].{0,7}(?:规格|哪[个款种]|颜色|尺码|木头|型号|饰面)|"
                  r"(?:买|选|拍)(?:了|的|的是)?(?:哪一?|哪个|什么|啥)(?:号|码)|"
                  r"选的是哪|当时.{0,7}(?:选|拍|下单).{0,8}(?:哪|什么|啥)|订单.{0,4}规格|"
                  r"(?:买的|拍的)(?:是)?哪(?:款|种|个|一款)|(?:选的|买的).{0,7}(?:木头|颜色|尺码|饰面|型号)")
FOLLOWUP = re.compile(r"(?:那(?:么)?|所以|然后)?(?:请)?(?:再(?:查|核对|说|确认)一下|说详细点|再说一遍|"
                      r"以什么为准|有依据吗|依据是什么|依据[呢是啥]?|来源[呢是啥]?|哪里(?:看到|查到)的|"
                      r"(?:在)?哪里写的|从哪儿?查的|看(?:下|一下)?原文|来源是什么|哪里来的|为什么(?:这么说)?|你确定吗)"
                      r"[吗呢呀啊吧]?")
PRIOR_ITEM = re.compile(
    r"(?:那(?:么)?)?(?:我)?(?:只想|只要|想|要)?(?:请[你您]?|麻烦[你您]?|能不能|能|可以)?"
    r"(?:先|再|只)?(?:把|帮我|给我|跟我)?(?:核对|确认|查|看|说说|回到)?\s*"
    r"(?:(?:刚刚|刚才|之前|上面|上次|上一轮|上一条回复)(?:说|提|问|回答)?的?)?"
    r"(?P<reference>前者|后者|[前后]一(?:个|项|条)|最后一(?:项|条|个问题)|第\s*(?:[一二三四五六七八九十]+|[0-9]+)\s*(?:项|条|问|个问题))"
    r"(?:的)?(?:依据|来源|出处|原文)?[，,]?\s*(?:请|能不能|能|可以)?(?:再|单独)?(?:帮我|给我)?"
    r"(?:(?:核对|确认|查|说|讲|看)(?:一下|一遍|详细点)?|怎么说|是什么|在哪[里儿]写的|从哪[里儿]查到的|"
    r"(?:量|测|指)的是(?:哪里|什么|哪一项)(?:[，,]\s*(?:具体)?(?:是|有)?多少)?)?[呢吗呀啊]?"
)


SOURCE_RECAP = re.compile(
    r"(?:(?:我(?:想|要|得|需要))?(?:把|将)(?:你)?(?:刚才|上面|前面)(?:的|说的)?(?:回复|答复|回答)"
    r"(?:转[发给]|发给|讲给|说给)[^，,？?。]{1,12}[，,]\s*)?"
    r"(?:你)?(?:刚才|刚刚|刚|上面|前面)(?:提到|说|列出|给出|回答)?的"
    r"(?:这|那)?(?:(?:[两几二三]?[个条项段]?)(?:信息|内容|回答|答复|结论)|"
    r"(?P<topics>(?:成交金额|价格|签收时间|操作步骤|使用方法)(?:(?:和|与|及)(?:成交金额|价格|签收时间|操作步骤|使用方法))?))"
    r"(?:分别|各自|都)?(?:是)?(?:从哪[里儿]查到的|在哪[里儿]写的|依据是什么|来源是什么)[呢吗啊]?"
)
REFUND = re.compile(r"退款|退费|退货款|已退.{0,6}(?:钱|款)|退.{0,4}(?:多少钱|多少款|款了)|退(?:回来|回|还|给我)(?:的)?(?:钱|款)|返款|"
                    r"退了多少(?![件套份盒个])|退.{0,5}(?:金额|几块钱|多少元)|(?:钱|款).{0,5}退给我")
REFUND_ESTIMATE = re.compile(r"预估|预计|估算|估计|应退|(?:能|可以?|会|将|应该)(?:给我|给买家|往回)?退|能拿回|怎么算|怎么计算")
REFUND_POSTED = re.compile(r"到账|入账|记账|已退|已经退|实际.{0,5}(?:退|返|收)|退[了的]多少")
PROMOTION = re.compile(r"优惠|促销|活动(?:前|后|价|期间)|满减|折扣|打折|打[几多少\d一二三四五六七八九]+折|"
                       r"折[前后]|券[前后]|券.{0,3}(?:减|抵|扣)|用券|抵扣|原价|原标价|划线价|半价|补差价|"
                       r"(?:省|节省|便宜)(?:下|了)?(?:几块|多少)")
RECEIPT_CONTEXT = re.compile(r"实收|实物|收到|拿到|收货|到手|到货|签收|妥投|送到|送达|验货|开箱时")
ITEM_CONDITION = re.compile(r"完好|无损|完整|齐全|破损|损坏|破了|碎[了没吗]|没碎|裂[纹痕了]|磕碰|划痕|漏液|渗漏|"
                            r"压[坏瘪扁]|磕坏|碎裂|破裂|变形|受潮|缺件|少件|封口.{0,4}(?:开|松)")
EXTERNAL = re.compile(r"发票|开票|税号|支付密码|银行卡号|信用卡号|手机号|身份[证证号]|隐私|赔偿|投诉|"
                      r"真实(?:支付|扣款|转账)|支付方式|付款方式|付款渠道|现金支付")
TIMELINE = re.compile(r"下单|拍下|购买|提交订单|付款|支付|签收|确认收货|收货|收到|到货|发货|派送|配送|送达|寄出|送来|包裹|物流|买的|签[的了]|到的|卖家.{0,4}寄")
DELIVERY = re.compile(r"物流|运单|快递|承运商|跟踪号|寄到|送到|送去|收货点|收货地址|收件地址|收件人|送货地点|配送(?:地址|到|轨迹|了|的)|"
                      r"包裹.{0,5}(?:单号|到哪|在哪|什么位置|去哪)|派送|发没发|发出来")
PROGRESS = re.compile(r"进度|进展|申请号|申请记录|到哪一步|怎样了|怎么样了|状态|处理到|审[批核]|批了|同意了|拒了|"
                      r"仓库|退回.*签收|提交过|寄回.*收到")
CLAIM_LIST = re.compile(r"[两二三四几多\d]+笔|所有|全部|分别|各[自笔]|逐笔|每一?笔|哪[一几]?笔")
CLAIM_CONTEXT = re.compile(r"申请|售后|退货|换货|退换")
RETURN_LEG = re.compile(r"退[件货换]|退回|寄回|交回|回寄|换货|交接")
RETURN_DESTINATION = re.compile(r"地址|地点|收件人|寄给谁|收件(?:电话|手机)|联系电话|寄到哪|寄往哪|往哪寄|"
                                r"交到哪|送回哪|退到哪|(?:商家|卖家|店家).{0,6}(?:电话|手机|联系方式)")
REGISTERED_HANDOFF = re.compile(r"交接方式|交回方式|交接登记|怎么交回的|怎么寄回的|"
                                r"(?:登记|记录|填|选).{0,16}(?:当面|线下|柜台|快递|交寄|交回方式|承运|退件单号)|"
                                r"(?:当面|线下|柜台|快递).{0,9}还是.{0,7}(?:当面|线下|柜台|快递)")
CLAIM_AUTHOR = re.compile(r"我.{0,8}(?:填|写|说)|当时.{0,8}(?:填|写)|申请.{0,5}(?:填写|写|填)|"
                          r"(?:填|写)(?:过|了|的是|的)?(?:什么|哪|原[因话]|理由|退货|换货)")
CLAIM_REVIEWER = re.compile(r"商家|店家|卖家|审核|审批|管理员|驳回|被拒|没.{0,4}通过|未.{0,3}通过|不.{0,3}通过|没同意")
CLAIM_REASON = re.compile(r"原因|理由|为(?:什么|啥)|备注|说明了什么|写了什么|填了什么|怎么写的|原话")
APPLICATION_REASON = re.compile(r"(?:申请|退货|换货|退换)(?:中|里|时|记录|登记|填报|当时|提交|要填|的){0,4}(?:原因|理由)")
CLAIM_ATTACHMENT = re.compile(r"附件|照片|图片|视频|举证(?:材料)?|凭证")
CLAIM_PREDICATE = re.compile(r"^(?:请|能否|帮我|再|想知道|告诉我)*(?:分别|各自|都)?"
                             r"(?:是什么状态|怎么样了|怎样了|办到哪一步|到哪一步|有进展吗|进度如何|是哪[一几]笔)")
ISSUE = re.compile(r"少[件发]|缺(?:件|配件)|漏[发件]|破损|发错|收到.{0,8}不符")
ISSUE_KINDS = {
    "shortage": re.compile(r"少件|少发|缺件|缺配件|漏发|漏件"),
    "damage": re.compile(r"破损|损坏|到货破裂"),
    "wrong_item": re.compile(r"错发|发错|寄错|错货|货不对板"),
}
ISSUE_CONTEXT = re.compile(r"收货问题|反馈记录|问题记录|工单|那条|这条|那笔|这笔|登记的|登记过|反馈过|报过|处理|答复|进度|进展")
CONDITION = re.compile(r"条件|要求|资格|规则|限制|什么(?:时候|情况)|哪些情况|不能|不可|不准|不收|拒收|拒绝|不予受理|不受理|过[了期]|"
                       r"拆封|开封|拆[开过掉]|包装.{0,6}(?:扔|没|丢|不在)|用过|穿过|洗过|寄回去吗|"
                       r"能.{0,7}(?:退|换)|可以.{0,7}(?:退|换)|退.{0,7}(?:吗|么|行不行|行吗)|是否.{0,5}(?:退|换)|"
                       r"不想要|不合适|退得了|退不掉|不让|不给")
RETURN_GUIDE = re.compile(r"怎么|如何|怎样|步骤|流程|在哪|入口|去哪|寄到哪|往哪|从哪")
COST = re.compile(r"多少钱|多少[钱元块]|什么价|金额|价[格钱]|[账帐]单|付过|付了|花[了费]|花多|扣了|实付|成交价|单价|费用")
SHIPPING_FEE = re.compile(r"运费(?!险)|邮费|邮资|快递费|配送费|寄件费|包邮|免邮")
PARCEL_NUMBER = re.compile(r"运单|(?:物流|快递|包裹|查件|追踪|跟踪)(?:单|编)?号|(?:包裹|查件|快递).{0,5}号码|哪一?票快递")
PARCEL_CARRIER = re.compile(r"承运(?:商|方)|快递公司|(?:哪[一个]?家|哪个|什么)(?:快递|物流|公司)|"
                           r"哪[一]?家.{0,5}(?:送|寄|配送|承运)|(?:送|配送|寄).{0,10}(?:的是|是|走的)哪家")
PARCEL_ALLOCATION = re.compile(r"(?:分|拆).{0,4}(?:几|多少|两|多|一)[箱包票]|"
                              r"(?:分|拆).{0,4}(?:几|多少|两|多|一)个包裹|"
                              r"(?:各|每)(?:个)?(?:箱|票|包裹).{0,9}(?:几件|多少|数量)|"
                              r"(?:单号|运单|这票|那票|包裹)(?:\s*[A-Z0-9][A-Z0-9-]*\s*)?.{0,12}"
                              r"(?:带|对应|装|有|分).{0,7}(?:几件|多少件|多少个)", re.I)
OUTBOUND_SHIPMENT = re.compile(r"原发|原(?:先|来|单|订单|包裹).{0,8}(?:送|寄|运单|快递|发货)|"
                               r"(?:最初|当初).{0,5}(?:发|寄|送)")
PARCEL_POSITION = re.compile(r"第\s*([一二三四五六七八九十\d]+)\s*(?:个|只)?(?:包裹|箱|票)|([前后])一?(?:个包裹|箱|票)")
LINE_COST = re.compile(r"这一行|这行|本行|商品行|每[件份个套只盒袋包瓶支双盏台]|单价|"
                       r"[这那该](?:[一二两三四五六七八九十\d]+)?[件款个盒瓶套条只袋包支双盏台]")
ORDER_COST = re.compile(r"(?:整|全|本|这|那)(?:张|笔|个)?(?:订单|单|交易)(?![里内中]|的[这那该])")
ORDER_TOTAL = re.compile(r"(?:整|全|本|这|那)(?:张|笔|个)?(?:订单|单|交易)(?:的|实际|最后|当时|加起来)?"
                         r"(?:总[额价]|总金额|总共|一共|合计|总计)(?:实际|实付|支付|付|花|了|是|为|多少钱?|几块钱?|多少元|呢|啊|呀)*$")
ITEM_COST = re.compile(r"单价|单[件份个套只盒袋包瓶支双盏台](?:的)?(?=多少钱|几块|[售价]|成交|实付)|"
                       r"商品行|本行|这一行|这行|(?:只|光)(?:买|算)(?:这件|商品|产品)|(?:只|光)(?:看|算|计)[它这该]|"
                       r"(?:单独|单拎出来)(?:来|拿出来)?(?:算|计|付)|单买(?:它|这件|这款)|(?:它|这件|这款)(?:自己|本身)")
TIME_FOLLOWUP = re.compile(r"(?:那(?:么)?|所以|还有)?(?:最[晚迟](?:呢|是几号|什么时候)?|还有多久|还剩几天|"
                          r"(?:要|得|能|需要)?多久|(?:是)?哪(?:一)?天|大概几天|几天呢|什么时间|什么时候|截止到哪天)"
                          r"[吗呢呀啊]?")
ADDEND = r"另外(?!买的|买来|配的|购买的)|还有就是|还有一个问题|顺便|再帮我|并(?:且)?(?=帮我|告诉我|查|总结|核对|说明)"
COORDINATOR = re.compile(rf"(?<=[？?。；;！!])\s*|[\n；;]+|[，,、]\s*(?:再(?=帮|查|看|问|核对|确认|告诉|总结)|{ADDEND})\s*")
JOINER = re.compile(rf"[，,、]\s*(?:并且|而且|以及)?|{ADDEND}|以及|并且|而且|且|和|跟|与|还(?:要|想|有)")
QUERY_CUE = re.compile(r"怎么|如何|怎样|哪|几|多少|多久|何时|什么|能否|是否|是不是|有没有|能不能|可不可以|"
                       r"多(?:高|长|宽|厚|重|深)|了没")
ASK_CUE = re.compile(r"多少|多久|多[高长宽厚重深大]|(?:什么|啥)|(?:几|哪)(?:[个件只包盒套瓶次小时袋号款码色]|种)|"
                     r"怎么|如何|能否|能不能|可不可以|有没有|是不是|(?:有|能|行|可以)[^，,、]{0,8}[吗么]$")
ORDER_FIELD = re.compile(r"单号|运单号|承运商|收货日期|(?:成交|下单)(?:金额|时间)$")
QUANTIFIED = re.compile(r"[？?。；;！!\s]+$")
DEFERRED = re.compile(r"^(?:我|先|这次|暂时)*(?:不是(?:想|要|在)?(?:问|查|看)|不(?:想|用|要|必|需要|再)?(?:问|查|看)|别(?:再)?(?:问|查|看|管))")
LEAD_IN = re.compile(r"^(?:(?:请问|麻烦(?:您|你)?|[你您]好[，,]?|还想问|我想问(?:一下)?|请帮我|能否帮我|可以帮我|帮我|给我)\s*)+")
QUOTED_PREFACE = re.compile(r"^[^，,？?。；;“「\"]{0,24}(?:写着|写的是|显示|说|问|提示)[：:]?"
                            r"(?:“[^”]*”|「[^」]*」|\"[^\"]*\")[，,]\s*")
RETURN_SHIPMENT = re.compile(r"退件|回寄|寄回|退回|退货物流")
REPLACEMENT_SHIPMENT = re.compile(r"换发|补发|重寄|补寄|寄新|换货.{0,10}(?:重新寄|寄来|寄给我)")
DELIVERY_EVENT = re.compile(r"签收|签的|签了|实收|妥投|收货|收到|送达|送到|交付|入库|入仓|到(?:商家|卖家|仓库)")

# Roles are candidate meanings, not evidence about any particular order.
ROUTES = {
    "受理门槛": ("return_rules", "把已经收到的商品寄回商家，咨询退换的资格、最后日期、什么情况下不允许、包装拆开还能不能办理"),
    "退换件数": ("return_count", "已经买的指定规格，还剩几件能退换，能提交申请的数量，有几份已被占用"),
    "办理进展": ("progress", "查看已经提交的售后申请目前走到哪一步，审核结果、仓库查验、换发状态"),
    "退回款项": ("refund", "买家退货后有没有收到返还的钱，金额多少，退回款有没有记账"),
    "交易概况": ("order_summary", "梳理这笔买卖，一共买了些什么、当前订单状态、成交明细"),
    "收发节点": ("timeline", "查什么时候下单、哪天卖家寄出、何时买家签收，商品包裹寄到哪里"),
    "成交金额": ("bill", "查询当初付出去的费用，购买花出去多少钱，对账时核对一件或整笔多少钱"),
    "所选配置": ("specs", "想知道原来拍的是哪款，核对选购时的版本、款式颜色尺寸、可选项选了哪一个"),
    "商品指引": ("manual", "归纳随商品附带的说明，怎么使用、充电、组装、清洁、护理，操作方法或产品介绍"),
    "其它规格": ("product", "产品的部件、风格、品牌、结构、重量、材料、尺寸、技术参数或售后无关问题"),
}


def clean_turn(text):
    return QUANTIFIED.sub("", text.strip()).strip()


def referenced_index(reference, count):
    if reference.startswith(("前", "后")):
        if count == 2:
            return 0 if reference.startswith("前") else 1
    elif reference.startswith("最后"):
        return count - 1
    else:
        number = re.search(r"[一二三四五六七八九十两]+|[0-9]+", reference)[0]
        index = turn_number(number)
        if 1 <= index <= count:
            return index - 1


def split_questions(question):
    # Reported speech supplies context only when the following question needs it.
    if (preface := QUOTED_PREFACE.match(question)) and has_subject(question[preface.end():]):
        question = question[preface.end():]
    if DEFERRED.match(LEAD_IN.sub("", question)) and "而是" in question:
        question = question.split("而是", 1)[1]
    parts = []
    for chunk in COORDINATOR.split(question):
        start = 0
        for match in JOINER.finditer(chunk):
            first = clean_turn(chunk[start:match.start()])
            rest = clean_turn(chunk[match.end():])
            separated = match[0].startswith(("，", ",", "、")) or match[0].startswith("还")
            asks_after = (has_subject(rest) or QUERY_CUE.search(rest)
                          or separated and any(has_subject(item) or ASK_CUE.search(item) or item.endswith("呢")
                                               for item in re.split(r"[，,、]", rest)[:2]))
            if CLAIM_CONTEXT.search(first) and CLAIM_LIST.search(first) and CLAIM_PREDICATE.search(rest):
                continue
            if not QUERY_CUE.search(first) and re.search(r"(?:寄回|退回|交回|交寄|申请)(?:时|的时候)$", first):
                continue
            asks_before = has_subject(first) and (separated or QUERY_CUE.search(first) or
                                                  first.endswith(("吗", "呢", "么")) or ORDER_FIELD.search(first))
            if separated and ASK_CUE.search(first):
                # A comma can separate independent questions, even when a
                # subject is expressed using a pronoun or a shortened label.
                asks_before = asks_before or not re.search(r"^(?:如果|假如|要是|我不知道|我不确定)", first)
            deferred = DEFERRED.match(LEAD_IN.sub("", first))
            if first and rest and (deferred and separated or asks_after and asks_before):
                if not deferred:
                    parts.append(first)
                start = match.end()
        if last := clean_turn(chunk[start:]):
            parts.append(last)
    if len(parts) > 1:
        requested = [part for part in parts if not DEFERRED.match(LEAD_IN.sub("", part))
                     and part not in {"你好", "您好", "谢谢", "谢谢你", "辛苦了", "麻烦了"}]
        return requested or parts
    return parts or [question]


def has_subject(question):
    return (rule_route(question) is not None or requested_property(question + "？") is not None
            or bool(GENERAL_SIZE.fullmatch(clean_turn(question)))
            or bool(re.search(r"(?:内|外|净|有效|总)(?:宽|厚|高|深|长)(?:度)?(?:是|有)?(?:多少|几)", question)))


# A numbered dialogue turn and a numbered item within one answer are different
# references. Bare “第一项/第一个问题” keeps its existing within-answer meaning.
TURN_NUMBER = r"([零一二三四五六七八九十百千两\d]+)"
TURN_UNIT = r"(?:轮(?:对话|咨询|提问)?|条(?:咨询|提问|消息)|次(?:问(?:的|你)?|提问|咨询))"
HISTORY_FIRST = re.compile(r"(?:最开始|一开始|最初|最早|开头|头一)(?:时|的|我|你|说的|问的|提的|那|第?一|个|次|条|轮){0,9}(?:问|提问|问题|咨询|那轮|那条)|"
                           r"(?:最开始|一开始|最初|开头)(?:的)?那(?:个|条|轮)(?:呢|$)")
HISTORY_TOPIC = re.compile(r"(?:之前|先前|前面|早先|早些时候|早一点|刚才|刚刚|上面|前头).{0,10}?"
                           r"(?:问|提到|提过|说|谈|聊|查|核对)|回到.{0,18}?(?:那[条轮个次笔件]|话题|问题)")
IMMEDIATE_RECALL = re.compile(r"(?:你|我)?(?:刚才|刚刚|刚)(?:那(?:一)?(?:条|个问题|句话)|说的那(?:条|个)|问的那(?:条|个))"
                              r"(?:[，,]\s*)?(?:你|请|能不能|可以)?(?:再)?(?:跟我|给我|帮我)?"
                              r"(?:说|讲|复述|核对|确认)(?:一遍|一次|一下)?[吗呢吧呀]?|"
                              r"(?:你|我)?(?:刚才|刚刚|刚)(?:说|问)(?:过|了|的)?(?:是)?(?:多少|什么|啥)(?:来着)?[呢吗呀]?")
QUESTION_RECALL = re.compile(r"(?:我|刚才|刚刚|最开始|最初|一开始).{0,10}问(?:过|了|的)?(?:是)?(?:什么|啥)(?:问题)?(?:来着)?[吗呢呀]?$")
QUESTION_ORDINAL = re.compile(r"第\s*" + TURN_NUMBER + r"\s*(?:(?:个|条|轮(?:的)?)?(?:问题|提问)|题|轮|问)")
ORIGINAL_WORDING = re.compile(r"原话|原句|照原样|一字不[改差]|怎么问的|问(?:的|了|过)?(?:是)?(?:什么|啥)|"
                             r"(?:提问|问题|第[一二三四五六七八九十\d]+题)(?:的内容)?(?:是|叫)(?:什么|啥)")
SHOW_OFFERED = re.compile(r"(?:那|好|好的|行|可以|麻烦|请|帮我|把|给我|查看|展示|显示|展开|看|刚才|上面|前面|列的|列出的|"
                          r"这几项|那几项|这几条|那几条|这些|那些|选项|资料|项目|先|一起|我想|我想看|[，, ])*"
                          r"(?:全部|全都|所有|都|全)(?:给我|帮我|一起|先|要|想|看|列|讲|说|展示|显示|展开|列出|介绍|核对|"
                          r"出来|一下|一遍|一眼|看看|讲讲|说说|查查|了解|选项|资料|项目|字段|内容|了|吧|呗|下|[，, ])*")
GENERAL_SIZE = re.compile(r"(?:(?:你好|请问|我想问|能告诉我|帮我看看)[，, ]*)?"
                          r"(?:(?:这|那)(?:个|件|款|套|只|本|块)?(?:东西|商品|产品|实物)?|它|本体|整件商品)?"
                          r"(?:的|本身|整体|实物|成品|本体|外形|实际|大概|大约|差不多|到底|约|有|是)*"
                          r"(?:多大(?:尺寸)?|尺寸(?:大概|大约|约|有|是)*(?:多少|多大)|"
                          r"尺寸(?:有没有|是否|有无)(?:写|标|列|注明|记录)(?:明|出|清楚|说明)?|"
                          r"长宽高(?:各|分别)?(?:是|有)?多少)[呢啊呀吗]?")
MENU_REFERENT = re.compile(r"^(?:(?:麻烦|请|把|回到|就|看下|我想看|选|从|在|你)*\s*)"
                           r"(?:(?:当前|最近|保留的|现有|这些)(?:的|保留的|这段)?(?:记录|窗口)(?:里|内|中|的)*)?"
                           r"(?P<ref>(?:倒数)?第[零一二三四五六七八九十百千两\d]+轮|"
                           r"上上轮|上一轮|上条|刚才|之前|早先|前面|最初那[次轮]|最开始那[次轮])"
                           r"(?:(?:里|中|你|曾经|刚|给我|给|列出|列|提供|提到|过|的|那些|这几项|那几项|选项|菜单|字段|项目|内容|当中)*)[，,、：: ]*")
MENU_POSITION = re.compile(r"(?:(?:我|那|就|先|只|想|要|请|帮我|看|查|选|核对|其中|菜单里|选项里|的|把|给我)*)"
                           r"(?P<pos>第[一二三四五六七八九十两\d]+(?:项|个|条)|前者|后者|最后一(?:项|个|条))"
                           r"(?:的)?(?:内容|值|数值|依据|是什么|是多少|再说一次|再讲一遍)?[呢吧]?")


def menu_command(question, fields):
    ref = MENU_REFERENT.match(question)
    body = question[ref.end():] if ref else question
    if SHOW_OFFERED.fullmatch(body):
        choice = ("all", "")
    elif position := MENU_POSITION.fullmatch(body):
        choice = ("position", position["pos"])
    else:
        subject = re.sub(r"^(?:(?:那|我|就|先|只|想|要|请|帮我|看|查|选|核对|其中|的|把|给我)+)", "", body)
        subject = re.sub(r"(?:那一项|这项|一项|是多少|是什么|呢|吧)$", "", subject).strip()
        if len(subject) < 2 or not any(subject in name or name == subject for name in fields):
            return None
        choice = ("name", subject)
    return ref["ref"] if ref else "", choice
HISTORY_LABELS = {
    "金额": r"多少钱|几块钱|价格|价钱|金额|单价|实付|总价|总额|合计|这件花了|整单花了",
    "成交单价": r"单价|每件|单件|一个多少钱",
    "整单金额": r"整单|全单|整笔订单|订单总额|订单总价",
    "尺寸": r"尺寸|外厚|总高|厚度|多厚|宽度|多宽|外宽|高度|多高|直径|孔距|中心距|有效宽",
    "厚度": r"外厚|总厚|厚度|多厚", "高度": r"总高|高度|多高",
    "数量": r"数量|买了几|买了多少|多少件|几件",
    "收货": r"签收|收货时间|哪天收到|什么时候收到|何时收到",
    "物流": r"单号|运单|快递|包裹|物流|承运", "发货": r"发货|发出|派送",
    "退换申请": r"退货|换货|退换|申请", "退款": r"退款|退了多少|退款到账",
    "收货问题": r"少件|缺件|破损|发错|错发|工单", "发票": r"开票|发票",
    "电池": r"电池|几号电池", "续航": r"续航|能连续用|使用几小时",
    "洗护": r"洗护|清洗|怎么洗|机洗|水洗|手洗|洗碗机", "安装": r"安装|组装|怎么装",
    "冲调": r"冲调|冲泡|怎么冲|怎么泡",
}


def turn_number(value):
    if value.isascii() and value.isdigit():
        return int(value)
    digits = "零一二三四五六七八九"
    value = value.replace("两", "二")
    total = pending = 0
    units = {"十": 10, "百": 100, "千": 1000}
    last_unit = 10000
    for char in value:
        if char in digits:
            pending = digits.index(char)
        elif char in units and units[char] < last_unit:
            last_unit = units[char]
            total += (pending or 1) * last_unit
            pending = 0
        else:
            return 0
    return total + pending


def history_selector(question):
    if reversed_turn := re.search("倒数第" + TURN_NUMBER + TURN_UNIT, question):
        return "relative", turn_number(reversed_turn[1])
    if numbered := re.search("第" + TURN_NUMBER + TURN_UNIT, question):
        return "absolute", turn_number(numbered[1])
    if HISTORY_FIRST.search(question):
        return "absolute", 1
    if successive := re.search(r"(上{2,4})(?:一|个)?(?:轮|条|次|问|问题)", question):
        return "relative", len(successive[1])
    if re.search(r"再上一(?:轮|条|次|问|个问题)", question):
        return "relative", 2
    if IMMEDIATE_RECALL.fullmatch(question):
        return "active", 1
    if re.search(r"上一(?:轮|条咨询|次提问)|(?:刚刚|刚才|上一条).{0,5}问(?:了|的)?(?:什么|啥)", question):
        return "relative", 1
    ordinal = QUESTION_ORDINAL.search(question)
    if ordinal and (ORIGINAL_WORDING.search(question) or re.search(r"(?:再|重新)(?:回)?答(?:一次|一遍|一下)", question)):
        return "absolute", turn_number(ordinal[1])
    if HISTORY_TOPIC.search(question) and not PRIOR_ITEM.fullmatch(question) and not SOURCE_RECAP.fullmatch(question):
        return "topic", None
    if re.search(r"(?:复述|重复|再说|照抄).{0,8}(?:我.{0,3})?(?:原话|原句)", question):
        return "relative", 1
    return None


def history_topics(text, fields):
    topics = {key for key in fields if key in text}
    topics.update(label for label, pattern in HISTORY_LABELS.items() if re.search(pattern, text))
    if GENERAL_SIZE.fullmatch(clean_turn(text)):
        topics.add("尺寸")
    if prop := requested_property(text + "？"):
        topics.add(prop)
    return topics


def claim_detail_fields(question, *, referenced=False):
    q = LEAD_IN.sub("", question)
    claim_reference = referenced or re.search(r"(?:MR|MX)-[A-Z0-9]+", q, re.I)
    context = claim_reference or CLAIM_CONTEXT.search(q) or RETURN_LEG.search(q)
    if not context:
        return ()
    fields = []
    if RETURN_DESTINATION.search(q) and (claim_reference or RETURN_LEG.search(q) or "售后" in q):
        outbound = re.search(r"原(?:订单|单|包裹)|下单时|我下单|买家|我(?:自己)?的收货|(?:送|寄)给我|购买时", q)
        merchant = re.search(r"(?:退货|退件)(?:街道|收货|收件|详细)?(?:地址|地点|电话|收件人)|退回|寄回|"
                             r"(?:商家|店家|卖家)的?(?:退件|收货|收件|接收|地址|电话|联系|手机)", q)
        if outbound and not merchant:
            fields.append("outbound_destination")
        else:
            fields.append("destination")
    if REGISTERED_HANDOFF.search(q) and not re.search(r"能否|还能|可不可以|怎么改|能不能", q):
        fields.append("handoff")
    if CLAIM_ATTACHMENT.search(q) and not re.search(r"怎么上传|如何上传|需要|要不要|需不需要|必须|支付|付款|扣款", q):
        fields.append("attachments")
    if CLAIM_REASON.search(q) and not re.search(r"什么(?:情况|原因).{0,8}(?:会|可以|不能|允许)|"
                                                r"(?:应|可以|要|该)(?:该)?怎么(?:填|写)|(?:原因|理由)怎么(?:填|写)(?!的)", q):
        reviewer = CLAIM_REVIEWER.search(q)
        if (not reviewer and (CLAIM_AUTHOR.search(q) or APPLICATION_REASON.search(q))
                or reviewer and re.search(r"我.{0,7}(?:填|写|说)", q)):
            fields.append("reason")
        if reviewer:
            fields.append("review")
    return tuple(fields)


def issue_fields(q):
    """Requested facts within an already identified receipt report."""
    fields = []
    if re.search(r"(?:补寄|补发|重寄|补件).{0,10}(?:单号|运单|快递|物流|寄出了|发出了)|"
                 r"(?:单号|运单|物流).{0,5}(?:补寄|补发)", q):
        fields.append("shipment")
    when = bool(WHEN.search(q) or re.search(r"几点|多久", q))
    if when and re.search(r"登记|上报|反馈|报的|提交", q):
        fields.append("submitted_at")
    if re.search(r"我.{0,8}(?:填|报|写|说|反[馈映]|登记).{0,12}(?:内容|说明|什么|哪种|哪些|怎么|原话)|"
                 r"我(?:报|写|填|说|反馈)的(?:内容|情况|说明)|问题(?:描述|原文|内容)|"
                 r"(?:登记|反馈|报的).{0,7}(?:什么情况|什么内容|哪个问题|原话)", q):
        fields.append("report")
    if re.search(r"接手|受理时|刚受理|(?:商家|客服|店家|管理员).{0,4}最初|开始处理|开始核对", q):
        fields.append("reviewing")
    elif re.search(r"最终.{0,8}(?:处理|结论|答复|回复|意见|解决)|结案|处理结果|解决结果|处理结论", q):
        fields.append("resolved")
    elif re.search(r"(?:商家|店家|卖家|客服|管理员).{0,10}(?:意[见思]|写|回复|答复|备注|说了|处理方案)|"
                   r"处理意见|处理方案|怎么处理的|怎么回复|怎么答复|给了什么答复", q):
        fields.append("reply")
    return fields


# Limit each measurement to its own kind of evidence and, for related parts,
# to that part's field. The first pattern identifies the product's record family.
COMPONENT_MEASURES = (
    (r"纸张定量|内页页数", r"纸.{0,8}(?:克重|多少克|定量|平方米)|(?:每平方米|平方克重).{0,5}纸", "纸张定量", r"纸张定量|纸张克重"),
    (r"纸张定量|内页页数", r"(?:几|多少)页|页数", "每本页数", r"内页页数|每本页数|页数"),
    (r"片数|拼成尺寸", r"拼.{0,9}(?:多少|几)[块片]|(?:几|多少)[块片].{0,7}拼|片数", "拼图片数", r"片数"),
    (r"拼成尺寸", r"拼(?:好|成|完).{0,15}(?:尺寸|宽|长|大)|成品.{0,5}尺寸", "拼成尺寸", r"拼成尺寸|拼好尺寸"),
    (r"拼成尺寸", r"(?:外?包装|盒子|盒身|外盒).{0,12}(?:尺寸|多[大长宽高]|这么大|大小)", "包装盒尺寸", r"(?:外?包装盒?|外盒|盒身)尺寸"),
    (r"适配水瓶直径|平板舱|电脑舱", r"(?:瓶|瓶套).{0,14}(?:多粗|最粗|直径|口径)|(?:直径|多粗).{0,6}瓶",
     "适配水瓶直径", r"适配水瓶直径"),
    (r"适配水瓶直径|平板舱|电脑舱", r"平板.{0,13}(?:寸|多大|尺寸)|(?:几|多少)寸.{0,8}平板",
     "适配平板尺寸", r"平板舱|适配平板尺寸|平板或电脑舱"),
    (r"适配水瓶直径", r"(?:瓶子?|水壶).{0,12}(?:容量|毫升|装多少水)", "水瓶容量", r"(?:适配)?(?:水瓶|瓶身)容量"),
    (r"线长", r"线.{0,12}(?:多长|长度|(?:几|多少)(?:[厘毫]?米|英尺))|(?:有多长|多少米).{0,5}线", "线长", r"线长|随附线长|内置线长"),
    (r"线长|传输速率|接口", r"(?:额定|标[称的示注]|最高|上限|最大).{0,8}(?:功率|瓦)|功率.{0,6}(?:上限|几瓦|多少瓦)",
     "额定或最高标示功率", r"(?:标示|额定|最高|标称){0,3}功率"),
    (r"线长|传输速率|接口", r"(?:数据|传输|传东西).{0,15}(?:最快|最高|速率|Gbps)|(?:几|多少)\s*Gbps",
     "标示传输速率", r"(?:标示|标称|标注)?传输(?:速度|速率)"),
    (r"适配门厚|所需门缝", r"门.{0,8}(?:门缝|顶.{0,10}缝|缝隙)|门顶.{0,10}缝", "安装所需门缝", r"所需门缝|门缝要求"),
    (r"适配门厚|所需门缝", r"门.{0,5}(?:多厚|厚度|厚)|适配门厚", "适配门厚", r"适配门厚"),
    (r"轨迹球", r"(?:拇指|轨迹|拨).{0,8}球.{0,6}(?:直径|多大|毫米)", "轨迹球规格", r"轨迹球"),
    (r"轨迹球", r"滚轮.{0,6}(?:直径|多大|毫米)", "滚轮直径", r"滚轮直径"),
    (r"单瓶标示容量", r"(?:每|单|一)瓶.{0,14}(?:容量|多少|盎司|毫升)", "单瓶容量", r"单瓶(?:标示)?容量"),
)
LOAD_COMPONENTS = (
    (r"整[架车套组]|整个.{0,5}(?:一起|连)|整体|总承重|总上限|(?:两|二|多)[只个篮].{0,9}(?:合|一起|一块|加起来)|(?:加起来|合计|总共).{0,5}(?:能放|承重)",
     "整体总承重", r"总承重|整体承重|整[架车套]承重"),
    (r"底层|下层|(?:底下|下边|下面|最下面).{0,4}层", "底层承重", r"底层承重|下层承重"),
    (r"中层|中间.{0,4}层", "中层承重", r"中层承重"),
    (r"上层|顶层|最上面.{0,4}层", "上层承重", r"上层承重|顶层承重"),
    (r"挂杆|横杆|挂衣.{0,5}杆|杆子", "挂杆承重", r"挂杆承重|横杆承重"),
    (r"主体|盒体|箱体", "主体承重", r"主体承重|盒体承重|箱体承重"),
    (r"内架|内层架|里面.{0,4}架", "内架承重", r"内架承重|内层架承重"),
    (r"挂钩|小钩|钩子|单钩|每.{0,3}钩", "单钩承重", r"(?:每个|单|小|挂)钩承重"),
    (r"层板|每.{0,2}层|单层|每块.{0,4}板", "层板承重", r"单层承重|层板承重|每块小层板承重"),
    (r"篮|筐", "单篮承重", r"单篮承重|每篮承重"),
)
LOAD_ASK = re.compile(r"承重|载重|负荷|荷重|总上限|(?:放|装|吊|挂|压|顶|扛|撑).{0,7}(?:多重|几[磅斤]|多少[磅公千斤]|几公斤)|"
                      r"(?:几|多少)(?:磅|公斤|千克).{0,5}(?:能挂|能放|撑得住)|"
                      r"(?:放|吊|挂|压).{0,4}\d+(?:\.\d+)?\s*(?:千克|公斤|磅)")


def named_measurements(question, fields):
    """Resolve coordinated, explicitly named specifications in the buyer's order."""
    scalar = {name for name, datum in fields.items() if re.search(r"\d", str(datum["value"]))}
    if not scalar:
        return []
    dimension = r"[\u4e00-\u9fff]{2,10}(?:长度|宽度|厚度|高度|直径|孔距|间距|外宽|内宽|净宽)"
    focused = re.fullmatch(r"规格栏中的(.+?)是多少[？?]?", question)
    if focused and (focused[1] in scalar or re.fullmatch(dimension, focused[1])):
        return [(focused[1], re.escape(focused[1]))]
    suffix = r"(?:分别|各自|各)(?:是|有|为)?(?:多少|多大|几(?:毫米|厘米|克|个|件))"
    match = re.fullmatch(r"(.+?)" + suffix + r"[呢呀啊？?]*", question)
    if not match:
        return []
    phrase = re.sub(r"^(?:请问|想问下|帮我核对一下|我想知道|我买的这件|这件的)+", "", match[1])
    subjects = [part.strip() for part in re.split(r"以及|和|与|、", phrase)]
    if not 2 <= len(subjects) <= 4 or not any(name in scalar for name in subjects):
        return []
    # An absent, explicitly named dimension has no evidence. Keep it separate
    # from neighbouring fields even if both happen to have the same unit.
    if not all(name in scalar or re.fullmatch(dimension, name) for name in subjects):
        return []
    return [(name, re.escape(name)) for name in subjects]


def measurement_requests(question, fields):
    if named := named_measurements(question, fields):
        return named
    keys = " ".join(fields)
    requests = []
    if "承重" in keys and LOAD_ASK.search(question):
        matches = [(found.start(), label, pattern) for cue, label, pattern in LOAD_COMPONENTS
                   if (found := re.search(cue, question))]
        if any(label == "整体总承重" for _, label, _ in matches) and not re.search(r"分别|或|以及|和|与|每只|单篮", question):
            matches = [item for item in matches if item[1] == "整体总承重"]
        if any(label in {"底层承重", "中层承重", "上层承重"} for _, label, _ in matches):
            matches = [item for item in matches if item[1] != "层板承重"]
        requests.extend(matches or [(LOAD_ASK.search(question).start(), "承重上限", r".*承重")])
    if re.search(r"承重|纸张定量|单瓶标示容量", keys):
        if gross := re.search(r"(?:连|含|带|加上).{0,6}(?:瓶子|瓶身|外包装|外箱).{0,7}(?:称|重|克|盎司)", question):
            requests.append((gross.start(), "含包装重量", r"含包装重量|毛重|包装总重"))
        elif mass := re.search(r"自重|(?:自己|本身|本体|空车|空架).{0,5}(?:重|几克)|(?:整本|一本|这本|这册).{0,12}(?:多重|多少克|几克|总重)", question):
            requests.append((mass.start(), "商品自重", r"自重|商品自重|整本重量|本体重量"))
    elif fields and (mass := re.search(r"自重|本体重量", question)):
        requests.append((mass.start(), "商品自重", r"自重|(?:商品|产品|本体)(?:自重|重量)"))
    actual_power = re.search(r"(?:实际|实测|持续|一定).{0,12}(?:功率|充.{0,6}瓦)", question)
    if actual_power and "功率" in keys:
        requests.append((actual_power.start(), "实际充电功率", r"实际充电功率|实测充电功率"))
    for family, cue, label, pattern in COMPONENT_MEASURES:
        if re.search(family, keys) and (found := re.search(cue, question, re.I)):
            if label == "拼图片数" and re.search(r"块钱|(?:花|付|卖|价|值).{0,8}(?:多少|几)块", question):
                continue
            if label == "额定或最高标示功率" and actual_power:
                continue
            if label == "线长":
                if re.search(r"另购|另外买|另配|自备", question):
                    label, pattern = "另配线材长度", r"另配线长|另购线长"
                elif "内置" in question:
                    label, pattern = "内置线长", r"内置线长"
                elif re.search(r"随附|附带|套装", question):
                    pattern = r"线长|随附线长"
            if label == "适配平板尺寸" and re.search(r"内宽|内深|多宽|多深|净宽", question):
                label, pattern = "平板舱内部尺寸", r"平板舱内部尺寸|平板舱内宽"
            if label == "标示传输速率" and re.search(r"实测|实际|保证|持续|读取|写入|拷贝|复制", question):
                continue
            requests.append((found.start(), label, pattern))
    return list(dict.fromkeys((label, pattern) for _, label, pattern in sorted(requests)))


def rule_route(question):
    q = LEAD_IN.sub("", question)
    has_return = RETURN.search(q)
    if claim_detail_fields(q):
        return "claim_detail"
    if SHIPPING_FEE.search(q):
        return "shipping_fee"
    if (PARCEL_ALLOCATION.search(q) or PARCEL_CARRIER.search(q) or PARCEL_NUMBER.search(q)
            or PARCEL_POSITION.search(q) and (DELIVERY_EVENT.search(q) or re.search(r"哪天|何时|什么时候|走到哪", q))):
        return "timeline"
    if SUMMARY.search(q) and ORDER.search(q) and MANUAL.search(q):
        return "order_and_manual"
    if PROMOTION.search(q):
        return "promotion"
    if EXTERNAL.search(q) and not re.search(r"退款|退回的[钱款]|返款", q):
        return "external"
    if REFUND.search(q):
        estimate, posted = REFUND_ESTIMATE.search(q), REFUND_POSTED.search(q)
        if estimate and posted and re.search(r"一样|一致|相同|差|对比|分别|核对", q):
            return "refund_compare"
        if (estimate or "退多少" in q) and not (posted or re.search(r"已经|实际", q)):
            return "refund_quote"
        return "refund"
    if (RETURN_SHIPMENT.search(q) or REPLACEMENT_SHIPMENT.search(q)) and (DELIVERY_EVENT.search(q) or
            re.search(r"运单|快递|承运商|物流|到哪|走件|发出|发货|揽收", q)):
        return "timeline"
    if CLAIM_CONTEXT.search(q) and (
            re.search(r"哪[一几]?笔|有哪些申请|哪些申请|办到哪|处理得怎么样", q) or
            CLAIM_LIST.search(q) and PROGRESS.search(q)):
        return "progress"
    if has_return:
        if QUANTITY.search(q):
            if CONDITION.search(q) and re.search(r"还能不能|什么时候|哪些情况|条件|规则|限制|拆封|开封|期限|多久", q):
                return "return_rules"
            return "return_count"
        if PROGRESS.search(q) and not re.search(r"要什么|哪些.*条件|什么情况|多久.{0,5}(?:才|内能)(?:申请)?退|批准.{0,4}才能", q):
            return "progress"
        if CONDITION.search(q) or WHEN.search(q):
            return "return_rules"
        if RETURN_GUIDE.search(q):
            return "return_steps"
        return "return_rules"
    if re.search(r"(?:怎么|如何|在哪|哪里|怎样).{0,5}(?:登记|反馈|报告|上报|反映)", q):
        return "issue"
    if ISSUE_CONTEXT.search(q) and any(pattern.search(q) for pattern in ISSUE_KINDS.values()):
        return "issue_progress"
    if re.search(r"收货问题|问题(?:登记|记录|进度)|反馈.{0,5}(?:结果|进展|进度|处理)|(?:缺件|破损|错发).{0,10}(?:进度|处理了|反馈|有结果)", q):
        return "issue_progress"
    if RECEIPT_CONTEXT.search(q) and ITEM_CONDITION.search(q):
        return "item_condition"
    if re.search(r"售后.{0,8}(?:进度|进展|状态|到哪一步|申请|到哪儿)|(?:申请|工单).{0,6}(?:进度|进展|状态|审核|编号)|处理到哪步", q):
        return "progress"
    if re.search(r"售后.{0,12}(?:条件|政策|规则|期限|时效|时限|有效|过期|注意)|受理.{0,6}(?:范围|限制|条件)|退不退得了", q):
        return "return_rules"
    if ISSUE.search(q):
        return "issue"
    if re.search(r"(?:买|订|下单|收货|签收)(?:到|了|的)?(?:有|是)?(?:几|多少)(?:件|份|个|套|盒|袋|包|支|双|瓶)(?:商品|货)?[呢呀啊吗]?$", q):
        return "purchased_count"
    if re.search(r"(?:这|那)(?:一?[件款只本双盒袋]|行)(?:我)?(?:买|订|拍)(?:了)?多少[呢呀啊]?$", q):
        return "purchased_count"
    if ((TIMELINE.search(q) and WHEN.search(q)) or DELIVERY.search(q)
            or re.search(r"(?:是不是|是否|有没有|已[经]?|还没).{0,3}(?:收货|收到|送达|签收|派送|发货)(?:了|[吗么])?$", q)
            or re.search(r"收货|派送|发货|签收|下单|物流", q) and re.search(r"记录|状态|进度|了吗|了没", q)):
        return "timeline"
    if COST.search(q) and (ORDER.search(q) or LINE_COST.search(q)
                           or not re.search(r"现在|还卖|换新|寄件|电费|耗电|耗材|运费", q)):
        return "bill"
    if SPEC.search(q):
        return "specs"
    if ORDER.search(q) and (SUMMARY.search(q) or re.search(
            r"订单号|单号|(?:买|订)了(?:什么|啥|哪[些几])|查这.*单|订单状态|订单.{0,3}明细|订单.{0,3}详情|这笔.{0,4}怎么样", q)):
        return "order_summary"
    if MANUAL.search(q) or SUMMARY.search(q):
        return "manual"
    return None


def rank(lane, question, roles, *, scope, acceptance=(-4.5, 1.25)):
    if lane is None or not lane.status().get("enabled"):
        return None
    # The catalogue ranker normally declines transactional words. Preserve the
    # meaning in the prompt and let the same weights compare scoped descriptions.
    query = re.sub(r"退货|退款|订单|物流|售后|我收到", lambda m: {
        "退货": "把商品寄回", "退款": "款项退回", "订单": "购物交易",
        "物流": "配送", "售后": "购后服务", "我收到": "买家收到",
    }[m[0]], question)[:140]
    product = "当前已购商品"
    row = dict(id=scope, status="active", product=product, condition=scope, fields=dict.fromkeys(roles),
               roles={key: (scope, description, "阅读顾客问题后核对所需资料")
                      for key, description in roles.items()})
    result = lane.suggest([row], dict(product=product, condition=scope, question=query), acceptance=acceptance)
    if result.get("mode") == "model":
        return result["fields"][0]
    return None


ROUTE_FAMILIES = (
    (re.compile(r"退|寄.{0,5}回|送.{0,3}回|往回送|拒.{0,3}收|审核|审批|受理|售后|商家收不收"), {"return_rules", "return_count", "progress", "refund"}),
    (re.compile(r"收货|签|派送|快递|包裹|发货|寄出|到手|货.*(?:到|哪)"), {"timeline", "order_summary"}),
    (re.compile(r"价|款|钱|支付|付款|买.{0,4}贵|扣"), {"bill", "refund", "order_summary"}),
    (re.compile(r"买|订|单|当[时初]|原来|配置|拍下|选[过的了]|那次|这笔"), {"order_summary", "specs", "timeline", "bill"}),
    (re.compile(r"说明|说过|上面写|牌子.{0,6}说|写明|手册|使用|怎么弄|操作|保养|配件|功能"), {"manual"}),
)


def infer_route(lane, question):
    if DEFERRED.match(question):
        return None
    candidates = {route for pattern, routes in ROUTE_FAMILIES if pattern.search(question) for route in routes}
    if not candidates:
        return None
    eligible = {key: meaning for key, (route, meaning) in ROUTES.items() if route in candidates | {"product"}}
    label = rank(lane, question, eligible, scope="按所选订单商品核对资料", acceptance=(-5.0, 1.05))
    return ROUTES[label][0] if label else None
