"""Read-only navigation after the caller has authorized an order and selected one line."""

import re
from unicodedata import normalize

from service_intent_model import propose


def pattern(expr):
    return re.compile(expr, re.IGNORECASE)


OTHER_BUYER_ORDER = pattern(
    r"(?:他(?:们)?|她(?:们)?|他人|别人|同事|同学|同桌|室友|舍友|朋友|闺蜜|邻居|亲戚|家里人|家人|家属|"
    r"男朋友|女朋友|对象|伴侣|爱人|老婆|老公|我妈|我爸|妈妈|爸爸|爸妈|爷爷|奶奶|哥哥|姐姐|弟弟|妹妹|"
    r"客户|另一位顾客|其他买家|其他人)\s*"
    r"(?:(?:自己|本人)?(?:购买|买|下单|下|订|拍)(?:了|过)?的|的|名下(?:的)?|账[号户]里的)?\s*"
    r"(?:[这那某]\s*)?(?:一?\s*[笔张个份]\s*)?"
    r"(?:订单|单子|(?:售后|退货|换货|退款|补发|维修)单|(?<=[的下这那某笔张])单(?![独位纯]))"
)

# A merchant record cannot answer a question about another owner, an unplaced
# order, a general policy, or a request to change state.
OUTSIDE = pattern(
    OTHER_BUYER_ORDER.pattern +
    r"|还没(?:有)?(?:买|下单|拍下)|(?:购买|下单|买|拍)之?前|(?:如果|假如|要是|准备|打算).{0,4}(?:买|下单)|"
    r"(?:别人|同事|朋友|家人|另一位顾客|其他人|他人)(?:的|那笔|买的|下的).{0,8}(?:单|件|货|包裹|申请)|"
    r"(?:他|她|他们|她们|同学|同事|朋友|室友|家人|其他人|其他买家|他人|别人)"
    r"(?:(?:选(?:中)?|挑(?:中)?|买|拍|订|下单|下|提交|申请)(?:了|好)?的|的|那|这)(?:那|这|某)?(?:一?[笔张个条件行]|订单|商品|包裹|售后单)|"
    r"(?:另[一外]个?|其他|别的|隔壁)(?:一笔|一张|一个|一条|那笔|那条)?(?:订单|商品行|顾客|店铺|平台)|"
    r"整(?:笔|张)?(?:订单|单)|每(?:条|一条)商品行|(?:全部|所有|每件|其他|别的)(?:的)?(?:订单|商品|订单行|商品行)|这两单|两个订单|"
    r"(?:一般|通常|所有商品|全店|全平台|通用).{0,10}(?:规则|政策|规定|支持)|(?:通用|公开|平台)(?:退换货?|售后)政策|"
    r"不(?:用|必|要|想|再)?(?:查询|核对|查|看|问|管).{0,5}(?:退|换|申请|物流|包裹|进度|资格|款|账)|"
    r"(?:帮我|替我|给我|请你?|麻烦|直接|马上|现在就)(?:立即|直接|马上|代我|把.{0,12})?"
    r"(?:提交|新建|创建|发起|撤销|撤回|取消|办理|修改|改成|登记|退款给|打款|打钱|批准|拒绝|关闭)|"
    r"(?:帮我|替我|给我|马上|立即|现在就)(?:退(?:货|款|钱|掉)|换货)(?:吧|了|[!！。]|$)|"
    r"(?:现在就|马上|立即|立刻|直接|替我|帮我)(?:给我|把钱|将货款)?(?:退(?:款|钱|到|给|回到)|发起|新建|建单|交单|打回)|"
    r"(?:帮我|替我|麻烦|请)(?:把|将).{0,22}(?:交上去|递上去|提交|撤掉|关掉|撤了|退到|换成)|"
    r"(?:把|将).{0,16}(?:订单|申请|工单|售后单).{0,3}(?:取消|关闭|撤了|撤掉|提交|交上去)|"
    r"撤销|撤回|变更|改(?:绑|派|地址)|(?:确认|执行|同意)(?:提交|付款|打款|退款)|"
    r"验证码|密码|发票|会员资格|入职|加盟|开户|转账|贷款|报销|押金|医保|税款|退税|"
    r"售前|购物车|尺码表|库存|现货|参数|配料|成分|保质期|保养|运费险|结账页|昵称|手机号|"
    r"附近|营业时间|几点(?:开门|关门|营业)|(?:银行|现实|真实|外部).{0,5}(?:盖章|出具|拉取|登录|接口)|"
    r"(?:编写|翻译|定义|解释|造句|含义|译成|改写|拼音|英文|英语|模板|例句|字体|文案|教程)|"
    r"电影|小说|故事|剧本|游戏|函数|代码|程序|表格|公式|格式|excel|word|数据库|测试用例|示例|假设|举例|模拟对话|"
    r"话术|客服培训|培训(?:材料|题|练习|手册)|训练(?:材料|题|集|语料|样例)|语料|练习题|扮演|对话练习|"
    r"怎么(?:设置|关掉|更改)|(?:通知|提示)(?:音|设置)|"
    r"运费(?:是?多少|由谁|谁出|谁付|怎么算)|(?:一[共般]|通常).{0,6}几天(?:能)?到"
)

