"""Keep the rated product separate from the object currently being measured."""

from dataclasses import dataclass
import re

from inquiry_parts import UNMEASURED_STATEMENT
from spec_intent import NUMBER, measurement_pattern
from spec_quantities import UNITS


CLAUSE_END = r"，,。；;！？?!"
LOCAL_TEXT = rf"[^{CLAUSE_END}]"
OBJECT_KIND = (
    r"(?:纸(?:张|板)?(?!夹|套)|卡纸|名片|画稿|照片|信封|唱片|文件|原件|复印件|书本|书袋|果汁|冷水|"
    r"样品|样板|模型|平板|手机|物品|物件|货物|货箱|包裹|箱子|箱体|"
    r"箱(?!柜)|盒(?!柜)|袋|瓶|杯|桶|液体|饮料|水|木板|板材|包(?!装))"
)
NEW_REFERENCE = (
    r"(?:另(?:一|个|件|种|批|份|张)?(?:一?[个件只箱瓶盒袋杯份张批块])?|"
    r"别的|别家(?:拿来的|买来的)?|不同的|后来(?:领|买|拿|取|收到)的|"
    r"(?:部门|办公室|教室|仓库|工作室|店里)(?:那边)?(?:领|借|取)来的|"
    r"新(?:领|买|拿|拆|取|换|收)(?:来|到|出来)?的?|新)(?:一?[个件只箱瓶盒袋杯份张块])?"
)
TYPED_OPERAND_CHANGE = re.compile(
    rf"(?:换(?:成|用|了|掉|上)?|改用|改换|替换成|另拿|另找)"
    rf"(?:另(?:一|个|件)?|新)?(?:一?[个件只箱瓶盒袋杯份张批块])?(?:新的)?\s*{OBJECT_KIND}|"
    rf"(?:实际|现在|现|这次|最后|最终|接下来)(?:我)?(?:就|却|先|要|得|想|只)?"
    rf"(?:用|拿|把|放|塞|装|插|盛|倒|收|搁|挂|比较|量)(?:的?(?:是|为)|进去|进|了)?"
    rf"{LOCAL_TEXT}{{0,22}}?{NEW_REFERENCE}{LOCAL_TEXT}{{0,6}}?{OBJECT_KIND}|"
    rf"(?:现在|这次|最终|实际|另外)(?:用的是|是|换的是)?\s*{NEW_REFERENCE}\s*{OBJECT_KIND}"
)
CANDIDATE_REVOCATION = re.compile(rf"(?:原|之前|前面|先前|上一)(?:来|那|头|的)?(?:一?[件张个份只批])?"
                                  rf"{OBJECT_KIND}{LOCAL_TEXT}{{0,6}}(?:不用了|已拿走|挪走了|不再用|撤走了)")
NAMED_OPERAND = rf"(?:新|旧){OBJECT_KIND}"
NAMED_TARGET = re.compile(
    rf"(?:实际|最终|最后|这(?:次|回)|现在)(?:还是|仍|只|改)?(?:用|选|放|拿|塞|装|插|盛|挂)"
    rf"(?P<target>{NAMED_OPERAND})(?![的牌款版])"
)
REPLACED_IN_USE = re.compile(
    rf"(?:准备|打算|实际|最后|这次)(?:夹|塞|装|放|插|倒|挂)(?:进去|进去用|进来的?)的?"
    rf"不是{LOCAL_TEXT}{{1,25}}[，,]\s*而是(?={LOCAL_TEXT}{{2,25}})"
)
NEGATED_CHANGE = re.compile(r"(?:不要|并非|不想|没有|不会|不是|没|不|别|不用)\s*$")
SAME_COMPARISON_USE = re.compile(
    r"(?:还|仍|照旧|依然|继续)(?:是|然|旧)?(?:往|放|倒|装|塞|用|按|在|平放|对齐|计算)|"
    r"原(?:来|先)(?:的)?(?:方式|摆法|用法|夹口|放法|工况|布置)|(?:其他|其余|别的)(?:条件|要求|用法)(?:都)?(?:不变|照旧)"
)
RATING_PUBLISHER = re.compile(r"卖家|商家|厂家|客服|店员|销售|说明书|商品说明|产品说明|分装说明|(?:货架|包装)说明|"
                              r"广告(?:场景|里|页)?|直播(?:间|回放|节目)|主播|"
                              r"(?:使用|讲解|演示|介绍|教学|培训|商品|产品)(?:视频|短片|照片|配图|图例)|宣传演示|"
                              r"(?:说明|手册)(?:的)?(?:配图|插图|图示|示例|里|上|中)|铭牌|参数表|规格卡|上架页|商品页面|"
                              r"(?:页面|网页).{0,5}(?:说|写|标|印)|你们的规格")
