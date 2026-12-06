"""Read-only projection of the product and request established by recent buyer turns."""

from dataclasses import dataclass, field
from fractions import Fraction
import re

from spec_intent import NUMBER
from spec_quantities import Quantity, mentions_explicit_quantity, quantities_for_limit


ACKNOWLEDGEMENT = re.compile(
    r"^(?:好[的啦呀]?|行|可以[的]?|嗯+|哦+|ok|收到|了解了?|明白了?|知道了?|谢谢|多谢|明白|了解)"
    r"(?:[\s，,。！!]+|[的啦呀哈])*"
    r"(?:(?:我)?(?:先|去|等我|稍等(?:我)?|待会(?:儿)?|晚点){0,2}"
    r"(?:(?:核对|确认|检查|查|看|找|记|量|称)(?:一下|一看|一找|下来|了|照片|规格|数据)?|想一想))?$"
)
RESUME = re.compile(
    r"^(?:(?:那(?:就)?|好[,，]?|(?:然后|再))?\s*)?"
    r"(?:回到|拉回|接回|接着(?:说|问)|继续(?:说|问)|回头(?:说|问)|我(?:想|要)(?:回忆|再聊|继续问|接着问))"
    r"(?P<where>[^。！？?！；;,，]{1,28})(?:[。！？?！；;,，]\s*|$)"
)
PICKED_RETURN = re.compile(r"^(?:我)?(?:前头|前面|先前|之前|刚才)(?:我)?(?:选中|看中|看好|挑中|挑好)(?:的)?"
                           r"(?P<where>[^。！？?！；;,，]{1,22})[。！？?！；;,，]\s*")
ACKNOWLEDGED_TOPIC = re.compile(
    r"^(?:(?:发票|物流|运费|退换规则|退货规则|保修|配送|库存)(?:的事|问题)?"
    r"(?:我)?(?:已经|都)?(?:记下了|了解了|明白了|知道了|收到了)|"
    r"(?:我)?(?:已经)?(?:记下|了解|明白|知道)了(?:发票|物流|运费|退换规则|退货规则|保修|配送|库存))"
    r"[，,。；;]\s*"
)
EARLIEST = re.compile(r"一开始|最早|最初|第一个|第一件|最开始")
LATEST = re.compile(r"最近|最后(?:聊|问|一件|一个)|上一件|上一个|刚才那")
EXCLUDED_TARGET = re.compile(r"以外|之外|除外|排除|不是|不包括|其他|另外")
RESUME_TARGET = re.compile(r"刚才|刚(?:刚)?(?:确定|选|定下|看)|之前|原来|那(?:个|款|件|只|把|台)|这个|开头|上面|"
                           r"一开始|最早|最初|第一件|第一个|最开始|原先|前面|先前|上一件|上一个|最近|最后")
RECORDING_MEASURE = re.compile(r"量(?:出来|到|了|得|完)|称(?:出来|到|了|得|完)|测(?:出来|到|了|得|完)|秤显示|实测|读数")
REPLACES_MEASURE = re.compile(r"改为|改成|更正|重算|重新(?:核|测|算|量|称)|加到|倒到|放到|现在(?:一共|实测|总共|是)|再核一下")
DELTA_SIGN = re.compile(
    rf"(?P<add>(?:再|又)(?:(?:往|给|在)(?:同一(?:[个只件批份])?|原来那[个只件])"
    rf"[^，,。；;!?！？]{{1,5}}?)?(?:添|加(?!到)|增加|补加|倒|放)|(?:增加|延长|多加|加了|添了))"
    rf"(?:了|上|入|进去)?\s*(?={NUMBER}|半)|"
    rf"(?P<remove>(?:再|又)(?:减|少|拿掉|取出|移走|倒掉|舀出)|"
    rf"(?:减去?|减少|缩短|少了|移走|取走|拿掉|移除|倒掉))(?:了)?\s*(?={NUMBER}|半)"
)
DELTA_NON_TOTAL = re.compile(
    r"(?:各自|分别|轮流|单独|分开|一端|一边|单点|一只脚|边角|踩|改到|换箱|另一批|另一件|"
    r"型号和|不一样|不再|不要|并非|(?:不|没)(?:再|又|加|减|倒|称))"
)
TOTAL_REPLACEMENT = re.compile(
    r"(?:实际|现在|改成|改为|最后)?(?:一共|总共|新总量|加完(?:后)?(?:总共|一共))(?:是|为|有)?|"
    rf"(?:现在(?:是|为)|(?:更正|修改)(?:为|成)|改(?:为|成))(?:\s*)(?={NUMBER}|半)"
)
KEPT_OPERAND = re.compile(r"^(?:刚才|原先|原来|之前)(?:的)?(?:那(?:个|一笔)|那个数|这个数)?[^，,。；;]{0,48}(?:保留|照旧|不变|不动)\s*$")
PUBLISHED_RATING = re.compile(r"(?:额定|在册|标称|参数表|规格卡|(?:商家|客服|卖家|厂家)(?:说|给|报|写)|商品说明|写的上限)")
CLAUSE_BOUNDARY = re.compile(r"[,，。！？?!；;]+")
REFERENCE_QUERY = re.compile(r"刚才(?:的|那个|这|问题)?|同一款|还是(?:这|那)款|也(?:想|要)(?:知道|核对)|再问(?:一个|个|一下)|"
                             r"(?:这|那)(?:个|款|件|台|把|只|套)(?:的|也)|它(?:的|本身|本体)")