MULTIPLE = pattern(
    r"顺便|与此同时|同时|另外|以及|并且|一并|分别|各自|两笔事|除此|再帮我|[,，;；]\s*还有(?:我|这|那|他|钱|申请|包裹|退款|退回|今天|昨天|上次)|还(?:想|要|得|得再)(?:查|看|问|核对)|"
    r"(?:还有|再)(?:问|查|看)(?:下|一下|一件事)?|都(?:查|想问)|也(?:帮我|想查|想问)|"
    r"(?:另一|另一个|上[一笔张个]?单|上次的订单|前一单|别单)"
)
ASK = pattern(
    r"吗|么|呢|不[?？]?$|没(?:有)?[?？]?$|多少|几[天件笔步时点号块元]|谁|哪|何|怎么|咋|"
    r"有没|能否|是否|可否|能不能|可不可以|能.{0,4}不能|给不给|行不行|"
    r"查(?:询|找|看|一下|一查|下)|(?:帮|给|替)我查|看下|看一下|看看|想看|想问|想知道|核对|核实|对一下|求问|给我.{0,4}(?:号|明细|记录)|"
    r"是不是|多久|多长|何时|什么时候|啥时候|[?？]"
)
CLAUSES = pattern(r"[，,。;；!！?？\n]+")

RETURN = pattern(
    r"退货|换货|退换|售后|退掉|换新|换[大小]?(?:一)?[码号]|换(?:成|个)?[大小]?(?:一)?(?:个)?(?:号|码|尺码|规格|颜色)|无理由|"
    r"退回(?:商品|原件)|退(?:这|那|其中|剩下)|申请(?:退|换)|七天退|退一|退部分|维修申请|保修"
)
AFTER_DELIVERY = pattern(
    r"(拆|开)(?:了|过|掉)?(?:封|箱|包装)|签收|收(?:到|货)|到手|买(?:了|的|过)|下(?:了)?单|"
    r"吊牌|主商品|主品|配件|赠品|试穿|试用|退过|外包装|外盒|购买|自提|到店取|提货|取货|"
    r"[这该本]件|[这该本]一?行|订单行|选中.{0,4}(?:件|行)"
)
ALLOW = pattern(
    r"(?:能(?:不能|否)?|可以|可(?:不可|否|以)?|是否(?:支持|允许)|支持|允许|给不给|让不让|"
    r"来得及|还来得及|有(?:没有|无)资格)(?:再|还|直接|只|单独|继续|重新|部分|申请|办理|提交|发起|走|做|给我|给|将|把.{1,7}){0,4}"
    r"(?:七天|无理由|退(?!役|税|票|房|学|选|订|出|钱到)|换(?:货|新|码|个?颜色|[大小]一?码|[吗么不呢？?]|$)|售后)|"
    r"(?:退|换|售后).{0,10}(?:资格|期限|时限|条件|门槛|窗口|有效期|截止|超期|过期|来得及|还剩几天)|"
    r"(?:能不能|可否|可以|能否|还能|能).{0,5}换(?:成|个|个别的|大|小)?(?:一?个?号|一?码|[^,，。]{0,3}规格|尺码)|"
    r"(?:能否|还能|可以|能不能|是否|给不给).{0,8}(?:受理|接受).{0,6}(?:退|换)|"
    r"(?:退换|退货|换货|售后)(?:期|时效)|(?:还在|过了|超过|错过).{0,8}(?:退换|无理由).{0,5}(?:期|范围|时间)|"
    r"(?:还能|可否|能否|可以|能不能).{0,7}(?:走|提|开)(?:一次|一笔|个|新的)?(?:售后|换货|退货|退换)|"
    r"(?:满足|符合|具备|超过).{0,9}(?:条件|期限|资格)|(?:怎么|如何|在哪|哪里).{0,6}(?:发起|申请|办理)(?:退|换|售后)|"
    r"(?:能|可|允许)(?:再)?申请(?:的)?(?:几|多少|数量)|(?:还剩|最多|能退|可退).{0,5}(?:几|多少)[件个盒双份]|"
    r"(?:资格|条件|期限|可退数量|可申请数量)(?:还有|还剩|如何|怎样|够|满足|是|有|多少|怎么算|[?？]|$)"
)
KIND_CLAIM = pattern(r"售后|(?:退货|换货|退款|退换|退件|补发|赔付|维修)(?:的)?(?:工?单|申请|审批|审核)|质检|验货|退件|换货|退货|退回|寄回|商家|到仓|到库")
REVIEW = pattern(
    r"审核|审批|审完|审过|受理|驳回|判定|批准|拒绝|通过|复核|质检|验货|验收|核准|过审|"
    r"(?:申请|售后单|退货单|换货单|退单).{0,12}(?:进度|状态|结果|卡在|到哪|处理|关闭|结束|等待|排队)|"
    r"(?:进度|状态|结果).{0,8}(?:怎么|更新|出来|[?？]|$)|售后(?:办理)?(?:进度|状态|处理记录)"
)
CLAIM_OBJECT = pattern(r"申请|退单|工单|售后单|退货单|换货单|质检|验货|验收|复核")
MONEY = pattern(r"退款|退货款|退回款|返款|返还|退还|退钱|退(?:回|给我|还|回来|了)?的?钱|退的款|补(?:偿款|款|差价)|赔付款|退回.{0,5}(?:款|卡|余额)|款(?:项)?退|已打款|差价.{0,4}(?:退|返|补)|退了多[少钱]|实退|退现|退[了给过]?我.{0,5}(?:元|块)|退.{0,4}(?:原卡|原路|零钱|余额)|(?:退|返)的.{0,3}(?:那|这)笔")
ACCOUNT = pattern(
    r"到账|到[帐账]|入[帐账]|进[帐账]|记[账帐]|流水|账本|账目|账单|对账|打(?:出|回|款|到)|原路|支付渠道|"
    r"余额|卡[上里]|银行卡|信用卡|储蓄卡|借记卡|原卡|支付凭证|参考号|钱包|零钱|账户|账号|明细|去向|金额|退了多少|"
    r"退(?:回|还|了|过).{0,6}(?:多少|几元|几块)|(?:实际|一共|累计|已经)退|(?:退|返)到哪|"
    r"有(?:没有|几笔|多少)(?:模拟)?(?:退|返)款(?:记录)?|退款(?:记录|几笔)|实退|"
    r"(?:返|退)(?:了|回|还|回来|给我)?(?:几(?:块|元)|多少(?:钱|元|块)?)|(?:账|帐)上.{0,5}(?:退|返)|"
    r"(?:返还|返款|退回).{0,3}(?:记录|数额)|(?:已退|实际退|实退|已返)(?:金额|款额|总额|合计|数额)"
)
POSTING = pattern(r"入账|进账|记账|到账|打款|返款|实退|流水|钱退|到卡|到[账帐]|退到|退了多少")
SHOP = pattern(r"商家|店[家铺]|卖家|售后|退换|退件|客服|这件|这行|该行|本行|商品行|订单|下单|原支付|原路|实付|成交|退了[一二三四五两\d]+件")
CLAIM_FRAME = pattern(r"退换|换货|退货|退款|退件|售后单|售后申请|售后工单|质检|验货|补发申请|仓库.{0,5}(?:签收|检验|验收)|(?:退|换|赔|补|维修|质量问题|检测).{0,5}(?:申请|工单)")
PARCEL = pattern(
    r"包裹|快递|物流|运单|面单|承运|派送|揽收|揽件|取件|驿站|投递|妥投|中转|分包|"
    r"退件|回寄|寄回|派件|退回.{0,3}(?:包|件|货)|(?:补|换|重新)(?:发|寄)(?:的|了|件|货)?|"
    r"签收(?:的)?(?:人|照片|地点|记录|时间|时刻)|物流号|运输中|发货|补货包|补寄件|运到|运输轨迹|寄给我|已寄|寄出来|转运|分拨|"
    r"代收点|发件|收件|快件|送件|配送|送货|寄来的|签收了|运送|在途|快运|途经|货运|派件|揽货|到站|"
    r"(?:订单|那件|这件|新件|原件).{0,8}(?:运输|发出|送到)"
)
TRACK = pattern(
    r"单号|轨迹|运输状态|物流(?:记录|详情|状态|进度|信息|更新)|承运(?:商|人)|哪家(?:物流|快递)|"
    r"签收(?:人|地点|凭证|照片|图)|谁(?:代|签|收)|取件码|(?:到|走到|运到|寄到|发到|送到|停在|卡在|现在在|运到|派到|转到)(?:了)?哪|"
    r"到(?:了)?没|(?:现在|目前)在哪|(?:何时|几(?:号|点)|哪天|多久|什么时候|啥时候).{0,5}(?:到(?:我|达|仓|站|货|家|手|[呢吗么了?？]|$)|派送|发货|寄出|送到|取件|揽件)|"
    r"(?:揽收|派送|签收|妥投|发货|发出|送达|取走|寄出|交寄|出库).{0,6}(?:了吗|了没|没[有?？]|没$)|"
    r"(?:物流|轨迹|派送|揽收|运单).{0,8}(?:没(?:有)?更新|不动|不走|停了|没动)|"
    r"(?:看|查|核对|确认|问).{0,6}(?:包裹|运单|物流|快递)(?:[?？]|$|信息|记录|状态|明细|进度)|"
    r"(?:物流|运单|包裹|快递)(?:的)?(?:位置|到哪|在哪|在哪儿|在哪个站|在哪一站|签给谁)|"
    r"(?:签收|投递|收件|揽收|扫描|转运|中转|分拨|取件|派件|派送|发货|运送|承运)(?:的|具体|实际|记录的)?(?:时间|日期|时刻|网点|地点|信息|记录|节点|公司)|"
    r"(?:什么时候|啥时候|几点|哪天|何时|几号).{0,6}(?:签收|扫描|转运|揽收)|"
    r"(?:哪[个家处]|哪一(?:处|站|家)).{0,5}(?:扫描|转运|分拨)"
)


