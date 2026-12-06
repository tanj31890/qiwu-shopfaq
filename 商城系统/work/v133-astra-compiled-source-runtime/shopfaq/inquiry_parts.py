"""Find live requests and premises in the original buyer utterance."""

from dataclasses import dataclass
import re
from unicodedata import normalize

from measurement_contract import MEASURE
from spec_dialogue import WITHDRAW_REQUEST

# A comma can separate a model name, a measurement, or a real question.
SOFT_BOUNDARY = re.compile(r"[,，、]+\s*(?:以及|并且)?|(?:另外(?![一二两三四五六七八九十\d]+[杯份批张片包件个只])|"
                           r"另问(?:一下|下)?|顺便|顺带|再问(?:一下|下)?|"
                           r"还有(?!\s*(?:一?[个张笔份条])?\s*(?:单号|订单号)))(?=.{2,})|"
                           r"(?<!我)(?=(?:我)?(?:还|也)想(?:问|知道|了解).{2,})")
HARD_BOUNDARY = re.compile(r"[?？!！;；。\r\n]+")
LOOKUP_LIST = re.compile(r"^(?:我(?:这次|现在)?\s*)?(?:请(?:帮我)?|麻烦(?:帮我)?)?\s*"
                         r"(?:想(?:要)?|要)?(?:查(?:看|询|一下)?|核对(?:一下)?|了解(?:一下)?)\s*(?P<items>[^?!。；;\r\n]+?)[?。!]*$")
LOOKUP_LIST_JOIN = re.compile(r"\s*(?:[,、]\s*(?:(?:以及|及|和)\s*)?|以及)\s*")
PACKAGE_LOOKUP_FIELD = re.compile(r"(?:外?包装|外箱)(?:完整的?|标称的?|总)?(?:毛重|重量|尺寸|长宽高)")
LEADING_PREMISE = re.compile(r"^(?:如果|假如|要是|倘若|只要|条件是|前提是|只在|放在|装上|取下|卸下|拆下|拿掉)")
REQUEST_ONLY = re.compile(r"^(?:能不能|能|可以)?(?:先|帮我)?(?:报|给|说|讲|告诉)(?:个|个准)?(?:数|数字|答案|说法)(?:吗|呢|嘛)?$")
UNMEASURED_STATEMENT = (
    r"(?:我)?(?:不清楚|不知道|说不准|不确定)(?:待(?:装|放|倒|比较)的?|"
    r"(?:本人|我自己|我|自己|手边|手上)(?:的)?(?:这|那)?(?:杯|份|张|块|件|瓶|袋|箱|台))"
    r"[^，,。！？!?；;]{0,14}(?:多少|多重|多宽|多高|多大)"
)
MEASUREMENT_PREMISE = re.compile(rf"^{UNMEASURED_STATEMENT}$")
STRONG_QUESTION = re.compile(
    r"是什么|什么意思|什么料|什么材质|多少|多久|多长时间|何时|几时|什么时候|啥时候|哪(?:一)?天|"
    r"几(?:公斤|千克|厘米|毫升|小时|分钟|工作日|"
    r"[颗块片条根个斤毫米秒升年月天时])|哪种|怎么|如何|需不需要|"
    r"用不用|要不要|能不能|可不可以|会不会|有没有|是不是|是否|能否|(?:可以?|能).{1,18}(?:吗|么)|"
    r"还有.{1,18}(?:吗|么)|会.{1,12}(?:吗|么)|好不好|行不行|合不合适|正常吗|接下来怎么办|"
    r"(?:放|装|塞|塞进|夹)(?:得下|得进)(?:吗|么|不)"
)
ORDER_REFERENCE = re.compile(r"(?<![A-Z0-9-])CO-\d{4}(?![A-Z0-9-])", re.I)
PAYMENT = re.compile(r"付款|支付|实付|实际(?:上)?付|付了多少|花了多少|付了没|有没有付|多少钱|几块钱|扣(?:走|了|款)|"
                     r"买成多少|买时.{0,5}价|当时.{0,5}价|成交价|单价|合计多少")
CHECKOUT = r"(?:结(?:完|过|了|这笔|那笔)?账|买(?:完|过|了)?单|付(?:完|过|了)?款)"
MONEY_QUESTION = r"(?:多少(?:一笔)?(?:钱|元|人民币)|几(?:多钱|块钱?|元)|多大(?:一)?笔钱|(?:多少|多大)(?:的)?(?:金额|数目)|(?:总额|总数|总金额)(?:是|为)?多少)"
LEDGER_MOVEMENT = r"(?:过账|扣账|实扣|划(?:走|扣|给)|收(?:进来|了我|了我这边|取|入)|商家实收)"
CARD_CONTEXT = r"(?:银行卡|(?:我(?:的)?)?卡(?:里|上)|(?:我(?:的)?)?账户)"
CARD_DEBIT = (rf"(?:从|由)?\s*{CARD_CONTEXT}\s*(?:合计|一共|共|总共|实际)?"
              r"(?:刷(?:走|掉|了)|扣(?:走|掉|了)|划(?:走|掉|了)|走了|少了|减少了)(?:我)?")
CHECKOUT_AMOUNT = re.compile(
    rf"{CHECKOUT}(?!\s*(?:之后|以后|后|之前|前|完成后))[^。！？?!；;]{{0,28}}?{MONEY_QUESTION}|"
    rf"{MONEY_QUESTION}[^，,。！？?!；;]{{0,8}}?{CHECKOUT}(?!\s*(?:之后|以后|后|之前|前))|"
    rf"(?:给出去|付出去|掏了|掏出去|花出去|花掉了?)[^，,。！？?!；;]{{0,6}}?{MONEY_QUESTION}|"
    rf"{LEDGER_MOVEMENT}[^，,。！？?!；;]{{0,14}}?{MONEY_QUESTION}|"
    rf"{CARD_DEBIT}\s*(?:{MONEY_QUESTION}|多少余额)"
)
REFUND_MONEY = re.compile(r"退款|退了款|返款|退(?:掉|回|还|货)(?:来|去)?(?:的)?(?:那一?笔|这一?笔|一笔)?(?:的)?(?:款|钱)|"
                          r"退的(?:那一?笔|这一?笔)?(?:款|钱)|(?:那笔|这笔|这次)?返还(?:的)?(?:那笔|这笔|支付款|货款|钱|金额)|"
                          r"原路(?:退款|返还)|原(?:银行卡|卡|付款渠道|支付渠道).{0,7}(?:返了|退了|返款|退款)")
REFUND_RECEIPT = re.compile(r"到账|入账|(?:回|返|退)(?:到|至)(?:了)?(?:我(?:的)?)?(?:账[户上]|银行卡|卡[里内中上]|原(?:支付)?账户)|"
                            r"(?:到|进|打进|打入)(?:了)?(?:我(?:的)?)?(?:账[户上]|银行卡|卡[里内中上])|"
                            r"(?:回|返|退)(?:到|至)?原(?:银行卡|卡|付款渠道|支付渠道)|"
                            r"原(?:银行卡|卡|付款渠道|支付渠道).{0,7}(?:返了|退了|返款|退款)|"
                            r"原路(?:返还|返回|退回)|到(?:了没(?:有)?|了吗)")
REFUND_PROGRESS = re.compile(r"进度|状态|办好|处理好|(?:办|处理|走|进行)到哪|完成|退了没|退款了没|返钱了没|多久退到")
REFUND_AMOUNT_REQUEST = re.compile(r"(?:已退|退款|返款|已返还|退回|实际退)(?:了|的)?"
                                   r"(?:(?:金额|额)(?:是)?多少|多少(?:元|钱))")