SPEC_REQUEST = re.compile(r"给我(?:一下|一份|个数)|(?:提供|列出|说下|说一下|报一下|查一下|发我)(?:它|这|那|一下|一份|$)|"
                          r"(?:麻烦|帮我|请)?(?:再报|再说|再听|报给我听|告诉我|核对一下|确认一下|顺(?:便)?一下|想知道|想了解)")
RETURN_BY_REFERENCE = re.compile(r"^(?:(?:我)?只(?:还)?(?:想|要)(?:确认|问|看|知道)|"
                                 r"(?:我)?(?:还想|想|要)?再(?:听|确认|问|看))\s*(?:一下)?\s*(?:它|刚才|刚刚|前面|那款|那件)")
BUSINESS_TOPIC = re.compile(r"退款|退换|售后|物流|运单|发货|付款|实付|订单|发票|库存|保修|质保|延保")
DIFFERENT_OBJECT = re.compile(
    r"(?:换|改用|改成|给|为|换了)(?:个人|种东西|其他|不同|另[一个]|我(?:爸|妈|哥|弟|姐)|别人)|"
    r"(?:别家|其他店|另一家|另一品牌|不同牌子)(?:的|买|找|拿|款)|"
    r"(?:换了|换成|改用|改换)(?:一[个只件箱袋批份]|另[一只箱袋]|新的|另样)|"
    r"(?:另[一只个件箱包]|换了.{0,5})(?:箱子|物品|容器|载荷)|"
    r"(?:是|指|对应)(?:别的|其他|另一[个件只份批]?)(?:一?[箱包袋桶瓶杯盒]|载荷|样品|货物|物品)"
)
OBJECT_REMOVED = re.compile(
    r"(?:箱子|盒子|物件|样品|载荷|重物|里面的水|原来的那[个件只]).{0,10}"
    r"(?:挪走|移走|搬走|撤走|取走|拿走|倒掉了|换掉了)"
)
BUSINESS_OR_DIFFERENT_OBJECT = re.compile(rf"{BUSINESS_TOPIC.pattern}|{DIFFERENT_OBJECT.pattern}")
WITHDRAW_REQUEST = re.compile(
    r"(?:这|那)(?:个|款|件|台|把|只|套|壶|凳|一轮).{0,8}(?:取消|作废|不要查|不用查|划掉|不选了)|"
    r"(?:刚才|之前|上(?:一)?轮).{0,12}(?:取消|作废|划掉|不算了)|"
    r"(?:取消|撤回|划掉)(?:刚才|之前|上(?:一)?轮|这次|那次)"
)


@dataclass(frozen=True)
class Scope:
    product: str
    variant: str


@dataclass(frozen=True)
class RequestFrame:
    scope: Scope
    field: str
    decision: str
    operand: Quantity | None = None
    operand_switched: bool = False


@dataclass(frozen=True)
class ReturnRequest:
    which: str
    reference: str
    question: str


@dataclass
class Dialogue:
    active: Scope | None = None
    first: Scope | None = None
    recent: Scope | None = None
    request: RequestFrame | None = None
    scopes: set[Scope] = field(default_factory=set)
    assembly_history: dict[Scope, tuple[str, ...]] = field(default_factory=dict)

    def bind(self, scope, request):
        self.active = self.recent = scope
        self.scopes.add(scope)
        if self.first is None:
            self.first = scope
        self.request = request

    def assembly_changed(self, statement):
        self.assembly_history[self.active] = (*self.assembly_history.get(self.active, ()), statement)
        if not self.request or self.request.decision != "check_limit" or self.request.operand is None:
            self.request = None

    @property
    def assembly_context(self):
        return self.assembly_context_for(self.active)

    def assembly_context_for(self, scope):
        if statements := self.assembly_history.get(scope):
            return scope, "。".join(statements)
        return None

    def interrupt(self, *, cancel=False):
        self.active = None
        self.request = None
        if cancel:
            self.first = self.recent = None
            self.scopes.clear()
            self.assembly_history.clear()

    def return_scope(self, which, candidates):
        if which == "first":
            return self.first if self.first in candidates else None
        if which == "recent":
            return self.recent if self.recent in candidates else None
        if which == "unique" and len(candidates) == 1:
            return next(iter(candidates))
        return None