RATING_DIMENSION = re.compile(r"上限|标称|额定|最大|评级|写(?:的是)?|标的|标(?:注|为)|说|建议|承诺|原话|原文|"
                              r"复述|演示|示范|示例|举例|例子|据称")
SOURCE_LOCATION = re.compile(r"(?:里(?:面|头)?|中|上)(?:有|显示|写着|提到|标了|看到)?\s*$")
EXAMPLE_ARTIFACT = re.compile(
    r"(?:活动流程|演练|内训|示范|教学|培训|操作示例|讲解)(?:的)?(?:样图|示意图|流程图|例图|插图|片段|短片|配图)"
)
REPORTING_QUOTE = re.compile(r'「[^」]{1,360}」|『[^』]{1,360}』|“[^”]{1,360}”|"[^"]{1,360}"|《[^》]{1,360}》')
REPORTING_VERB = re.compile(r"说|写|标|读|转(?:述|发)|原话|复述")
EXTERNAL_SPEAKER = re.compile(r"别人|他人|同事|室友|邻居|朋(?:友|仔)|住户|客户|顾客|上一位")
BUYER_MEASURE = re.compile(
    r"(?:我们|我这边|我)(?:自己|亲自|亲手|这边|现场|刚才|刚|这次|重新){0,3}"
    r"(?:实测|实量|实称|实际量|实际测|实际称|量|测|称)|"
    rf"(?:我|我们|本次|这次){LOCAL_TEXT}{{0,24}}(?:用|拿|放|上|对着)(?:手头的|家里的|到)?"
    rf"(?:(?:{NUMBER})\s*(?:毫升|升|ml|l)的?|\s+){{0,2}}"
    rf"(?:量杯|尺子|卷尺|电子秤|秤|量筒){LOCAL_TEXT}{{0,10}}(?:(?:量|测|称|读)(?:到|出|得)|看(?:了|到)?刻度)|"
    rf"(?:本次|这次|自己这(?:张|杯|份|件|瓶)|我(?:这|手上|手边)(?:张|杯|份|件|瓶)?)"
    rf"{LOCAL_TEXT}{{0,12}}?(?:实读|实测|实量|实称)(?:为|是|得)?|"
    rf"(?:我(?:自己|手上|手边)?(?:这|那)(?:张|杯|份|件|瓶)|我的(?:水|液体)(?:刚|才|刚才)?(?:自己|亲自)?)"
    rf"{LOCAL_TEXT}{{0,9}}?"
    r"(?:实际)?(?:读|测|称|量)(?:到|了|得|出)"
)
BUYER_PLANS = re.compile(r"(?:但|不过|而)?\s*(?:我(?:们|这边)?|本次|这(?:次|回))(?:仍|实际|自己)?"
                         r"(?:要|打算|准备|计划|想|实测|实称|已量|刚量)")