RETURN_APPLICATION = re.compile(r"退货|退件|退款|退回(?:去|的|了|申请)|寄回|回寄")
CLAIM_REFERENCE = re.compile(r"(?:退货|退款|退回|换货|售后)(?:的)?(?:单子|申请|请求|处理)|"
                             r"(?:申请|请求|售后)(?:单|记录|那张单子)?")
CLAIM_STAGE_REQUEST = re.compile(r"进度|状态|(?:审核|受理|批准|处理|办)(?:到|完|好|了没|了吗|了没有)|"
                                 r"(?:有|是否)(?:已经|被)?(?:受理|审核|批准)|"
                                 r"到(?:了)?(?:第几|哪|到哪|什么)(?:一)?(?:步|关|环节|阶段)|"
                                 r"(?:走|进行|办|处理)到哪|待审核|卡在(?:哪|什么)")
PAST_PURCHASE = re.compile(r"我.{0,8}(?:买的|买时|买成|买过|买了)|(?:当时|当初|之前|上次).{0,12}(?:买|实付|成交)|"
                           r"(?:当时|当初)的?价|我.{0,3}(?:实付|付了|花了)|订单.{0,5}实付")
PERSONAL_ORDER = re.compile(r"(?:我的|我这(?:个|张|批|笔|一笔)?)(?:订单|单|包裹|物流|退款|退件|发票|售后)|这笔(?:订单|单)|这(?:一)?单|这次下单")
PERSONAL_CHARGE = re.compile(r"(?:这|那)笔(?:我|在|当时|交易|消费|实付|款|钱|单|账)|我.{0,8}(?:账[户上]|银行卡|卡[里内中上])")
TRANSACTION = re.compile(r"订单|物流|快递|运单|包裹|退货|退件|退款|换货|补寄|售后|发票|开票|发货|签收|到账|收货|付款|取消")
ORDER_STATUS_REQUEST = re.compile(r"发没发货|寄没寄出|(?:发货|签收|送到|寄出)(?:了没有|了没|了吗|没有)|物流.{0,5}(?:到哪|状态|进度)")
ORDER_SELECTOR = re.compile(
    rf"^(?:(?:我(?:还)?有|我手里(?:有|是)|这个|这个是)?\s*(?:一?[个张笔份条])?\s*"
    rf"(?:订单号|单号|订单)\s*(?:是|为|[:：])?\s*)?{ORDER_REFERENCE.pattern}\s*(?:这(?:笔|张|一)?单)?$",
    re.I,
)
REQUEST_VERB = re.compile(
    r"^(?:(?:另外|另请|顺便|顺带|也|还|那|再|然后|现在|麻烦|请|能否|能不能|我(?:想|要|还想)|帮我|给我)\s*)*"
    r"(?:查(?:一下|一查|看|询)?|核对|核实|确认|告诉我|列出|报(?:一下)?|看(?:一下|看)|解释|说一下)|"
    r"^(?:我(?:现在|这次)?)?(?:还|也)?(?:想|要)(?:知道|了解|问(?:一下|下)?)"
)
CLOSED_SUBJECT = (
    r"(?:(?:退货|退换货|退换|退款|换货|售后|发货|配送|运费|物流|发票|开票|保修|库存|付款|实付|支付|补发)"
    r"(?:的)?(?:规则|政策|条件|规定|说明|流程|那件事|这个问题|这件事|的事|事情|问题|金额|信息|的情况|情况|的部分|部分)?|"
    r"(?:退货|退换|售后|物流|发票|开票|退款)(?:怎么|如何)(?:走|办|处理|退|开|申请)|"
    r"这笔(?:订单|实付)|这(?:笔|个)订单的(?:实付|退款|物流)|(?:刚才|刚刚|前(?:面|一轮))的(?:退款|退货|发货|物流|发票)|"
    rf"(?:订单\s*)?{ORDER_REFERENCE.pattern}\s*(?:的)?\s*(?:实付(?:金额)?|物流(?:状态)?|退款(?:金额|进度)?|发票(?:状态)?))"
)
CLOSED_ACTION = (
    r"(?:(?:我)?(?:已经|都|算是)?(?:记(?:下|住)了|了解了|理解了|清楚了|弄清楚了|明白了|懂了|知道了|讲清楚了|搞清楚了)|"
    r"(?:已经|都)(?:清楚|明确|解释过|说清楚|说完|开好)(?:了)?|"
    r"(?:也)?(?:现在|暂且)?(?:先)?(?:放一放|放一边|略过|跳过|不看了|不问了|不查了|不聊了|不说了|到此为止)|"
    r"(?:先|暂时)?(?:不用|无需|不必|别|不要)(?:再)?(?:答|回答|说|查|问|讲|聊|说明|解释|提)(?:了)?)"
)
CLOSED_MENTION = re.compile(
    rf"(?:既然|关于)?\s*{CLOSED_SUBJECT}\s*{CLOSED_ACTION}|"
    rf"(?:(?:请|先|暂时)?(?:不用|无需|不必|别|不要)(?:再)?|(?:我)?(?:先不|不再|不|不是在))"
    rf"(?:查|问|聊|说|解释|看)\s*{CLOSED_SUBJECT}(?:了)?|"
    rf"(?:我)?(?:已经)?(?:知道|明白|了解|搞清楚|弄清楚|记下)了\s*{CLOSED_SUBJECT}",
    re.I,
)
TURN_BOUNDARY = re.compile(r"(?P<body>[^，,。；;！？?!\r\n]+)(?P<punctuation>[，,。；;！？?!\r\n]*)")
TOPIC_PIVOT = re.compile(r"不过|但是|然而|反正|(?:现在|接下来|接着)我(?:想|要)|"
                         r"(?:我)?现在(?:只)?(?:想|要|问)|(?:话题)?(?:回到|拉回|接回)")
POLICY_NOUN = (
    r"(?:无理由退货|退换货|退换|退货|换货|退款|退钱|补寄|售后|签收|发货|配送|运费|物流|"
    r"发票|开票|保修|质保|延保|维修|库存|付款|实付|支付)"
)
RETIRE_OBJECT = rf"(?:刚才的?|前面的?|上个话题的?|关于)?\s*(?:怎么|如何)?{POLICY_NOUN}(?:的)?(?:规则|政策|细则|那部分|这些|这个|的事|问题|内容|说明)?"
STOP_DISCUSSING = r"(?:我)?(?:就|也|先|暂时)?(?:不再|不想|不打算|不必|不用|不需要|别|不要)(?:继续|再|往下)?(?:聊|谈|解释|说|听|看|提|问|查)(?:下去)?"
RETIRED_TOPIC = re.compile(
    rf"^(?:{RETIRE_OBJECT}\s*{STOP_DISCUSSING}|{STOP_DISCUSSING}\s*{RETIRE_OBJECT}|"
    rf"{RETIRE_OBJECT}\s*(?:先|就|暂时)?(?:打住|跳过|到此为止|不讲了|先略过|算了))"
    rf"(?:了|咯|啦|吧|嘛|哈|呢|啊|就行|好了|算了)*(?:好吗|好么|行吗|可以吗)?$"
)
REPORTED_TOPIC = re.compile(
    rf"^(?:(?:之前|上次|先前|刚才|刚刚)(?:我)?(?:曾|是|好像|只是)?(?:问|聊|说|提)(?:过|了)?\s*"
    rf"{RETIRE_OBJECT}(?:来着|来的|而已|那件事)?|"
    rf"{RETIRE_OBJECT}(?:刚才|之前|上次)?(?:我)?(?:已经|都|算是)?"
    rf"(?:讲明白|明白|了解|理解|讲完|弄清楚|说清楚|解释完)(?:了|咯|啦)|"
    rf"{RETIRE_OBJECT}(?:那|那次|前面)?(?:是)?(?:替|帮|给)(?:朋友|同事|别人|家人|其他人)(?:问|打听)(?:的|了)?)$"
)
RETIRED_REFERENCE = re.compile(r"^(?:我)?(?:这会儿|现在|这次)?(?:先|暂时|就)?(?:不|别|不用|不想)(?:再)?"
                               r"(?:聊|问|说|谈|听)(?:那个|这个|那块|这项|那部分|这一项)(?:了|啦|咯|吧)?$")