def evidence(focus, question):
    """Return strong routing evidence and bounded candidates for the learned model."""
    strong, possible = set(), set()
    if ALLOW.search(focus) and (RETURN.search(question) or AFTER_DELIVERY.search(question)):
        strong.add("eligibility")
    if SHORT_RETURN_ASK.fullmatch(focus) and (focus == question.rstrip("!?。") or AFTER_DELIVERY.search(question)):
        strong.add("eligibility")
    if TIME_LIMITED_RETURN.search(focus):
        strong.add("eligibility")
    if RETURN.search(question) and re.search(r"(?:能否|能不能|可否|给不给|还让不让|是否还|还能|能再).{0,7}(?:受理|申办|开售后)", focus):
        strong.add("eligibility")
    if RETURN.search(question) and re.search(r"可(?:申请|退)(?:数|量|额度)|退(?:货|换)余量|退换期|退货期|还在.{0,3}(?:有效期|期限)", focus):
        strong.add("eligibility")
    if (RETURN.search(question) or AFTER_DELIVERY.search(question)) and ELIGIBILITY_FOCUS.search(focus):
        possible.add("eligibility")
    if RETURN.search(focus) and re.search(r"申请|门槛|支持|可退|能退|能换|有效|要求|限制|额度|剩余|拆封|吊牌", focus):
        possible.add("eligibility")
    review = REVIEW.search(focus)
    if review and KIND_CLAIM.search(question) and "eligibility" not in strong:
        possible.add("claim")
        if CLAIM_OBJECT.search(question) or EXPLICIT_REVIEW.search(focus) or re.search(r"售后(?:办理)?(?:进度|状态|处理记录)", focus):
            strong.add("claim")
    if (CLAIM_FRAME.search(question) or (SHOP.search(question) and CLAIM_OBJECT.search(question))) and STATUS_FOCUS.search(focus):
        possible.add("claim")
    if CLAIM_FRAME.search(question) and re.search(r"申请|质检|验货|检测|售后单|退货单|换货单", focus):
        possible.add("claim")
    if re.search(r"(?:售后|退货|换货)(?:案件|单据|申请|单|办理)?(?:的)?(?:状态|进展|处理结果|结论|办理进度)", focus):
        strong.add("claim")
    refund_money = REFUND_MONEY.search(question)
    refund_frame = (refund_money or MONEY.search(question) or REFUND_AMOUNT.search(question)
                    or (SHOP.search(question) and POSTING.search(question)))
    if not PROJECTED_ENTRY.search(focus):
        if refund_frame and ACCOUNT.search(focus):
            strong.add("settlement")
        if refund_frame and (POSTING.search(question) or ACCOUNT_FOCUS.search(focus) or ACCOUNT.search(question)):
            possible.add("settlement")
        if refund_money and RECORDED_AMOUNT.search(focus):
            possible.add("settlement")
        if MONEY.search(focus) and not re.search(r"申请|审核|办理|审批|能否|能不能|可以|取消", focus):
            possible.add("settlement")
    if PARCEL.search(question) and TRACK.search(focus):
        strong.add("parcel")
    if PARCEL.search(question) and (SHIPPING_FOCUS.search(focus) or PHYSICAL_TRACKING.search(question)):
        possible.add("parcel")
    if PARCEL.search(focus) and re.search(r"查|看|显示|记录|哪个|什么|有吗|没有|不见|一票|这票|那票|这件|没动|延误", focus):
        possible.add("parcel")
    return strong, possible