BUYER_VALUE = re.compile(
    r"(?:我(?:们)?(?:的)?(?:(?:手上|手边|手头|手里|面前)(?:的)?)?(?:这|那)(?:杯|份|瓶|碗|件|张|袋|罐|盒)|"
    r"(?:本次|这次|这回)我(?:们)?(?:手头|手上的)?(?:这|那)?(?:杯|份|瓶|碗|件|张|袋|罐|盒))"
    r"(?:的?(?:净宽|横宽|净重|重量|容量|尺寸|宽|重|水|液体))?"
    r"(?:(?:恰好|刚好|确实)(?:也)?)?(?:是|有|为|读出来|足有|实测|量出|称出|侧着量|实际(?:有|是))"
    r"\s*(?=[0-9零一二两三四五六七八九十半])"
)
ACTUAL_NOT_MEASURED = re.compile(
    r"(?:多久|多少(?:分钟|秒|小时|毫升|厘米|公斤)?|多重|多宽|时长|尺寸|体积|重量|数值)"
    r"(?:暂时|现在|目前|还|尚|都)*(?:没(?:有)?|未)(?:确定|定|量|称|测)|"
    rf"{UNMEASURED_STATEMENT}(?=[，,。！？!?；;]|$)|"
    r"(?:不清楚|没(?:有)?|尚未|还未|未能|忘了)(?:实际|亲自|自己|重新)?"
    r"(?:(?:倒|放|装)进(?:去|来)?|上秤|去|来得及|用(?:它|这个量杯|量筒))?(?:称|量|测)(?:过|到|出|完)?|"
    r"(?:实际|刚才|之前|本次|这次)?(?:量|称|测|读)(?:成|出|到|得|的)?(?:具体)?"
    r"(?:数值|读数|尺寸|数|值|多少|多重|多宽)(?:现在)?(?:记不清|记不得|忘了|不知道|不确定)(?:了)?"
)
OLDER_SAMPLE = re.compile(r"(?:旧(?:杯|纸|样|货|那|的)|原先|之前|先前|上次|样杯|演示杯|样品|示例里)")
CURRENT_SAMPLE = re.compile(r"本次|这次|这回|现用|当前|我要倒的|我(?:手上|手边|那|这)|自己这")
STALE_OPERAND = re.compile(
    rf"^(?:不过|至于|补一句)?\s*(?:(?:旧|原先|原来|之前|早先|前面|原本)(?:的)?"
    rf"(?:那|这)?(?:一?[张件只个批份袋箱])?(?:[\u3400-\u9fff]{{0,8}}?){OBJECT_KIND}|样品|对照样)"
    r"(?=的|是|宽|长|高|厚|重|尺寸|(?:刚|才|已|重新)?(?:量|测|称))"
)
DIMENSION = r"(?:横向宽|横宽|长度|宽度|高度|厚度|深度|短边|长边|净宽|净重|重量|容量|宽|长|高|深|厚|重)"
FOLLOWING_DIMENSION = re.compile(rf"^\s*{DIMENSION}(?:是|为)?\s*(?:{NUMBER}|半)")
NAMED_DIMENSION = re.compile(rf"(?P<object>{NAMED_OPERAND})(?:的|实际|实测|量得|尺寸)*\s*(?={DIMENSION})")
DESCRIBED_DIMENSION = re.compile(
    rf"^\s*(?:实测|我量的|刚量的)?(?!当前|本次|这次|这回|现用|手边|同一|我家|我的|自己的|准备|原先|之前)"
    rf"(?P<object>(?P<description>[a-z]\d{{0,3}}|[\d一二三四五六七八九]{{1,3}}号|"
    rf"[\u3400-\u9fff]{{2,8}}?){OBJECT_KIND})(?:的|实际|实测|量得|尺寸)*\s*(?={DIMENSION})"
)
PILE = r"(?:这|那)(?:一)?(?:摞|叠|捆|扎|堆)"
PILE_DIMENSION = re.compile(
    rf"^\s*(?P<object>[\u3400-\u9fffA-Za-z0-9]{{1,8}}?){PILE}(?:的|齐边|对齐|实测|实量|量得)*"
    rf"\s*(?={DIMENSION})"
)
TARGET_INTRO = (
    r"(?:(?:这(?:次|回)|本次|现在|今天|最后|最终|这会儿|实际)(?:我)?(?:准备|要|打算)?|"
    r"我(?:要|打算|准备|想))(?:只|就|还是|仍|改)?(?:将|把|用|拿|选|夹|放|塞|装|倒)"
)
PILE_SELECTION = (
    r"(?:本次|这次|这回|现在|最后|实际)(?:我)?(?:打算|准备|想|要)?(?:只|仅|就|改|还是)?"
    r"(?:用|收|放|选|拿|装|塞|插|夹)"
)
MEASURE_TOKEN = measurement_pattern(dict.fromkeys(unit for group in UNITS.values() for unit in group))
PHYSICAL_UNIT = "|".join(map(re.escape, sorted({unit for group in UNITS.values() for unit in group}, key=len, reverse=True)))
RATE_VALUE = rf"(?:{NUMBER}|半)\s*(?:{PHYSICAL_UNIT})"
RATE_SPAN = re.compile(rf"{RATE_VALUE}\s*(?:/|／|每)\s*(?:(?:{NUMBER}|半)\s*)?(?:{PHYSICAL_UNIT})(?![a-z])|"
                       rf"每\s*(?:(?:{NUMBER}|半)\s*)?(?:{PHYSICAL_UNIT})\s*(?:含|有|流出|注入|流入)?\s*{RATE_VALUE}")