REQUEST_END = re.compile(
    r"(?:[吗么呢？?]|请说一下|说给我听|说一下|讲一下|说说|讲讲|告诉我|报给我听|解释一下|有啥|包括哪些|都有哪些|"
    r"(?:还是|仍然|确实|再)?想(?:知道|了解))$"
)
POLICY_STANDALONE = re.compile(
    rf"^(?:请问|关于|店铺|门店|商城|平台|售后)?\s*{POLICY_NOUN}(?:的)?"
    r"(?:规则|规定|政策|细则|条件|期限|流程|说明|时效|多久)?\s*$"
)
POLICY_COMMAND = re.compile(
    rf"^(?:我|麻烦|请|帮我)?(?:还|也|再|还是)?(?:想|要|打算|需要|办理|申请|咨询|改问|换问)\s*{POLICY_NOUN}"
)
QUOTE = re.compile(r"“[^”\r\n]{1,240}”|「[^」\r\n]{1,240}」|『[^』\r\n]{1,240}』|《[^》\r\n]{1,240}》|"
                   r"\x22[^\x22\r\n]{1,240}\x22|‘[^’\r\n]{1,240}’")
REPORT_LINE = re.compile(
    r"[：:]\s*(?P<speech>(?:(?:如果|假如|要是|(?:付款|支付|收货|签收)(?:以|之)?后|购买时|当时)"
    r"[^，,\r\n。！？?!；;]{0,32}[，,]\s*)?"
    r"[^“「『《\x22‘\s，,\r\n。！？?!；;][^，,\r\n。！？?!；;]{1,146})[？?！!]?"
)
REPORT_SOURCE = (r"(?:同事|同学|同桌|室友|邻居|朋友|别人|有人|家人|(?:运营|工作|部门|客户)?群(?:聊|里|中|成员|消息|友)|消息|聊天(?:记录|原文)|对方|他|她|店员|客服|"
                 r"页面|论坛|帖子|商家|公告|直播间)")
REPORT_TRANSFER = r"(?:转来|转发|转述|转给|复制(?:给我)?|粘贴(?:给我)?|截图(?:发给我)?|贴(?:给我|来|过来)?|发来|发给(?:我|你))"
RECORDED_SOURCE = (r"(?:(?:旧|之前的|先前的|过往的|历史)?(?:工单|客户|顾客|聊天|对话|沟通|会话|留言|咨询|网页|消息)"
                   r"(?:沟通|聊天|对话|会话|咨询)?(?:记录|摘录|存档|资料|原话|原文|示例|样例)|"
                   r"(?:店内|店里|门店|商城)?(?:客服|新人|服务|培训|内训|演练|排练|示范|带教)(?:培训|演练|示范)?"
                   r"(?:的)?(?:话术|范本|脚本|手册|记录|例题|教案)(?:范本|示例|模板|片段|口试片段|转录|摘录)?|"
                   r"(?:旧|之前的|先前的|历史|附上的)(?:话|提问|问句|问题|原话|记录)|"
                   r"(?:转贴|转发|复制)的(?:记录|问法|话术|问句|例子)(?:示例|样例)?|(?:问法|话术)(?:示例|样例|例子)|"
                   r"(?:交接|值班|培训|演练)(?:便签|摘录|抄本)|(?:录音|视频|回放|演练)(?:字幕|转录|逐字稿))")
