"""Recognise a read of an existing receipt-issue record; actual records are order-scoped."""

import re
from unicodedata import normalize


ISSUE_ID = re.compile(r"(?<![a-z0-9_-])MI-[0-9A-F]{14}(?![a-z0-9_-])", re.I)
ISSUE = re.compile(r"缺件|少件|漏件|漏发|少发|漏装|少装|少寄|少了|缺少|少配件|配件不齐|"
                   r"破损|损坏|碎了|破了|裂了|错发|发错|寄错|货不对[版板]|"
                   r"(?:收到的?|到手的?|实物)(?:东西|商品)?(?:和订单|跟下单的|与描述)?(?:不对[版板]|不符|对不上)|"
                   r"收货(?:问题|异常)|商品问题|到货异常")
FILING = r"(?:登记|上报|反馈|反映|报备|报修|提交|报(?!(?:了|过|的)?(?:一个|个)?价)|记录)"
FILED = re.compile(r"(?:之前|上[回次周]|前[天几]|昨天|早[先就]|先前|当时|刚刚?|已经|此前|先前)"
                   rf"[^，,。；;！？!?]{{0,12}}{FILING}|{FILING}(?:过|了|成功|完|的)|"
                   r"(?:问题|缺件|破损|错发)(?:的)?(?:工单|记录|登记单|反馈单|问题单)|"
                   r"(?:开过|提交了|交了).{0,7}(?:缺件|破损|错发)单|(?:这|那)(?:条|笔|个)(?:问题记录|工单)")
FORM = re.compile(r"填(?:写)?(?:好|完|了|过)(?:了)?([^，,。；;！？!?]{1,20}?)(?:单子?|表格?|工单|登记表)")
PROGRESS = re.compile(r"进(?:度|展)|进到|状态|(?:处理|办理|核实|跟进|跟踪|审核|受理|查|办)(?:得|到|完|好|了|中|过|结果|说明|记录|情况|回复|答复|怎么样|没|吗)|"
                      r"到哪(?:一步|儿|里)|什么阶段|有(?:没有)?(?:人|新)?(?:接手|跟进|处理|受理|消息|回音|回复|答复|结果|更新)|"
                      r"有(?:什么|啥)(?:结果|消息|更新)|没(?:有)?(?:回音|答复|回复|消息|人?处理)|"
                      r"有人管|有(?:结论|下文)|(?:客服|商家|店家|卖家)(?:那边|有没有|有|已经)?(?:答复|回复|回过|回话|回信)|到第几步|后来怎么样|"
                      r"(?:查|看|核对).{0,8}(?:问题记录|处理记录|结果)|还要等多久|处理得怎样|办得怎样")
READ = r"(?:查(?:看|询|一下|一查|下)?|看看|看一下|核对)"
RECORD_READ = re.compile(READ + r".{0,14}(?:问题记录|问题单|缺件工单|收货问题|登记的缺件)|"
                         + READ + r"(?:一下|到)?(?:记录)?[呀啊呢吗？?。!！\s]*$")
OTHER = re.compile(r"退款|退货|换货|换新|退钱|打款|到账|赔付|运单|物流|承运|派送|"
                   r"(?:补发|补寄|快递|包裹|快件|配送).{0,7}(?:哪|寄出|揽收|发出|单号|几时|何时|进度|状态|送达)|"
                   r"金额|优惠|商品参数|库存|材质|官网|字体|什么意思|怎么读|造句|翻译|示例|话术|"
                   r"是什么颜色|什么尺码|(?:齿轮|零件|商品|配件)(?:有)?多大|(?:多少|几)(?:厘米|毫米|克重)")