FILL_TOKEN = measurement_pattern(UNITS["fill_limit"])
OTHER_FILL_RECEIVER = re.compile(r"(?:倒|灌|盛|装|放|移|挪|转)(?:到|进|入)(?:另(?:一(?:个|只|件)|外(?:一(?:个|只))?)|别的)"
                                 r"(?:桶|杯|壶|瓶|罐|容器)")
ASKING_ABOUT_ONE_FILL = re.compile(
    rf"(?:能(?:不能)?|可以|可不可以|可否|是否能)(?:容纳|装下|盛下|灌下|倒下|接下)"
    rf"{LOCAL_TEXT}{{0,14}}?(?:这|那)(?P<value>{FILL_TOKEN.pattern})(?:的水|液体|水|液体量|汤)?\s*(?=[?？。吗么呢]|$)"
)
ONLY_ACTIVE_LIQUID = re.compile(
    rf"(?:这只|这个|本)(?:桶|罐|瓶|壶|容器)(?:里)?\s*(?:只|仅)(?:倒|灌|盛|装|放|进)(?:进|入)?"
    rf"(?:刚才的?|这|那|(?:[甲乙丙丁a-d]|第[一二三四1-4])(?:盆|杯|瓶|壶|桶|袋|份|批)的)?"
    rf"(?P<value>{FILL_TOKEN.pattern})\s*(?=(?:水|汤|液体)?[，,。；;！？?!]|$)"
)
SIDE_RECORD = re.compile(r"(?:^|\s)(?:另有|另外|顺手|对照|旁边|额外|还剩|余下|还有一(?:个|件|张|组|份))")
REPORTED_CONTINUATION = re.compile(r"^(?:刚才(?:的)?|那段|这段)?(?:例子|演示|示范|画面|视频|片段)(?:里|中|上)")
EXCLUDED_RECORD = re.compile(r"不(?:放进去|影响|参与|算在|在本次|倒进去|混入|入(?:壶|瓶|罐|桶|杯))|"
                             r"与.{0,14}无关|无关|(?:只是|仅供|仅作|只作)(?:顺手记|参考|对照)")
OTHER_RECEIVER = re.compile(r"^(?:这|那)(?:一)?(?:份|杯|壶|批|包|罐)(?:只|会|要)?(?:倒|放|装|盛|灌)(?:进|入|到)"
                            r"(?:另(?:外|一个|一只)|别的|别处|别家)")