# A question printed as an example belongs to its source until the buyer adopts it.
MODEL_DOCUMENT = r"(?:(?:参考|对照|展示|示意)(?:图|表)|图注|配图|插图|教程|帖子|说明书)"
DOCUMENT_EXAMPLE = rf"{MODEL_DOCUMENT}(?:(?:上|里|中)(?:面)?)?(?:举的|举了|列的)?(?:例子|例题|示例|样例)"
RECORDED_INTRO = (
    rf"{RECORDED_SOURCE}(?:(?:里|上|中)(?:面)?|(?:附|写|抄|记|载|登|留)(?:有|着|了|的)?|"
    r"(?:原封不动|逐字|照原样)?(?:摘|录|截|抄|转)(?:出|下|录)?(?:了)?(?:一句|一段|一条)|"
    r"(?:是|还有|有|看到|来自|摘自|保留|存档|一句|一段|如下|摘录|提到|原话|问句|旧话|示例)){0,8}"
)
REPORTED_INTRO = re.compile(
    rf"(?:{RECORDED_INTRO}|{DOCUMENT_EXAMPLE}(?:写着|写的是|是)?|问过|问了|说过|提过|听说|转述(?:了|的)?|(?:之前|上次|先前|刚才)(?:我)?问的是|"
    r"(?:邮件|留言|消息|便签)(?:里|中)?(?:抄了?|写了?|引用|保留|记录|复述|还原)(?:了)?"
    r"[^。！？?!；;，,：:]{0,18}(?:问法|原话|那句话|问题)|"
    rf"(?:被|{REPORT_SOURCE})[^。！？?!；;，,]{{0,18}}?(?:{REPORT_TRANSFER}|写(?:着|的是)|提到|"
    rf"问(?:过|了)?|说(?:的是)?)|(?:转来|发来|转发)(?:给我)?|(?:群聊|聊天|转发)(?:里的|的)?原(?:话|句|文))"
    rf"(?:的|了|给我|给你|我的|一句(?:话)?|那句话|这样(?:一句)?|是|是这样){{0,4}}[：:\s]*$"
)
REPORTED_AFTER = re.compile(
    rf"^[，,。\s]*(?:(?:只是?|这是|那是|是)?{REPORT_SOURCE}[^。！？?!；;，,]{{0,14}}?"
    rf"(?:{REPORT_TRANSFER}|发给|贴给|说过|原句|原话)[^。！？?!；;，,]{{0,24}}|"
    r"(?:我把)?(?:群聊|群里|聊天里|消息里的)(?:原句|原话|例句)[^。！？?!；;，,]{0,24}|"
    r"(?:这(?:里|句(?:话)?|段(?:话)?)?(?:只|仅)?是|这(?:里|句(?:话)?|段(?:话)?)?(?:只|仅)|仅|只)"
    r"(?:给(?:你|您))?(?:(?:拿|用)来)?(?:充当|做|作|供|说明|交代)?(?:参考|看看|背景|前情|前因|例子|举例))"
)
QUOTE_BACKGROUND = re.compile(
    rf"^[，,。；;\s]*(?:(?:上面|前面|引用的|贴的|引的)?这(?:整)?(?:个|段(?:话)?|句(?:话)?|条|部分|一段)?"
    r"(?:话|内容|记录|问句|提问|例子|示例)?\s*)?(?:(?:我|我们)(?:现在|这次|这会儿)?\s*)?(?:"
    rf"(?:仅|只)?(?:是|来自|属于|贴自|摘自)(?:一(?:个|条|段)|旧的)?(?:{RECORDED_SOURCE}|前情|背景|(?:问法)?示例|(?:举的)?例子)|"
    r"(?:只|仅)(?:是)?(?:供|用于|用来|作|做|给)?(?:了解|交代|说明|参考|补充|还原|复述|展示|演示)"
    r"(?:这件事的)?(?:来龙去脉|沟通过程|情况|发生过的事|上下文|来历|背景|经过|前情)?|"
    r"(?:只|仅)(?:是)?(?:看(?:看)?|了解|交代|说明|补充)(?:它的|这句(?:的)?)?(?:来源|来路|出处|由来|原来的语境)|"
    r"(?:只|仅)?(?:留|用|贴|录|转)(?:作|当作)(?:备课|培训|演练|复盘|对照|带教)(?:素材|资料|例子|背景)?(?:而已)?|"
    r"(?:是)?(?:我)?(?:拿来|贴来|转来|截来|引用来)(?:当|做|作)(?:问法|话术|沟通)?"
    r"(?:示例|样例|例子|背景|参考)(?:的)?|"
    r"(?:先|暂时)?(?:不用|不必|无需|不要|别)(?:再)?(?:回复|回答|答|处理)(?:它|这句(?:话)?|这条|这个(?:问题)?|了)?|"
    r"(?:先|暂时|就|已经)?(?:撤回|撤销|收回|取消|划掉|删掉|不再追问|放一放|放着|搁一边)"
    r"(?:它|这句(?:话)?|刚才那句|这个问题|了)?"
    r")(?=[，,。；;！？?!]|不过|但是|但|可我|\s*$)"
)
QUOTED_ITEM = r"(?:这|那|刚才那)(?:一)?(?:句(?:话)?|条|项|问|道题|个问题|件事)"
STANCE_END = r"(?=[，,。；;！？?!]|$)"
REOPEN_COMMITMENT = re.compile(
    rf"^[，,。；;\s]*{QUOTED_ITEM}(?:我)?(?:现在|本次|这回|这次)?(?:也|仍|还)?"
    rf"(?:算(?:作|是)?我(?:现在|这次)?的(?:问题|提问)|(?:请|麻烦)(?:你|您)?(?:现在|这次)?(?:回答|答一下|核实)){STANCE_END}"
)
REOPEN_QUOTE = re.compile(
    r"^[，,。；;\s]*(?:(?:这(?:个(?:问题)?|句(?:话)?|道题|一问)?(?:也|也正|正|就)?是|也是|就是|正是|也正是)"
    r"(?:我)?(?:现在|这次|这回|还)?(?:想|要)(?:问|知道|确认|核实)|"
    r"(?:我)?(?:现在|这次|这回|还是|也|还)(?:也|还|仍|正)?(?:确实|的确)?(?:想|要)(?:问|知道|确认|核实)"
    r"(?:这个(?:问题)?|这件事|这句(?:话)?(?:的答案)?|同一个问题)|"
    r"请(?:你|您)?(?:帮我)?(?:回答|解释|确认)(?:这句(?:话)?|这道题|刚才那句|这个问题)|"
    r"(?:现在|这次|这回)?(?:这个(?:问题)?|这(?:一)?句(?:话)?|这道题|这件事)(?:现在|这次)?我(?:现在|这次|原先|起初|本来)?"
    r"(?:也|仍|还)?(?:想|要)(?:请(?:你|您))?(?:问|回答|解释|确认|知道|了解|核对|核实))(?:的)?"
)
REOPEN_ORDER_QUOTE = re.compile(
    r"^[，,。；;\s]*(?:我)?(?:现在|这次|还是)?(?:也|还|仍)(?:想|要)(?:问|知道|查(?:询)?|核对|核实)"
    r"这(?:一)?(?:笔|张|个)(?:订单|单|交易)(?=[，,。；;！？?!]|\s*$)"
)
STANCE_PIVOT = re.compile(
    r"^[，,。；;\s]*(?:不过|但是|但|可我(?=现在)|(?:后来|回头|转念)(?:再|一)?想(?:了想)?[，,]?)\s*"
)
PAST_INTENTION = re.compile(
    rf"^[，,。；;\s]*(?:我)?(?:刚才|刚刚|本来|起初|先前|原先|前(?:一|几|\d+)分钟)"
    rf"(?:还|也|原本)?(?:准备|想|打算)(?:(?:照着|跟着|照样)(?:问|查)|"
    rf"(?:划掉|撤回|取消|略过|不问){QUOTED_ITEM})(?:了)?{STANCE_END}"
)
LATER_WITHDRAWAL = re.compile(
    r"^[，,。；;\s]*(?:我)?(?:后来|刚刚|现在|最后|这回|这次)?(?:又|改|还是)?(?:决定|想|打算)?"
    r"(?:先|暂时|就)?(?:不再|不|不要|不用|不必|别)(?:再)?(?:问|追问|回答|答|核对|解释)"
    r"(?:这句(?:话)?|这道题|这一问|刚才那句|那个问题|这个问题|它)(?:了)?(?=[，,。；;！？?!]|\s*$)"
)
WITHDRAW_COMMITMENT = re.compile(
    rf"^[，,。；;\s]*(?:我)?(?:现在|最后|这次|先)?(?:还是|就|先|暂时)?"
    rf"(?:划掉|撤回|取消|略过|跳过){QUOTED_ITEM}(?:了)?{STANCE_END}"
)
ENDORSEMENT_TAIL = re.compile(r"^[，,。；;\s]*请(?:帮我)?(?:回答|答|解释|确认)(?:一下)?(?=[，,。；;！？?!]|\s*$)")
CURRENT_INTRO = re.compile(r"(?:(?:现在|这次|接下来|本次)我(?:只|仅)?(?:想|要)(?:问|查)|"
                            r"(?:请)?(?:只|仅)(?:回答|答|看|处理)我(?:自己)?的(?:问题|提问))[：:]\s*")
REPORTED_MODIFIER = re.compile(rf"(?:上次|刚才|先前|之前)(?:我)?(?:曾|已经)?(?:问|说|聊|提)(?:过|了)?\s*"
                               rf"{RETIRE_OBJECT}的(?=那个|那件|那款|那只|那台|那把|这件|这款)")
REPORTED_FRAME = re.compile(
    r"^(?:我)?(?:上次|刚才|先前|之前)?(?:我)?(?:曾经|只是)?(?:问过|问了|说过|提过|听说|转述|问的是)\s*"
    r"(?:只是(?:给(?:你|您))?(?:对照|举例|参考)|是(?:怕|为了避免)(?:弄混|混淆)|原话是这样|来着)?$"
)
POLICY_FOLLOWUP = re.compile(
    r"^(?:(?:还|尚|已经|目前|我)?(?:没有|没|未|不|已经)?(?:拆封|开封|拆过)(?:了|过)?|"
    r"(?:昨天|前天|今天|\d+\s*[天日]前|[一二三四五六七八九十]+[天日]前)(?:刚)?(?:签收|收货)(?:了)?|"
    r"(?:是否)?质量问题(?:已|尚未|未)核实)(?:$|[，,。；;])"
)