def is_acknowledgement(text):
    if re.search(r"[？?]|几(?:斤|克|升)|多少|能否|能不能|帮我查|改问|换成|"
                 r"(?:不要|不看|不用|不问)(?:这|那)(?:件|款|个|台)", text):
        return False
    trimmed = text.rstrip(" ，,。！!；;")
    trimmed = re.sub(r"[,，]\s*(?:这句|这条|这句话)(?:不用|不必|无需)回复$", "", trimmed)
    clauses = [part.strip() for part in re.split(r"[，,]+", trimmed) if part.strip()]
    return bool(ACKNOWLEDGEMENT.fullmatch(trimmed)
                or clauses and all(ACKNOWLEDGEMENT.fullmatch(part) for part in clauses))


def return_request(text):
    text = ACKNOWLEDGED_TOPIC.sub("", text, count=1)
    picked = PICKED_RETURN.match(text)
    if picked and not BUSINESS_TOPIC.search(picked["where"]):
        return ReturnRequest("unique", picked["where"], text[picked.end():])
    match = RESUME.match(text)
    if match and RESUME_TARGET.search(match["where"]) and not BUSINESS_TOPIC.search(match["where"]):
        where = match["where"]
        if EXCLUDED_TARGET.search(where):
            return ReturnRequest("excluded", where, text[match.end():])
        which = "first" if EARLIEST.search(where) else "recent" if LATEST.search(where) else "unique"
        return ReturnRequest(which, where, text[match.end():])
    return None


def _exact_operand(text, units):
    amount = quantities_for_limit(text, units)
    return amount if amount is not None and amount.kind == "point" else None


def changed_total(text, units):
    candidates = []
    for clause in CLAUSE_BOUNDARY.split(text):
        if PUBLISHED_RATING.search(clause) or DIFFERENT_OBJECT.search(clause):
            continue
        for marker in TOTAL_REPLACEMENT.finditer(clause):
            candidates.append(_exact_operand(clause[marker.end():], units))
    return candidates[0] if len(candidates) == 1 else None


def delta_operand(text, previous, units, canonical_unit):
    """Update one validated point measurement using explicitly signed buyer input."""
    if previous is None or previous.kind != "point" or DELTA_NON_TOTAL.search(text):
        return None
    changes = list(DELTA_SIGN.finditer(text))
    if len(changes) != 1:
        return None
    change = changes[0]
    prefix = re.sub(r"(?:[,，。；;]|^)(?:我|我们)\s*$", "", text[:change.start()]).rstrip(" ，,。；;")
    if PUBLISHED_RATING.search(prefix):
        return None
    retained = _exact_operand(prefix, units)
    if mentions_explicit_quantity(prefix, units) and (
            retained is None or not KEPT_OPERAND.fullmatch(prefix) or retained.lower != previous.lower):
        return None
    change_tail, *qualifiers = CLAUSE_BOUNDARY.split(text[change.end():])
    if any(mentions_explicit_quantity(clause, units) and not PUBLISHED_RATING.search(clause)
           for clause in qualifiers):
        return None
    amount = _exact_operand(change_tail, units)
    if amount is None:
        return None
    subtract = bool(change["remove"])
    total = previous.lower - amount.lower if subtract else previous.lower + amount.lower
    if total < 0:
        return None
    converted = total / Fraction(str(units[canonical_unit]))
    baseline = previous.label.split("（", 1)[0]
    label = f"{decimal_label(converted)}{canonical_unit}（{baseline} {'−' if subtract else '+'} {amount.label}）"
    return Quantity(label, total, total, "point")


def decimal_label(value):
    # Quantities in commerce have finite decimal conversions except e.g. 1 second in minutes.
    denominator = value.denominator
    scale = 0
    while denominator > 1 and (denominator % 2 == 0 or denominator % 5 == 0):
        denominator //= 2 if denominator % 2 == 0 else 5
        scale += 1
    if denominator != 1:
        return str(value)
    scaled = str(value.numerator * 10 ** scale // value.denominator).zfill(scale + 1)
    return (scaled[:-scale] + "." + scaled[-scale:]).rstrip("0").rstrip(".") if scale else scaled