INSTRUMENT_NOUN = r"(?:量杯|量筒|刻度杯|计量杯|电子秤|台秤|厨房秤|卷尺|直尺)"
INSTRUMENT_LABEL = r"(?:量程|容量|容积|上限|满刻度|最大值|最大称量)"
INSTRUMENT_SPEC_BEFORE = re.compile(
    rf"{INSTRUMENT_NOUN}(?:的)?(?:额定|标称)?(?:最大)?{INSTRUMENT_LABEL}(?:是|为)?\s*$|"
    rf"{INSTRUMENT_NOUN}(?:的)?(?:上|侧面)?(?:标(?:着|明|注|有|了)|印(?:着|有|了)|刻(?:着|了))"
    r"\s*(?:最高|最大|上限|量程)?\s*$"
)
INSTRUMENT_SPEC_AFTER = re.compile(rf"^(?:\s*{INSTRUMENT_LABEL})?(?:的)?(?:大号|小号|空的)?{INSTRUMENT_NOUN}")
FILLED_INSTRUMENT = re.compile(
    rf"{INSTRUMENT_NOUN}(?:用来|拿来)?(?:已|已经|正好|刚好|现在|是|用水|用液体|被|把水)*"
    r"(?:盛|装|倒|灌)满(?:了|的)?|"
    rf"(?:把|将){INSTRUMENT_NOUN}(?:已|已经|用水|用液体)*(?:盛|装|倒|灌)满"
)
# A container rating describes what it can hold. An aggregate of its contents
# requires a fill reading. Exclude just the rating so a separate reading for
# the same member in the same turn remains usable.
NOMINAL_OPERAND = re.compile(r"(?:标称|额定)(?:的)?(?:总)?(?:容量|容积|重量|净重|载重|承重)(?:上限)?(?:是|为|有)?\s*$")
OUTSIDE_SAMPLE = re.compile(
    r"(?:视频|短片|演示|展示片|教程|示例)(?:里|中|上|的|那|这)|"
    r"(?:演示杯|演示样品|对照样|别人的|别人那|他人那)"
)
ATTRIBUTED_VALUE_AFTER = re.compile(rf"^\s*(?:是|属于|来自|出自)(?:{OUTSIDE_SAMPLE.pattern})")
OUTSIDE_READING = re.compile(r"量|测|称|读数|实读|实测|横宽|重量|宽度|容量")
NON_TARGET_DURATION = re.compile(r"(?:视频|片段|节目|教程|广告|直播).{0,12}(?:时长|片长|长度|长达)")
REJECTED_DURATION_REFERENCE = re.compile(r"(?:不|没有|没)(?:打算|准备|计划|要)?(?:跟着|按|照|参考).{0,8}(?:设|计时|跑|倒数)")
WEAK_SEPARATOR = frozenset("、，,")


@dataclass(frozen=True)
class LocatedMeasurement:
    start: int
    end: int
    name: str | None
    attributed_to_seller: bool
    excluded: bool
    stale: bool
    observed: bool = False


@dataclass(frozen=True)
class OperandWindow:
    """Text after the most recent proven change of object used in the operation."""

    start: int | None = None
    name: str | None = None

    def current(self, text):
        return text[self.start or 0:]

    @property
    def switched(self):
        return self.start is not None