@dataclass(frozen=True)
class TurnSpan:
    start: int
    end: int
    kind: str


def _span_kind(body, punctuation):
    value = normalize("NFKC", body.strip())
    if (not value or RETIRED_TOPIC.fullmatch(value)
            or re.search(r"(?:我|这项|这个|那项)(?:先|暂时|也|就)?(?:不查了|不问了|不看了|撤回|撤掉)$", value)):
        return "inactive"
    if MEASUREMENT_PREMISE.fullmatch(value):
        return "premise"
    if not re.search(r"[？?]", punctuation) and any(
            pattern.fullmatch(value) for pattern in (CLOSED_MENTION, REPORTED_TOPIC, REPORTED_FRAME)):
        return "inactive"
    if (STRONG_QUESTION.search(value) or REQUEST_VERB.search(value) or REQUEST_END.search(value)
            or POLICY_COMMAND.search(value) or re.search(r"[？?]", punctuation)):
        return "request"
    return "premise"


def _reported_stance(tail, includes_order):
    """Read the buyer's consecutive comments on this quotation."""
    cursor = 0
    adopted = None
    while cursor < len(tail):
        pivot = STANCE_PIVOT.match(tail[cursor:])
        start = cursor + (pivot.end() if pivot else 0)
        comment = tail[start:]
        endorsement = (REOPEN_QUOTE.match(comment) or REOPEN_COMMITMENT.match(comment)
                       or (includes_order and REOPEN_ORDER_QUOTE.match(comment)))
        if adopted and not endorsement:
            endorsement = ENDORSEMENT_TAIL.match(comment)
        if endorsement:
            adopted = True
            cursor = start + endorsement.end()
            continue
        previous_intention = PAST_INTENTION.match(comment)
        if previous_intention:
            cursor = start + previous_intention.end()
            continue
        background = (LATER_WITHDRAWAL.match(comment) or WITHDRAW_COMMITMENT.match(comment)
                      or QUOTE_BACKGROUND.match(comment) or REPORTED_AFTER.match(comment))
        if not background or STRONG_QUESTION.search(background[0]):
            break
        adopted = False
        cursor = start + background.end()
    return adopted, cursor


def _mask_reported_readings(masked, start, speech):
    # Adopting a reported request leaves its stated measurements with the original speaker.
    from spec_operands import measurement_locations

    statements = [
        (clause.start("body"), clause.end("body"))
        for clause in TURN_BOUNDARY.finditer(speech)
        if _span_kind(clause["body"], clause["punctuation"]) == "premise"
        and not re.match(r"^\s*(?:如果|假如|假设|假定|要是|倘若|设想|只要)", clause["body"])
    ]
    for located in measurement_locations(speech):
        if located.observed or any(left <= located.start < right for left, right in statements):
            left, right = start + located.start, start + located.end
            masked[left:right] = " " * (right - left)


def _hide_reported_quotes(text):
    masked = list(text)
    for match in QUOTE.finditer(text):
        start, end = match.span()
        # A reported measurement is evidence context. Only mask quoted requests here.
        quoted = match[0][1:-1].strip()
        if not (STRONG_QUESTION.search(quoted) or REQUEST_VERB.search(quoted) or REQUEST_END.search(quoted)):
            continue
        window = max(0, start - 56)
        before = REPORTED_INTRO.search(text[window:start])
        adopted, stance_end = _reported_stance(text[end:], bool(ORDER_REFERENCE.search(quoted)))
        withdrawn = re.match(r"^[ ，,]*(?:这(?:一)?(?:项|问|句|个问题))?(?:也|先|暂时)?(?:撤掉|撤回|取消|不问了|不查了)", text[end:])
        if withdrawn:
            adopted, stance_end = False, withdrawn.end()
        if not before and adopted is None:
            continue
        if before:
            start = window + before.start()
        if adopted:
            quoted_start = match.start() + 1
            masked[start:quoted_start] = " " * (quoted_start - start)
            masked[end - 1:end + stance_end] = " " * (stance_end + 1)
            if before:
                _mask_reported_readings(masked, quoted_start, match[0][1:-1])
            continue
        end += stance_end
        masked[start:end] = " " * (end - start)
    for match in REPORT_LINE.finditer(text):
        end = match.end()
        # Skip colons already masked as part of a quote or its introduction.
        if masked[match.start()] == " ":
            continue
        speech = match["speech"].strip()
        if not (STRONG_QUESTION.search(speech) or REQUEST_VERB.search(speech) or REQUEST_END.search(speech)):
            continue
        window = max(0, match.start() - 56)
        frame = REPORTED_INTRO.search(text[window:match.start() + 1])
        if frame:
            start = window + frame.start()
            adopted, stance_end = _reported_stance(text[end:], bool(ORDER_REFERENCE.search(speech)))
            if adopted:
                speech_start = match.start("speech")
                masked[start:speech_start] = " " * (speech_start - start)
                masked[end:end + stance_end] = " " * stance_end
                _mask_reported_readings(masked, speech_start, match["speech"])
            else:
                end += stance_end
                masked[start:end] = " " * (end - start)
    return "".join(masked)


def _hide_reported_policy(text):
    return REPORTED_MODIFIER.sub(lambda match: " " * len(match[0]), _hide_reported_quotes(text))


def turn_spans(text):
    """Locate requests, reported/retired topics, and premises in source order."""
    previous_inactive = False
    for match in TURN_BOUNDARY.finditer(_hide_reported_policy(text)):
        body, punctuation = match["body"], match["punctuation"]
        start = match.start()
        for pivot in TOPIC_PIVOT.finditer(body):
            if _span_kind(body[:pivot.start()], "") == "inactive":
                skip = pivot.end() if pivot[0] in {"不过", "但是", "然而", "反正"} else pivot.start()
                yield TurnSpan(start, start + skip, "inactive")
                previous_inactive = True
                start += skip
                body = body[skip:]
                break
        kind = _span_kind(body, punctuation)
        if previous_inactive and RETIRED_REFERENCE.fullmatch(body.strip()):
            kind = "inactive"
        yield TurnSpan(start, match.end(), kind)
        previous_inactive = kind == "inactive"


def active_customer_text(text):
    visible = _hide_reported_quotes(text)
    spans = list(turn_spans(visible))
    if visible == text and all(span.kind != "inactive" for span in spans):
        return CURRENT_INTRO.sub("", text)
    current = "".join(visible[span.start:span.end] for span in spans if span.kind != "inactive").strip(" ，,。；;")
    return CURRENT_INTRO.sub("", current)


