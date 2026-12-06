"""Track a single natural-language measurement request across bounded dialogue."""

import re


FOLLOWUP = re.compile(
    r"(?:(?:请|麻烦|那|所以|能不能|能|帮我|我)?(?:再|继续)?"
    r"(?:说|核对|确认|查|讲|想知道)?(?:一下|一遍)?\s*)?"
    r"(?:上面(?:说|记|提)的|之前(?:说|问)的|前面|刚才|上一轮|最后|刚改问的|我刚问的)"
    r"(?:那)?(?:一项|一条|个|项|条|的那个|的那项|那个|那项|数|规格)"
    r"(?:到底)?(?:能查吗|有结果了吗|能确认吗|是多少|怎么写|再说一遍|能说下吗|呢|吗|查到了吗|能给个数吗)?"
)
ANCHOR = re.compile(r"^(?:改问|就问|我问的是|刚才问的是|帮我记的是|我只核对|我指的是)\s*[：:]?\s*(.+)$")
FILLER = re.compile(
    r"(?:好[的呀啊]?|明白(?:了)?|可以|收到|谢谢(?:啦|你)?|稍等(?:一下)?|等[等下]|我(?:想想|记(?:下|一下)|等一下|找下(?:笔|卷尺))|"
    r"(?:运费|颜色|外观|样式|包装|到货|价格)(?:我)?(?:晚点|之后|回头|先不|以后)(?:再)?(?:看|问|聊|挑|选|管|考虑)|"
    r"(?:先看看|先别看|先不管)(?:运费|颜色|外观|样式|包装|价格))"
)
POLITE_CLAUSE = re.compile(r"(?:劳驾|麻烦|请)?(?:能不能|能|可不可以|可以)?(?:帮我)?"
                           r"(?:看|查|确认|核对)(?:一?下|一眼)(?:吗|么|吧)?")
ASK = re.compile(r"多(?:大|长|短|宽|高|深|厚|远|重)|多少|几(?:个|枚|厘米|毫米|公分|指|层|包)|能(?:放|塞|容|装)|尺寸|间距")
MEASURE_REQUEST = re.compile(r"多(?:大|长|短|宽|高|深|厚|远|重)|多少|几(?:个|枚|厘米|毫米|公分|指|层|包)|能(?:放|塞|容|装)")
SCOPE_BREAK = re.compile(r"(?:换|切换|改查)(?:一?个(?!问法|说法|问题|表达|措辞|描述)|一?款|商品|型号|工况|货号)|"
                         r"(?:型号|工况|来源|版本|修订|批次).{0,8}(?:改为|切换|换成)|"
                         r"都别问|都不问|撤回|不查了|换到另|取消这一项")
AMBIGUOUS = re.compile(r"分别|都(?:要|想问|给我|告诉我)|两个都|哪一个(?:才|是)|还是要(?:看|量|查)|"
                       r"(?:顺便|另外|还想|还要|也要|也想).{0,18}(?:多少|多[深高宽长厚远]|几个)")
CROSS_INTENT = re.compile(r"(?:螺钉孔|孔距|两(?:个)?孔).{0,20}(?:同时|还要|也要)|各是多少")
CORRECTED_REFERENCE = re.compile(
    r"(?:改问|改口|换过来|后来换|换的新问题|换的那|改后的).{0,28}那(?:个|项|条|一项)"
    r"|(?:改问|改口问|换过来)的(?:尺寸|规格|问题)(?:$|[。！？，,!?.])"
)
CORRECTION_SPAN = re.compile(
    r"(?:^|[，,。！？!?；;])\s*(?:(?:现在|这次|我|我现在|我这次|还是|改成)\s*)?"
    r"(?:改问|改成问|改为问|改查|转问|应该问|实际要查|算了[，,]|不(?:再)?(?:量|查|问|看)[^，,。！？]{1,12}了[，,])"
    r"\s*[：:，,]?\s*(.+)$"
)
REVISION_PREFACE = re.compile(r"(?:我)?(?:刚才|刚刚)?(?:说错了|问错了|写错了|更正一下)")
REVISION_REJECT = re.compile(
    r"^(?:我(?:刚才)?)?(?:不是(?:(?:想|要)?(?:问|说|查|看|量|核对))?|(?:不想|不问|不要|不用)(?:再)?(?:问|查|看|量|核对)?|"
    r"(?:先|暂且|暂时|暂)?(?:不考虑|不用考虑|不用管)|(?:先|暂时|暂且)(?:不管|别管))\s*(.+)$"
)
REVISION_ACCEPT = re.compile(
    r"^(?:而是|是|(?:我|这次)?(?:(?:只想|想|要|只)(?:问|查|看|量|核对|知道|确认)|(?:问|说|指|要查|要看)的是|"
    r"(?:改问|改查|问|查)))\s*[：:]?\s*(.+)$"
)
DEFERRED_TOPIC = re.compile(r"(.+?)(?:(?<!不)(?<!非)是(?:另外的事|另(?:外)?一回事)|(?:以后|下次|回头|晚点)再(?:问|聊|说))")
MEASURE_CORRECTION = re.compile(r"余量|空档|能不能|能否|多凸|最[左右前后上下]|到另[一头侧端]")
BOUNDARY_CLASSES = ("projection","inner","holes","height","width","other")
FIELD_PATTERNS = (
    ("projection", re.compile(r"突出量|突出距离|突出尺寸|凸出量|(?:外|前|向外)?伸出(?:量|距离|长(?:度)?)|"
                              r"(?:安装|装妥|装后|墙面|靠墙)(?:占深|纵深|进深|前伸)|(?:离|距)(?:墙|柜|板)(?:距|间距|距离)?$")),
    ("inner", re.compile(r"(?:内腔|内舱|盒内|腔内|内部|舱内|净空|内侧|可容|槽内|内槽).{0,10}(?:深|长|高|宽)|"
                         r"(?:内|净)(?:进深|深度|深|长|高)$|有效插入|可插入")),
    ("holes", re.compile(r"(?:孔|扣|螺栓|螺钉|挂点|安装点|定位点|支点|卡件|固定点).{0,9}(?:中心距|中点距|间距|间隔|孔距|眼距)|孔[心距]|定位中心距")),
    ("height", re.compile(r"(?:整(?:机|体|件|架)|总|外|竖向|整体|装后外)(?:高|竖高)|外壳高|外轮廓高|竖高|顶端高度")),
    ("width", re.compile(r"(?:整(?:机|体|件|架)|总|外|主体|壳体|整体|最大横)(?:宽|横宽)|外轮廓宽|左右总宽")),
)