ELIGIBILITY_FOCUS = pattern(r"能否|能不能|可不可以|还能|允许|能.{0,10}[吗么不]|可以.{0,10}[吗么不]|符合|资格|条件|入口|期限|几件|能退|能换|还有效|有什么限制|退.{0,6}行[吗不]|怎么申请|给不给|支持退|可退|还能退|还能换|发起|退.{0,4}几天|能.{0,4}申请|换.{0,7}行[吗不]")
EXPLICIT_REVIEW = pattern(r"验货|质检|复核|审核|审批|驳回|受理")
STATUS_FOCUS = pattern(r"结果|结论|进度|状态|处理|哪步|哪一步|环节|怎么回事|过了没|过没|同意|卡|等谁|批|审|回复|原因|判|认定|协商|介入|拒|排队|驳回|为何|有没有消息|收件|验完|验收|检测|关闭|通过|下一步|做到哪|走到哪|回话|受理|部门|理由|补资料|补材料|凭证不足")
ACCOUNT_FOCUS = pattern(r"收到|没到|差价|差额|哪张|哪笔|哪里|在哪|几笔|查看|查询|核对|多少钱|金额|有没|打了|退回|退哪|凭证|哪天|打到|扣了|为什么|为何|入款|回款|流水|多了|少了|那部分|怎么查|笔款|钱|到账|明细")
SHIPPING_FOCUS = pattern(r"运输|运送|路[线程]|哪[里儿家站]|哪[一几哪]?个?站|没到|没收|已到|到了没|配送|派送|签收|收件|单号|中转|揽件|揽收|运到|出发|拿到|送达|轨迹|送到|网点|来取|寄出去|寄出来|派件|交接|在哪|停在|有没有更新|到.{0,5}站|去向|找不到|包裹.{0,6}到|发出|没发|发货|签的|单号|代收")
REFUND_AMOUNT = pattern(r"实退|(?:退|返)(?:了|回了|过|给我了)(?:多少|几[块元])|(?:实际|已)(?:返还|退款|退回).{0,5}(?:钱|元|款)")
REFUND_MONEY = pattern(
    r"退货的(?:款|钱)|(?:退|返)款项|(?:退货|退回|返)款(?!式|色|型|号)|退款(?!申请|流程|政策|条件|进度|单)|"
    r"(?:退|返)(?:的|回(?:来)?的?|还的?|给我的?|了的?|我的?)(?:(?:这|那)?一?笔)?(?:货款|钱|款(?!式|色|型|号))"
)
LEDGER_ENTRY = r"(?:登记|记录|录入|记|写|填|计|登)(?:进|入|下|账|为|成|了|的|是){0,3}\s*"
AMOUNT_QUESTION = r"(?:多少(?:钱|(?:元|块)钱?)?|几\s*(?:元|块)钱?)(?=\s*(?:[，,。！!？?；;呀啊吗么呢]|$))"
RECORDED_AMOUNT = pattern(LEDGER_ENTRY + AMOUNT_QUESTION)
PROJECTED_ENTRY = pattern(
    r"(?:将(?:会)?|会|预计(?:会)?|预估(?:会)?|估计(?:会)?)(?:给我|在[^，,。!?？！]{1,8})?\s*" +
    LEDGER_ENTRY + AMOUNT_QUESTION
)
SHORT_RETURN_ASK = pattern(r"(?:我|我这件|这件|这个|这行|那这件)?(?:现在|今天)?(?:还|仍然)?(?:可不可以|能不能|能否|可否|可以|能)(?:再|直接)?(?:退|换(?:货|新|码)?)(?:掉)?[吗么呢不]?")
RETURN_ACTION = r"(?:退换货?|退货|换货|换新|换码|售后|退|换)"
RETURN_TIMING = (
    r"(?:还剩|还有|剩下|剩余)(?:几天|多少天|多久|多长时间)|"
    r"(?:最晚|最迟)(?:到)?(?:哪天|几号|什么时候|何时)|"
    r"(?:到)?(?:哪天|几号|什么时候|何时)(?:之前|以前|前)|"
    r"(?:过了|到了|超过)(?:今天|明天|后天|今晚|本周|下周|\d{1,2}号)|"
    r"现在|目前|今天|明天|后天|今晚"
)
TIME_LIMITED_RETURN = pattern(
    rf"(?:(?:(?:{RETURN_TIMING})\s*(?:还|仍然|仍)?|(?:还|仍然|仍))"
    rf"(?:可不可以|能不能|是否能|能否|可否|可以|能|可|必须|得)"
    rf"(?:再|继续)?(?:申请|办理|提交|发起)?{RETURN_ACTION}|"
    rf"(?:现在|目前|今天|明天|后天|今晚)?{RETURN_ACTION}(?:是否|是不是)?(?:还)?(?:来得及|赶得上))"
    r"(?:吗|么|呢|不|没|没有)?[。!?？！]*$"
)
PHYSICAL_TRACKING = pattern(r"扫描|转运|分拨|签收时间|哪个站|揽件|转运中心|中转站|物流轨迹|送达时间|运单号")
COORDINATOR = pattern(r"[、和与]|还有|跟")
READ_VERB = r"(?:查(?:询|看)?|看|瞧|核对|核实|确认|了解|对照|读|调出|列出|给出|显示|(?<!请)问)"
READ_REQUEST = pattern(
    rf"(?:想(?:要)?|要|希望|请(?:你|您)?|麻烦(?:你|您)?|劳驾|给我|帮我|替我|想要|接着|随后|接下来|再|顺手)"
    rf"(?:(?:能否|可以|能不能|再|也|接着|顺手|一下|帮我|给我|替我|请你|请您|把.{{1,12}})){{0,3}}"
    rf"{READ_VERB}(?!过|到过|见过)|"
    rf"(?:^|[，,。；;！？!?]|[、])\s*(?:再|也|另|接着|继续)?(?:帮我|给我|替我)?"
    rf"(?:查(?:询|看)?|瞧|看看|看(?:看|一下|一眼|一查|下)|核对|核实|对照|确认|调出|列出|给出)"
    rf"(?!过|到过|见过)|{READ_VERB}(?:一下|一眼|一查|下看|下这|下那)"
)
# An additional explicit read can introduce a second task without a question
# mark. Past observations such as "也看过" do not request another read.
ADDITIONAL_READ = pattern(
    r"(?:也|还)(?:想要?|要|希望|打算|需要|得|准备|请|麻烦)"
    r"(?:(?:再|顺手|顺道|单独|具体|直接|帮我|替我|请你|请您|接着|先|一并|一起|能|把.{1,14})){0,3}"
    r"(?:看|查|核对|核实|对照|了解|知道|确认|问|调出|获取|找|列出|显示)"
)
TOPICS = {
    "eligibility": pattern(r"资格|退换条件|可退|能退|能换|能不能退|能不能换|退货期限|退换期"),
    "claim": pattern(r"(?:售后|申请|退[换货]单).{0,6}(?:审核|状态|进度|进展|受理|处理|批|环节|结果|结论)|审核|审批|获批|质检|验货"),
    "settlement": pattern(r"退款(?!申请|单|审)|实退|返款|到账|入账|账本|银行卡|退货款|退回.{0,5}(?:钱|金额|款)|已退"),
    "parcel": pattern(r"物流|包裹|快递|运单|揽收|签收|转运|承运"),
}