MODEL_IDENTIFIER = r"型号|货号|款号|品号|序列号|铭牌|贴纸|标签"
MODEL_UNCERTAINTY = (
    r"(?:还|尚|暂时|仍)?(?:没(?:有)?(?:核对|核实|核验|确认|记录|拍到|注意|找到|查到|看(?:过|清)?)|"
    r"未(?:核对|核实|核验|确认|查到)|不(?:太)?清楚|不确定|不记得|不知道|(?:查|看)不(?:清|到)|找不(?:到|着)|"
    r"(?:看|辨|辨认)不出(?:来)?|辨认不了)|"
    r"(?:磨(?:掉|花|损)|丢了|剪掉|掉了|模糊)"
)
UNKNOWN_MODEL_IDENTITY = re.compile(
    rf"(?:{MODEL_IDENTIFIER}).{{0,12}}(?:{MODEL_UNCERTAINTY})|"
    rf"(?:{MODEL_UNCERTAINTY}).{{0,12}}(?:{MODEL_IDENTIFIER})|"
    r"(?:分不清|不(?:太)?(?:确定|清楚|知道)|没(?:有)?确认).{0,14}(?:哪(?:一)?款|哪(?:一)?个型号|究竟是哪)|"
    r"(?:哪(?:一)?款|哪个型号).{0,8}(?:分不清|尚未确认|还不确定)|"
    r"(?:这|那)?(?:两款|两个版本|几个型号|两种型号)(?:我|也|都|还|也还|暂时)*(?:没(?:有)?|尚未|未)(?:确认|核实|核对)|"
    r"(?:型号|编号|型号的)?(?:尾码|尾号|尾部|后缀).{0,6}(?:没看清|看不清|没确认|不确定)"
)
OWN_ITEM = re.compile(
    r"^我(?:的(?!(?:朋友|家人|同事|同学))|自己|手上|手边|用的|买的|这|那|旧|新|上次那)|"
    r"我(?:只|还|也|这次)?(?:想|要|想查|要查|问|核对)[^我]{0,12}(?:我(?:的|自己|这|那|手上|手边))"
)
MODEL_OWNER = re.compile(r"朋友|家人|同事|同学|网友|对方|别人")
OTHER_ITEM = re.compile(
    r"(?:我(?:的)?(?:朋友|家人|同事|同学)|别人的?|网友|朋友|家人|同事|同学|对方|人家)|"
    r"(?:仅|只)(?:当(?:作|做)?|作(?:为)?|拿来)[^，,。]{0,8}(?:对照|参照)|"
    rf"(?:{MODEL_DOCUMENT}|示例|样例|例子|参考(?:表|产品|型号|资料)?|展品|演示|视频|讲解页|资料里的|网页上|网店里|店家)"
)
MODEL_ASSIGNMENT = re.compile(
    r"确认(?:过|了)?|确定|核实|查到|查明|对上|写着|(?:现在|眼下).{0,8}(?:是|选|买|用)|"
    r"(?:打算|准备|想|要)(?:选|买|下单)|(?:是|为)(?!不是|否|什么)\s*[a-z0-9\u4e00-\u9fff]"
)
MODEL_GUESS = re.compile(r"可能(?:是|为)|应该是|看着像|会不会是|看起来像|好像是|像是|不敢确定|说不准|猜是|是不是|是否是")
MODEL_LOOKUP = re.compile(r"^(?:请|先|再|另|仅|只|就|这里|这次|我){0,4}(?:看|查|核对|回答|问|对比|比较)")
MODEL_COMPARISON = re.compile(r"比较|对比")
MODEL_HYPOTHESIS = re.compile(r"(?:假设|假如|假定|如果|要是)(?:这.{0,3})?(?:换成|改成|用的是|是)")
OWN_LOOKUP = re.compile(r"(?:查|问|核对)我(?:自己|手上|手边|的|这)")
MODEL_CLAUSE_JOIN = re.compile(r"然而|不过|但是|而|但")
OLD_ITEM = re.compile(r"(?:我(?:的)?旧|上一(?:块|台|件|款|只)|上次那|原来那|先前那)")
MODEL_REQUEST_CLOSED = re.compile(r"不用(?:再)?[查答问]|不(?:查|问)了|无需(?:再)?[查答问]|先放一放|问过就算了")
UNCONFIRMED_SELECTION = re.compile(r"(?:也有可能|只是猜的|只是猜测|也说不准|(?:先|暂时|已经)?作废|先撤回)\s*$")


def model_identity_request(text, has_model):
    """Return the inquiry for its bound subject, or None if its model is unconfirmed."""
    if not (UNKNOWN_MODEL_IDENTITY.search(text) or OTHER_ITEM.search(text) or MODEL_GUESS.search(text)
            or MODEL_COMPARISON.search(text) or MODEL_HYPOTHESIS.search(text)
            or any(UNCONFIRMED_SELECTION.search(m["body"]) for m in TURN_BOUNDARY.finditer(text))):
        return text
    # A source and an item may be joined without punctuation. Split only
    # where both sides identify a model, keeping ordinary field qualifiers.
    def separate_claims(match):
        body = match["body"]
        for join in MODEL_CLAUSE_JOIN.finditer(body):
            first, second = body[:join.start()], body[join.end():]
            if has_model(first) and has_model(second) and (OTHER_ITEM.search(first) or OTHER_ITEM.search(second)):
                return first + "，" + second + match["punctuation"]
        return match[0]

    if MODEL_CLAUSE_JOIN.search(text):
        text = TURN_BOUNDARY.sub(separate_claims, text)
    unresolved = False
    resolved = False
    identity_background = []
    actual_background = []
    reference_background = []
    other_models = {}
    chosen_reference = None
    bound_reference = False
    for match in TURN_BOUNDARY.finditer(text):
        clause = match["body"].strip()
        own = OWN_ITEM.search(clause)
        other = OTHER_ITEM.search(clause)
        other_only = other and not own
        if uncertainty := UNKNOWN_MODEL_IDENTITY.search(match["body"]):
            if not other_only and not OLD_ITEM.search(clause):
                unresolved = True
            identity_background.append((match.start() + uncertainty.start(), match.start() + uncertainty.end()))
            continue
        identified = has_model(clause)
        if identified and UNCONFIRMED_SELECTION.search(clause) and not other_only:
            unresolved = True
            reference_background.append(match.span())
            continue
        actual = identified and not other_only and (own or MODEL_ASSIGNMENT.search(clause)) and (
            not other or own and own.start() < other.start())
        explicit_request = (STRONG_QUESTION.search(clause) or REQUEST_VERB.search(clause)
                            or re.search(r"[？?]", match["punctuation"]))
        guess = MODEL_GUESS.search(clause)
        lookup = MODEL_LOOKUP.search(clause)
        comparison = MODEL_COMPARISON.search(clause)
        if identified and resolved and MODEL_HYPOTHESIS.match(clause):
            following = TURN_BOUNDARY.match(text, match.end())
            if following and (OWN_ITEM.search(following["body"].strip()) or OWN_LOOKUP.search(following["body"])):
                reference_background.append(match.span())
                continue
        if identified and not other_only and guess and has_model(clause[guess.end():]):
            unresolved = True
            reference_background.append(match.span())
        elif actual and (MODEL_ASSIGNMENT.search(clause) or explicit_request):
            unresolved = False
            resolved = True
            bound_reference = False
            chosen_reference = None
            if not explicit_request and not lookup:
                actual_background.append(match.span())
        elif identified and (explicit_request or lookup) and not own:
            unresolved = False
            resolved = True
            if comparison:
                operands = re.split(r"与|和|跟|、", clause[comparison.end():], maxsplit=1)
                bound_reference = len(operands) == 2 and all(has_model(operand) for operand in operands)
            else:
                bound_reference = other_only or bool(lookup)
            chosen_reference = None
        elif identified and other_only and not explicit_request:
            reference_background.append(match.span())
            owner = MODEL_OWNER.search(clause)
            if owner:
                other_models.setdefault(owner[0], []).append(None if guess else match.span())
        elif other_only and reference_background and lookup:
            owner = MODEL_OWNER.search(clause)
            candidates = other_models.get(owner[0], []) if owner else reference_background
            if len(candidates) != 1 or candidates[0] is None:
                return None
            unresolved = False
            resolved = True
            bound_reference = True
            chosen_reference = candidates[0]
        elif comparison and actual_background and len(reference_background) == 1 and re.search(r"这两|两者|二者", clause):
            chosen_reference = reference_background[0]
        elif own and explicit_request and reference_background and not resolved:
            unresolved = True
    if unresolved:
        return None
    if not resolved:
        return text
    background = identity_background + [span for span in reference_background if span != chosen_reference]
    if bound_reference:
        background += actual_background
    for start, end in sorted(background, reverse=True):
        text = text[:start] + text[end:]
    return text.strip()