MEANING = (
    ("projection", re.compile(r"(?:安装面|墙(?:面|壁|板)|柜(?:壁|体侧)|背板|后板|隔板|竖板|贴合面).{0,35}"
                              r"(?:最前|前缘|前沿|前端|凸出|向外|往外|突出|最外点|最外侧)")),
    ("inner", re.compile(r"(?:内侧|内部|内壁|腔内|内腔|舱内|槽内|盒内|从槽口|开口).{0,32}"
                         r"(?:可用|净空|有效|净深|净高|净长|插入|容纳|深度|槽底|内底|可装)")),
    ("holes", re.compile(r"(?:两个|两处|一对|相邻|两枚|两颗).{0,22}(?:孔|锁扣|螺|卡点|固定|挂点).{0,14}(?:中心|中轴|中点|圆心)")),
    ("height", re.compile(r"(?:整机|整件|整体|外壳|外部|最底|地面|地脚).{0,24}(?:竖直|垂直|顶端|顶部|最高点|外部高度)")),
    ("width", re.compile(r"(?:整机|整件|整体|外壳|外部|最左|左外缘|左端).{0,24}(?:最右|右外缘|右端|横向|左右|外侧总宽)")),
)


def kind(name, description=""):
    recognised = [name for name, pattern in FIELD_PATTERNS if pattern.search(name)]
    if not recognised and description:
        recognised = [label for label, pattern in MEANING if pattern.search(description)]
    return recognised[0] if len(recognised) == 1 else "other"


def strip_turn(text):
    return text.strip(" \t。！？!?")


def conflicts(text):
    return bool(AMBIGUOUS.search(text) or CROSS_INTENT.search(text)
                or sum(bool(MEASURE_REQUEST.search(part)) for part in re.split(r"[，,；;。！？?!]", text)) > 1)


def current_correction(text):
    parts=[part.strip() for part in re.split(r"[，,；;]|(?=而是)",strip_turn(text)) if part.strip()]
    if len(parts)>2 and REVISION_PREFACE.fullmatch(parts[0]):
        parts=parts[1:]
    if len(parts)<2:
        return None
    for negative,positive in ((parts[0],"，".join(parts[1:])),(parts[-1],"，".join(parts[:-1]))):
        rejected=REVISION_REJECT.fullmatch(negative)
        accepted=REVISION_ACCEPT.fullmatch(positive)
        if rejected and accepted and not REVISION_REJECT.fullmatch(accepted[1]):
            return accepted[1],rejected[1]
        deferred=DEFERRED_TOPIC.fullmatch(negative)
        if deferred and accepted and re.match(r"(?:我|这次)?(?:只想|只问|只查)",positive):
            return accepted[1],deferred[1]
    return None


def corrected_request(turns):
    """Use a previous correction only when the current turn explicitly refers to it."""
    current=strip_turn(turns[-1])
    if not CORRECTED_REFERENCE.search(current) or conflicts(current) or SCOPE_BREAK.search(current):
        return None
    for turn in reversed(turns[:-1]):
        if SCOPE_BREAK.search(turn):
            break
        if revision:=current_correction(turn):
            return revision[0]
        match=CORRECTION_SPAN.search(strip_turn(turn))
        if match:
            query=strip_turn(match[1])
            if not conflicts(query) and (ASK.search(query) or MEASURE_CORRECTION.search(query)):
                return query
            break
    return None


def intent(turns):
    """Return the exact query span, with no historical guess after an unrelated turn."""
    newest=strip_turn(turns[-1])
    if not newest or SCOPE_BREAK.search(newest) or conflicts(newest):
        return None
    anchor=ANCHOR.fullmatch(newest)
    if anchor or not FOLLOWUP.fullmatch(newest):
        query=anchor[1] if anchor else newest
        return (query,False) if ASK.search(query) else None
    for previous in reversed(turns[:-1]):
        text=strip_turn(previous)
        if FILLER.fullmatch(text):
            continue
        if SCOPE_BREAK.search(text) or conflicts(text):
            return None
        previous_anchor=ANCHOR.fullmatch(text)
        query=previous_anchor[1] if previous_anchor else text
        return (query,True) if ASK.search(query) and not FOLLOWUP.fullmatch(query) else None
    return None