def measure_scope(text):
    windows = [OperandWindow(match.start()) for match in TYPED_OPERAND_CHANGE.finditer(text)
               if not NEGATED_CHANGE.search(text[max(0, match.start() - 5):match.start()])]
    windows.extend(OperandWindow(match.end()) for match in CANDIDATE_REVOCATION.finditer(text))
    windows.extend(OperandWindow(match.start()) for match in REPLACED_IN_USE.finditer(text))
    windows.extend(OperandWindow(match.start(), match["target"]) for match in NAMED_TARGET.finditer(text)
                   if not NEGATED_CHANGE.search(text[max(0, match.start() - 5):match.start()]))
    for fragment in re.split(rf"[{CLAUSE_END}、]+", text):
        if pile := PILE_DIMENSION.match(fragment):
            label = re.escape(pile["object"])
            windows.extend(OperandWindow(target.start(), pile["object"])
                           for target in re.finditer(rf"{PILE_SELECTION}{label}{PILE}", text))
        described = DESCRIBED_DIMENSION.match(fragment)
        if not described:
            continue
        label, name = map(re.escape, (described["description"].rstrip("的"), described["object"]))
        target = re.compile(rf"{TARGET_INTRO}(?:{name}(?!夹|套|牌|款|版)|"
                            rf"(?:带着?|贴着?|有)?{label}(?:的)?(?:这|那)(?:一)?[张只件块瓶罐盒袋箱份])")
        windows.extend(OperandWindow(found.start(), described["object"]) for found in target.finditer(text)
                       if not NEGATED_CHANGE.search(text[max(0, found.start() - 5):found.start()]))
    return max(windows, key=lambda item: (item.start, item.name is not None), default=OperandWindow())


def measurement_locations(text):
    """Attach a measurement to the stated object and source, carrying across short clauses."""
    fragments = re.split(rf"([{CLAUSE_END}、]+)", text)
    rates = [match.span() for match in RATE_SPAN.finditer(text)]
    reported = []
    for quote in REPORTING_QUOTE.finditer(text):
        lead = re.split(r"[。；;！？?!]", text[max(0, quote.start() - 40):quote.start()])[-1]
        if (RATING_PUBLISHER.search(lead) or EXTERNAL_SPEAKER.search(lead)) and REPORTING_VERB.search(lead):
            reported.append(quote.span())
    offset = 0
    name = None
    seller = stale = pending_report = False
    for index in range(0, len(fragments), 2):
        raw = fragments[index]
        fragment = raw.strip()
        continuation = bool(FOLLOWING_DIMENSION.search(fragment))
        identified = list(NAMED_DIMENSION.finditer(fragment))
        if not identified and (described := PILE_DIMENSION.match(fragment) or DESCRIBED_DIMENSION.match(fragment)):
            identified = [described]
        if not continuation:
            name = None
        stale = bool(STALE_OPERAND.search(fragment)) or stale and continuation
        example = EXAMPLE_ARTIFACT.search(fragment)
        outside_sample = OUTSIDE_SAMPLE.search(fragment)
        publisher = RATING_PUBLISHER.search(fragment) or example or outside_sample
        source_statement = publisher and (example or RATING_DIMENSION.search(fragment) or SOURCE_LOCATION.search(fragment)
                                          or outside_sample and OUTSIDE_READING.search(fragment))
        observed = BUYER_MEASURE.search(fragment) or BUYER_VALUE.search(fragment)
        buyer = observed or BUYER_PLANS.match(fragment)
        amounts = list(MEASURE_TOKEN.finditer(fragment))
        reporting_continues = bool(seller and REPORTED_CONTINUATION.match(fragment))
        if not (source_statement or buyer or identified or continuation or MEASURE_TOKEN.fullmatch(fragment)
                or pending_report or reporting_continues):
            seller = False
        buyer_index = buyer.start() if buyer else -1
        seller_index = publisher.start() if source_statement else -1
        if source_statement and buyer and re.search(r"[「『“\"《]", fragment[seller_index:buyer_index]):
            buyer_index = -1
        next_clause = fragments[index + 2].strip() if index + 2 < len(fragments) else ""
        side_record = bool(SIDE_RECORD.search(fragment) and (
            EXCLUDED_RECORD.search(fragment) or EXCLUDED_RECORD.match(next_clause) or OTHER_RECEIVER.match(next_clause)))
        unrelated_duration = bool(NON_TARGET_DURATION.search(fragment)
                                  and (REJECTED_DURATION_REFERENCE.search(fragment)
                                       or REJECTED_DURATION_REFERENCE.search(next_clause)))
        left_margin = len(raw) - len(raw.lstrip())
        for match in amounts:
            start = match.start()
            anchor = next((row for row in reversed(identified) if row.end() <= start), None)
            absolute = offset + left_margin + start
            amount_seller = seller
            if 0 <= buyer_index < start:
                amount_seller = buyer_index < seller_index < start
            elif 0 <= seller_index < start:
                amount_seller = True
            namesake = anchor["object"] if anchor else name
            quoted = any(left <= absolute < right for left, right in reported)
            rate = any(left <= absolute < right for left, right in rates)
            is_observed = bool(observed and 0 <= buyer_index < start and not (amount_seller or quoted))
            after = fragment[match.end():]
            attributed_after = ATTRIBUTED_VALUE_AFTER.match(after)
            nominal = bool(NOMINAL_OPERAND.search(fragment[:start]))
            instrument_spec = ((INSTRUMENT_SPEC_BEFORE.search(fragment[:start])
                                or INSTRUMENT_SPEC_AFTER.match(after))
                               and not FILLED_INSTRUMENT.search(fragment))
            yield LocatedMeasurement(absolute, offset + left_margin + match.end(), namesake,
                                     bool(amount_seller or quoted or attributed_after),
                                     bool(side_record or instrument_spec or unrelated_duration or rate or nominal),
                                     stale, is_observed and not (attributed_after or instrument_spec or rate or nominal))
        if identified:
            name = identified[-1]["object"]
        if buyer_index >= 0 or seller_index >= 0:
            seller = seller_index > buyer_index
        pending_report = bool((source_statement or pending_report) and seller and not amounts)
        offset += len(raw)
        if index + 1 < len(fragments):
            separator = fragments[index + 1]
            offset += len(separator)
            if any(char not in WEAK_SEPARATOR for char in separator):
                name = None
                seller = stale = pending_report = False