NOT_A_READ = re.compile(r"(?:还?没(?:有)?|并未|尚未|未曾|从未|不曾|不是|没来得及)\s*(?:去|正式|实际|先|在.{0,5})?"
                        + r"(?:"+ FILING +r"|填(?:写)?)|(?:请|帮我|给我|替我|直接|重新|再|现在想|我要|想要|想|准备|打算|需要|如何|怎么|哪里可以)"
                        r"(?:去|帮我|直接|再|新|另外)?(?:登记|报备|上报|提交|创建|新建|撤回|撤销|取消登记)|"
                        r"(?:不想|不用|别|不要|并非|先不|不必)(?:再|帮我|去)?(?:查|看|问|核对|说)|"
                        r"假设|如果|要是|万一|(?:朋友|同事|其他人|别人|室友|他人|她|他)(?:的|说|提交|登记)|评价里|评论里")
FOLLOW = re.compile(r"(?:那么?|它|这(?:一)?条(?:记录)?|现在|目前|请问|再|已经|到底|后来|然后|还有|那现在)*"
                    r"(?:怎么样了?|进(?:度|展)(?:如何|怎样|怎么样)?|状态呢?|处理到哪(?:一步|里|儿)了?|"
                    r"(?:有|有没有)(?:新)?(?:进展|更新|消息|答复|结果|回复)|有人(?:处理|跟进|接手)了?|"
                    r"(?:处理|核实|受理)(?:好|完|过)?了|结果(?:出来了?)?|到哪一步了?|现在呢|后来呢)"
                    r"(?:了|没|么|吗|呢|嘛|啊)*[？?。！!]*")

WITHDRAW = re.compile(r"撤回|撤销|撤掉|取消(?:这|那|刚才|之前|原来|我的|登记|工单|反馈|问题单)|销单")
KEEP = re.compile(r"(?:别|不要|不用|不想|先不|不打算|并非要|不能|没有|没|已经|已)(?:帮我|再|点|申请|进行)?(?:撤|取消|销单)")


def receipt_withdrawal(question, history):
    """Find the record to open. Actual withdrawal always requires confirmation on the order."""
    text = normalize("NFKC", question).strip()
    if not WITHDRAW.search(text) or KEEP.search(text) or OTHER.search(text) or re.search(
            r"取消(?:整个|整笔|整张|这笔|这张|这份)?订单|撤回.{0,6}(?:订单|消息|评价)|"
            r"(?:朋友|同事|别人|他人)的|(?:还没|没有|尚未|未曾|没)(?:登记|报过|提交|反馈)|如果|假如|假设", text):
        return None
    identifiers = set(ISSUE_ID.findall(text.upper()))
    if identifiers or re.search(r"收货问题|缺件|漏件|错发|破损|问题工单|问题记录|问题登记", text):
        return identifiers
    if FILED.search(text) and re.search(r"少|漏|盒|配件|实物|错|损|找[到回]", text):
        return set()
    if history and re.search(r"这[条张个]|那[条张个]|工单|登记", text):
        return receipt_progress(history[-1], [])
    return None


def receipt_progress(question, history):
    text = normalize("NFKC", question).strip()
    if OTHER.search(text) or NOT_A_READ.search(text):
        return None
    identifiers = set(ISSUE_ID.findall(text.upper()))
    if identifiers:
        rest = ISSUE_ID.sub("", text).strip(" ：:，,、。？！!?")
        if not rest or PROGRESS.search(rest) or re.search(READ, rest) or FOLLOW.fullmatch(rest) or re.fullmatch(r"(?:问题|收货问题|记录|工单|编号|号|为|是|与|和|及|[\s、,，:：])+", rest):
            return identifiers
        return None
    if ISSUE.search(text) and (PROGRESS.search(text) or RECORD_READ.search(text)):
        form = FORM.search(text)
        if FILED.search(text) or (form and ISSUE.search(form[1])):
            return set()
    if history and FOLLOW.fullmatch(text):
        for previous in reversed(history):
            source = receipt_progress(previous, [])
            if source is not None:
                return source
            if not FOLLOW.fullmatch(normalize("NFKC", previous).strip()):
                break
    return None