def separate_subjects(clauses):
    groups = [{kind for kind, expr in TOPICS.items() if expr.search(clause)} for clause in clauses]
    return any(left and right and left.isdisjoint(right)
               for i, left in enumerate(groups) for right in groups[i + 1:])


def coordinated_topics(text):
    for request in ADDITIONAL_READ.finditer(text):
        first = text[:request.start()]
        if ASK.search(first) or ALLOW.search(first) or READ_REQUEST.search(first):
            return True
    clauses = COORDINATOR.split(text)
    if len(clauses) == 1:
        return False
    return separate_subjects(clauses)


def asks_projected_refund(question):
    return bool(PROJECTED_ENTRY.search(question) and (REFUND_MONEY.search(question) or MONEY.search(question))
                and not OUTSIDE.search(question))


def classify_service_intent(text: str, *, use_model: bool = True, proposal=propose, on_model=None):
    if not isinstance(text, str) or not 1 <= len(text) <= 400:
        return None
    raw = normalize("NFKC", text).strip()
    if not raw or OUTSIDE.search(raw) or MULTIPLE.search(raw) or coordinated_topics(raw):
        return None
    parts = [p.strip() for p in CLAUSES.split(raw) if p.strip()]
    if not parts:
        return None
    questions = [p for p in parts if ASK.search(p) or READ_REQUEST.search(p)]
    if not questions:
        questions = [parts[-1]]
    if len(questions) > 1 and separate_subjects(questions):
        return None
    # Require each explicit question to resolve. Background events may establish
    # what the customer means by "that application", without becoming a second ask.
    decisions = set()
    used_model = False
    for focus in questions:
        if len(decisions) == 1 and re.fullmatch(
            r"(?:请|麻烦|再|想|也|就|只|先|帮我|给我)*(?:看(?:看|一下|下)?|查(?:询|看|一下|下)?|确认|核对)"
            r"(?:它|其|这个|那个)的?(?:当前|现在|最新)?(?:状态|情况|记录|明细)(?:吧|就行|即可)?", focus
        ):
            continue
        strong, possible = evidence(focus, raw)
        if len(strong) == 1:
            decisions.update(strong)
        elif not strong and use_model and possible:
            prediction = proposal(raw)
            if prediction not in possible:
                return None
            decisions.add(prediction)
            used_model = True
        else:
            return None
    if len(decisions) != 1:
        return None
    if used_model and on_model is not None:
        on_model()
    return decisions.pop()