def project_operands(text, *, window=OperandWindow(), switched=False):
    """Keep only usable values and preserve the provenance of their original spans."""
    pieces = list(text)
    retained = []
    selected_fill = (ASKING_ABOUT_ONE_FILL.search(text) if OTHER_FILL_RECEIVER.search(text) else None)
    selected_fill = selected_fill or ONLY_ACTIVE_LIQUID.search(text)
    for located in measurement_locations(text):
        named_match = window.name is not None and window.name == located.name
        new_object = switched or window.switched
        outside_window = window.switched and located.start < window.start
        conflicting = window.name and located.name and not named_match
        other_fill = selected_fill and located.start != selected_fill.start("value") and FILL_TOKEN.fullmatch(
            text[located.start:located.end])
        if (located.attributed_to_seller or located.excluded or conflicting or other_fill or outside_window and not named_match
                or located.stale and new_object and not named_match):
            pieces[located.start:located.end] = " " * (located.end - located.start)
        else:
            retained.append(located)
    return "".join(pieces), retained


def operands_only(text, *, window=OperandWindow(), switched=False):
    return project_operands(text, window=window, switched=switched)[0]


def still_unmeasured(text, measurements, start=0):
    """Honor an observation made after the buyer last said the value was missing."""
    missing = []
    for match in ACTUAL_NOT_MEASURED.finditer(text, start):
        prefix = re.split(rf"[{CLAUSE_END}]", text[:match.start()])[-1]
        if CURRENT_SAMPLE.search(prefix) or not (OLDER_SAMPLE.search(prefix) or OUTSIDE_SAMPLE.search(prefix)):
            missing.append(match)
    return bool(missing and not any(
        fact.observed and fact.start > missing[-1].end()
        for fact in measurements
    ))