def confirmed_model_request(previous, selector, has_model):
    """Rebind one unresolved buyer inquiry to an exact selector supplied by its caller."""
    if (not previous or len(previous) > 650 or WITHDRAW_REQUEST.search(previous)
            or MODEL_REQUEST_CLOSED.search(previous)):
        return None
    original = active_customer_text(previous)
    if (not original or not has_model(original) or private_order_topic(original)
            or model_identity_request(original, has_model) is not None):
        return None
    return model_identity_request(f"{original}。我已确认的型号是{selector}。", has_model)


def current_policy_topics(text, expressions):
    """A policy answer needs a current request bearing that topic."""
    result = set()
    masked = _hide_reported_policy(text)
    for span in turn_spans(text):
        if span.kind == "inactive":
            continue
        fragment = masked[span.start:span.end].strip(" ，,。；;！？?!")
        if span.kind == "request" or POLICY_STANDALONE.fullmatch(fragment):
            result.update(key for key, pattern in expressions.items() if re.search(pattern, fragment, re.I))
    return result


def refund_enquiry(text):
    return bool(REFUND_AMOUNT_REQUEST.search(text) or REFUND_MONEY.search(text)
                and (REFUND_RECEIPT.search(text) or REFUND_PROGRESS.search(text)))


def claim_status_enquiry(text):
    """A return receipt or parcel mention alone is not a request for claim status."""
    return bool(CLAIM_REFERENCE.search(text) and CLAIM_STAGE_REQUEST.search(text)
                and (RETURN_APPLICATION.search(text) or re.search(r"售后|换货", text)))


_REPLACEMENT = re.compile(
    r"补(?:发|寄|送)|(?:给我|帮我|麻烦|能否|可以|能不能|能)[^，,。?!？！]{0,6}(?:重寄|重新寄|补(?:一|两|几|个|件|颗|只|根))|"
    r"(?:登记|申请|报备|上报|处理|提交|开单|查|查下|查询)[^，,。?!？！]{0,12}(?:缺件|漏发|少发|少件)|"
    r"(?:缺件|漏发|少发|少件)[^，,。?!？！]{0,14}(?:登记|申请|报备|处理|提交|工单|记录|进度)")
_DELIVERY_EVENT = r"(?:收(?:到|货)|到货|开箱|拆(?:箱|包)|寄(?:来|到)|寄给我|发给我|送到)"
_PACKAGE = r"(?:包裹|快递|箱子|盒子|袋子|[箱盒袋][内里])"
_RECEIPT = re.compile(
    rf"实收|(?:实际|已(?:经)?|刚刚?|这次|我(?:们)?){_DELIVERY_EVENT}|"
    rf"(?:我(?:的|手上(?:的)?|手里(?:的)?|这[一个只件]?|那[一个只件]?)?|这[一份个件批]?){_PACKAGE}"
    rf"|{_DELIVERY_EVENT}(?:后|的|时|那|这|一|个|件|套|份|包|箱|盒|袋){{1,6}}{_PACKAGE}?"
    r"|(?:我(?:的)?这(?:一)?(?:件|份|盒|包|箱|单|套)|实物|包裹|箱里|盒里|袋里)(?:里|内|里面)?实际"
    r"|(?:我|自己|实际)(?:实际|总共|到底|一共|最后|这次){0,4}(?:拿到|收到)|"
    r"(?:我|自己)(?:实际|这次|到手)(?:的)?这(?:一)?(?:箱|包|盒|单|份)"
    r"|(?:我(?:们)?|手边|手头|手上|开箱|拆箱|拆包)(?:手边|手上|这次|刚才|只|先|一共|就|才|实际|总共){0,3}"
    r"(?:找[到出]|摸到|数[到出]|清点出|少[了发装]|缺[了件]|漏[装发])")
_RECEIPT_ASK = re.compile(
    r"几[个颗枚只件把根套张支条]|多少|有(?:没有|几)|是(?:否|不是)|"
    r"(?:请|能否|能不能|能|想|帮我|麻烦|可以)(?:先|再)?(?:查|核对|确认|确定)|"
    r"少(?:没少|了没)|漏(?:没漏|了没)|(?:有|带|含|少|漏).{0,16}(?:吗|么)|[?？]")
_PUBLIC_CONTENTS = re.compile(r"说明书|手册|原厂|出厂|清单|图示|装配图|标配|标准配置|官方|包装上|装箱单")
_PRINTED_ASK = re.compile(r"(?:写|标|列|印)(?:的|着|有|了)?(?:到底|是|为|应该|几|多少)|按[^，,。!?！？]{0,10}(?:图|清单)")
_MEASURED_PROPERTY = re.compile(rf"{MEASURE}|承重|压力|续航|电压|几何|(?:几|多少)\s*(?:斤|千克|公斤|克|磅)")


def parts_service_request(text):
    """Recognize the requested transaction, independent of SKU or authorization."""
    if _REPLACEMENT.search(text):
        return "replacement"
    clauses = [s.strip() for s in re.split(r"[，,。;；!?！？]", text) if s.strip()]
    for clause in clauses:
        if _RECEIPT.search(clause) and _RECEIPT_ASK.search(clause) and not _MEASURED_PROPERTY.search(clause):
            if not (_PUBLIC_CONTENTS.search(clause) and _PRINTED_ASK.search(clause)):
                return "receipt"
    return None


def contains_parts_transaction(text):
    return bool(_REPLACEMENT.search(text) or _RECEIPT.search(text))


def private_order_topic(text):
    """Classify demand for transaction facts, independently of current authorization."""
    text = normalize("NFKC", text)
    if service := parts_service_request(text):
        return "after_sales" if service == "replacement" else "order"
    direct = ORDER_REFERENCE.search(text)
    personal = PERSONAL_ORDER.search(text)
    if ((direct or personal or PERSONAL_CHARGE.search(text)) and refund_enquiry(text)
            or (direct or personal or re.search(r"我.{0,10}(?:申请|售后)|那(?:份|张|笔)(?:售后)?申请", text))
            and claim_status_enquiry(text)):
        return "after_sales"
    if CHECKOUT_AMOUNT.search(text) and (direct or personal or PAST_PURCHASE.search(text) or PERSONAL_CHARGE.search(text)):
        return "payment"
    if PAYMENT.search(text) and (direct or PAST_PURCHASE.search(text) or "实付" in text):
        return "payment"
    if direct and (TRANSACTION.search(text) or REQUEST_VERB.search(text) or ORDER_REFERENCE.fullmatch(text.strip())):
        return "order"
    if personal and TRANSACTION.search(text):
        return "order"
    if ORDER_STATUS_REQUEST.search(text) and (STRONG_QUESTION.search(text) or REQUEST_VERB.search(text)):
        return "order"
    return None


def is_order_selector(text):
    return ORDER_SELECTOR.fullmatch(normalize("NFKC", text.strip())) is not None


# Product ownership is established independently of the availability of a field.
# Only a possessive or a catalogue-style colon may bind an open-ended field.
BOUND_LOOKUP_HEAD = re.compile(
    r"^(?:(?:我(?:现在|这次)?|请|麻烦|能不能|能|可以|帮我|帮忙|分别|想要|想|要)\s*){0,5}"
    r"(?:核对|查询|查看|查|了解|列出|确认)(?:一下|下)?\s*[:：]?\s*"
)
BOUND_LOOKUP_JOIN = re.compile(r"\s*(?:[,、]\s*(?:以及|和|及)?|以及|和|[;\r\n]+)\s*")
BOUND_LOOKUP_ITEM = re.compile(r"(?P<subject>.+?)(?:的|:)\s*(?P<field>[^:]+)$")
BOUND_LOOKUP_PRONOUN = {"它", "其", "这款", "这一款", "这件", "该款"}
BOUND_LOOKUP_MODIFIER = re.compile(r"如果|假如|假设|要是|前提|假定|比较|对比|相比|比起|还是|或者|"
                                   r"是否适用|更合适|划掉|撤回|取消|不问|不要查|别查|[“”「」『』《》\"']")
BOUND_LOOKUP_END = re.compile(r"(?:是什么|是多少|怎么样|有登记吗|有记录吗|呢|吗)?[?。!]*$")


def bound_lookup_items(text, bind_subject, private_object):
    """Bind nominal lists and checklist rows, retaining ownership for an unlisted field."""
    text = normalize("NFKC", text).strip()
    command = BOUND_LOOKUP_HEAD.match(text)
    if not command and not re.search(r"[;\r\n]", text):
        return []
    items_text = text[command.end():] if command else text
    if (BOUND_LOOKUP_MODIFIER.search(items_text) or UNKNOWN_MODEL_IDENTITY.search(text)
            or MODEL_GUESS.search(text) or WITHDRAW_REQUEST.search(text)):
        return []
    items = BOUND_LOOKUP_JOIN.split(items_text)
    if not 2 <= len(items) <= 8:
        return []
    result = []
    previous = None
    for item in items:
        item = BOUND_LOOKUP_END.sub("", item.strip())
        if private_object(item):
            result.append((None, item))
            previous = None
            continue
        if private_order_topic(item):
            return []
        match = BOUND_LOOKUP_ITEM.fullmatch(item)
        if not match:
            return []
        subject, field = match["subject"].strip(), match["field"].strip()
        if not re.fullmatch(r"[\w /-]{2,45}", field):
            return []
        owner = previous if subject in BOUND_LOOKUP_PRONOUN else bind_subject(subject)
        if not owner:
            return []
        result.append((owner, field))
        previous = owner
    return result if any(owner for owner, _ in result) else []


def shared_lookup_objects(text, exact_product_field, explicit_private=lambda text: False):
    """Expand parallel objects of a single read-only verb when every object is bound."""
    request = LOOKUP_LIST.fullmatch(normalize("NFKC", text).strip())
    if not request:
        return []
    objects = LOOKUP_LIST_JOIN.split(request["items"])
    if not 2 <= len(objects) <= 8:
        return []
    clauses = []
    for item in objects:
        if explicit_private(item):
            clauses.append(item)
            continue
        subject, possessive, field = item.partition("的")
        if not possessive or not exact_product_field(subject.strip(), field.strip()):
            return []
        clauses.append(f"{item}是什么？")
    return clauses


def _fragment_ranges(text, separator, start, end):
    for boundary in separator.finditer(text, start, end):
        yield start, boundary.start()
        start = boundary.end()
    yield start, end


def inquiry_partition(text, specific, *, preserve=lambda value: False, selector=lambda value: False,
                      coordinated=None, follows=None, keep_question_marks=False, command=None, raw_ranges=False):
    """Return ordered independent requests, or an empty list if the turn stays intact.

    Keep the sentence boundaries between a question and its premises.
    Callers may identify intermediate premises of the following question.
    """
    units = []
    for start, end in _fragment_ranges(text, HARD_BOUNDARY, 0, len(text)):
        sentence = text[start:end].strip(" ，,、")
        if not sentence:
            continue
        ending = HARD_BOUNDARY.match(text, end)
        asks = ending and any(mark in ending[0] for mark in "？?")
        protected = preserve(sentence)
        fragments = [(start, end)] if protected else _fragment_ranges(text, SOFT_BOUNDARY, start, end)
        if coordinated is not None and not protected:
            expanded = []
            for left, right in fragments:
                fragment = text[left:right]
                beginning = 0
                for join in re.finditer(r"以及|并且|同时也|和|并", fragment):
                    if coordinated(fragment[beginning:join.start()].strip(), fragment[join.end():].strip()):
                        expanded.append((left + beginning, left + join.start()))
                        beginning = join.end()
                expanded.append((left + beginning, right))
            fragments = expanded
        for left, right in fragments:
            fragment = text[left:right].strip(" ，,、：:")
            if not fragment:
                continue
            mark = next((char for char in ending[0] if char in "？?"), "") if (
                keep_question_marks and asks and right == end) else ""
            direct = specific(fragment + mark)
            uncertainty = UNKNOWN_MODEL_IDENTITY.search(fragment)
            question = fragment[uncertainty.end():] if uncertainty else fragment
            # Use punctuation to recover bare fields. Existing positive/negative
            # questions stay with their current intent classifiers.
            marked = asks and right == end and not re.search(r"([\u3400-\u9fff])(?:不|没)\1", question)
            request = bool((direct or STRONG_QUESTION.search(question) or marked or command and command(question))
                           and not REQUEST_ONLY.fullmatch(fragment) and not MEASUREMENT_PREMISE.fullmatch(fragment))
            units.append((fragment, left, right, request, bool(direct), mark))
    requests = [index for index, unit in enumerate(units) if unit[3]]
    if not any(units[index][4] for index in requests) and not (
            len(requests) >= 2 and any(selector(unit[0]) for unit in units if not unit[3])):
        return []
    pending = []
    grouped = []
    for index, (fragment, _, _, request, _, _) in enumerate(units):
        if request:
            grouped.append([*pending, index])
            pending.clear()
        elif (not grouped or selector(fragment) or LEADING_PREMISE.match(fragment)
                or UNKNOWN_MODEL_IDENTITY.search(fragment) and index < requests[-1]
              or follows is not None and index < requests[-1] and (pending or follows(fragment))):
            pending.append(index)
        else:
            # A trailing qualifier belongs to the prior request unless it sets up another one.
            grouped[-1].append(index)
    if pending and grouped:
        if any(selector(units[index][0]) for index in pending):
            grouped.append(pending)
        else:
            grouped[-1].extend(pending)
    if not 2 <= len(grouped) <= 8:
        return []
    if raw_ranges:
        if any(group != list(range(group[0], group[-1] + 1)) for group in grouped):
            return []
        return [(units[group[0]][1], units[group[-1]][2]) for group in grouped]
    result = []
    for group in grouped:
        pieces = []
        for previous, index in zip([None, *group], group):
            fragment, left, _, _, _, mark = units[index]
            if previous is not None:
                boundary = text[units[previous][2]:left] if previous + 1 == index else ""
                if not units[previous][5]:
                    pieces.append("。" if HARD_BOUNDARY.search(boundary) else "，")
            pieces.append(fragment + mark)
        result.append("".join(pieces))
    return result

