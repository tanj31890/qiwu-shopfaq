"""Parse only explicit measurements for comparisons with a published upper limit."""

from dataclasses import dataclass
from fractions import Fraction
import re

from product_guidance import number
from spec_intent import CONTAINERS, EXPLICIT_ADD, INDIVIDUAL, NUMBER, measurement_pattern, measurement_values


UNITS = {
    "load_limit": {"千克": 1, "公斤": 1, "斤": ".5", "kg": 1, "克": ".001", "g": ".001", "两": ".05",
                   "磅": ".45359237", "lb": ".45359237", "lbs": ".45359237"},
    "fill_limit": {"毫升": 1, "ml": 1, "厘升": 10, "cl": 10, "分升": 100, "dl": 100,
                   "升": 1000, "公升": 1000, "l": 1000,
                   "立方厘米": 1, "cm3": 1, "cc": 1, "立方分米": 1000, "dm3": 1000,
                   "立方米": 1000000, "m3": 1000000},
    "fit_limit": {"厘米": 1, "公分": 1, "cm": 1, "毫米": ".1", "mm": ".1", "米": 100, "m": 100,
                  "分米": 10, "dm": 10, "英寸": "2.54", "in": "2.54"},
    "time_limit": {"分钟": 1, "分": 1, "min": 1, "小时": 60, "时": 60, "h": 60, "秒": "1/60", "s": "1/60"},
}


@dataclass(frozen=True)
class Quantity:
    label: str
    lower: Fraction
    upper: Fraction | None
    kind: str
    lower_open: bool = False

    def within(self, limit):
        """An interval that crosses the published limit cannot be decided."""
        if self.upper is not None and self.upper <= limit:
            return True
        if self.lower > limit or self.lower_open and self.lower == limit:
            return False
        return None


INTERVAL_CONNECTOR = r"(?:到|至|~|～|–|—|－|-)"
COMPOUND_CONTEXT = re.compile(r"各(?:装|是|有|重)|分别|加上|另有|合计|相加|每[件杯瓶箱]|[+＋]")
RAW_VALUE = rf"(?:{NUMBER}|半)"
APPROXIMATE_VALUE = re.compile(rf"(?:大概|大约|估计|差不多|约莫|将近|大致|约)(?:是|有|重|宽|长|为)?\s*{RAW_VALUE}")
UPPER_BOUND = r"不超过|不大于|至多|小于|不到|[<≤]"
LOWER_BOUND = r"不小于|不低于|至少|大于|超过|多于|[>≥]"
BOUND_OPERATOR = rf"(?:{UPPER_BOUND}|{LOWER_BOUND})"
INTERROGATIVE = re.compile(r"(?:是否|能否|会不会|会|能不能|能|有没有|是否已经)\s*$")
AGGREGATE_USE = re.compile(
    rf"{EXPLICIT_ADD.pattern}|合计|总共|合(?:在一起|起来|到一起)|(?:都|一起|全都|全部|一并)(?:要|会|准备)?"
    r"(?:一起)?(?:倒|盛|灌|装|放)(?:进|入|到)|(?:总和|总量)能"
)
PARTICIPANT = re.compile(
    rf"^(?:(?:另(?:外|有|一)|还有|以及|和|再(?:加|倒|放|盛|灌)|加上)\s*|"
    rf"(?:第{NUMBER}|{NUMBER})[{CONTAINERS}]|一[{CONTAINERS}])"
)
GROUP_BOUNDARY = re.compile(
    rf"[，,。；;？！!?]+|(?=(?:再(?:加|倒|放|盛|灌)|加上|另有|还有|以及|和(?:第|(?={RAW_VALUE}))))"
)
UNMEASURED_PARTICIPANT = re.compile(r"没(?:有)?(?:量|测|称)|未(?:量|测|称)|未知|不清楚|不确定")
PARTICIPANT_CONTINUATION = re.compile(r"^(?:还|也|同一份|同一杯|它|这(?:一)?份|这(?:一)?杯)")
ANY_MEASUREMENT = measurement_pattern(dict.fromkeys(unit for group in UNITS.values() for unit in group))

# A named member is identified by its head noun and its distinguishing label.
# The descriptive prefix is open so new labels do not require catalog changes.
MEMBER_NOUN = rf"(?:[{CONTAINERS}]|糖浆|饮料|液体|汁|茶|汤|奶|水)"
MEMBER_NAME = rf"(?:第{NUMBER}|[a-z0-9][a-z0-9-]{{0,10}}|[\u3400-\u9fff]{{1,8}}?){MEMBER_NOUN}"
MEMBER_LIST = rf"{MEMBER_NAME}(?:\s*(?:和|与|及|以及|、|\+|＋)\s*{MEMBER_NAME})+"
MEMBER_START = re.compile(
    rf"^(?:(?:假设|假定|如果|假如|手头的?|我手上的?|另有|还有|另外|分别是)\s*)*"
    rf"(?P<name>{MEMBER_NAME})(?=(?:的|重|净|含|装|容|测|量|实|称|有|还|未|没有|没|只|体积|标称|额定|是|为|"
    rf"大约|大概|估|假|不|我|现在|之前|原先|刚才|[:：]|\s|{RAW_VALUE}|$))"
)
MEMBER_SELECTION = re.compile(
    rf"^(?:(?:本次|这次|实际|现在|最终|今天|我|准备|打算|要|只|仅|就|选取|取|选择|选|用|拿|"
    rf"放|加入|倒入|倒|算|计算|把|将|让)\s*)*(?P<list>{MEMBER_LIST})"
    r"(?=\s*(?:$|这|那|一|同|合|加|都|全|倒|放|装|混|均|平|叠|总))"
)
SINGLE_SELECTION = re.compile(
    rf"^(?:(?:本次|这次|实际|现在|最终|今天|我|准备|打算|要)\s*)*(?:只|仅)(?:把|将|选取|取|选择|选|"
    rf"用|拿|放|加入|倒入|倒|算|计算)\s*(?P<list>{MEMBER_NAME})(?=\s*(?:$|倒|放|装|盛|均|平))"
)
MEMBER_JOIN = re.compile(r"\s*(?:以及|和|与|及|、|\+|＋)\s*")
EXCLUDED_MEMBER = re.compile(rf"^(?P<name>{MEMBER_NAME})(?:这次|本次|另外)?(?:不(?:再)?(?:参与|倒|加|用|放|算)|"
                             r"排除|除外|留作他用|放一旁|留在一旁)")
MEMBER_COUNT = re.compile(
    rf"(?<!第)(?P<side>前|后)?(?P<count>{NUMBER})(?P<noun>[{CONTAINERS}])(?:液体|东西)?"
    r"(?=\s*(?:实际|一共|总共|全用|全放|都要|合计|加起来|一起|一并|同时|全都|都倒|都放|都装))"
)
MEMBER_CONTINUATION = re.compile(
    r"^(?:也|还|另测|并且|并|它的?|同一(?:份|杯|瓶|件))?(?:体积|容积|净重|重量|质量|容量|"
    r"用(?:尺子|秤|量杯|量筒)|在秤上|上秤|实际|实测|实称|实量|称[出得了]|量[出得了]|测[出得了])"
)
MISSING_CONTINUATION = re.compile(r"^(?:本次|这次|现在|目前|我|还|也)*(?:没(?:有)?|未)(?:量|测|称)")
GROUP_OPERATION = re.compile(r"(?:一起|一并|同时)(?:均匀|平稳)?(?:平摆|平放|平铺|摆|叠|放|倒|装|混)|一共|总量|总重")
ASSUMPTION = re.compile(r"假设|假定|假如|如果")
UNCONFIRMED = re.compile(r"示例|举例|估计|估算|推测|也许|可能是|猜的|猜测|猜想|不确定|没确认|之前|原先|上次")
OBSERVED_MEMBER = re.compile(r"实[测量称读]|(?:我|重新|刚才|现在)(?:自己)?(?:称|测|量|读)(?:得|出|到|过|了)?")
ASKS_SCENARIO = re.compile(r"(?:按|按照|照|如果是)(?:这|上述|前述|该)(?:个|种|些)?(?:假设|假定|设想|数(?:字|值))")
GENERIC_MEMBER = re.compile(rf"^(?:{NUMBER}|前{NUMBER}|后{NUMBER}|另(?:外|有)?一?|还(?:有)?一?|"
                            r"这一?|那一?|每一?|同一?|一共|合计|总共|共)$")
GROUP_HEAD = re.compile(
    rf"^(?:(?:我(?:们)?(?:手头|手上|这里)?|手头|现在|本次)?(?:有|准备了)|另有|还有|另外|另加|加上|再(?:加|放|倒))?"
    rf"\s*(?P<count>{NUMBER})\s*(?P<noun>[{CONTAINERS}])"
)
COUNTED_GROUP = re.compile(rf"{GROUP_HEAD.pattern}(?:每|各)")
GROUP_SUM = re.compile(r"总共|一共|加起来|合计|总重|总量|总体积|共(?:有|装|重|计)?")
GROUP_COMBINED_READING = re.compile(
    r"(?:合(?:在一起|起来|到一起)|合并(?:后|起来)?)(?:后)?(?:得(?:到)?|是|为|有|称得|量得)?\s*$"
)
GROUP_EACH = re.compile(rf"(?:每一?|单|[/／]\s*)(?P<noun>[{CONTAINERS}])|各(?:自)?")
GROUP_RESPECTIVE = re.compile(r"^\s*(?:分别|依次)")
READING_JOIN = re.compile(r"\s*(?:和|与|及|以及|、|[,，])\s*")
READING_CONTINUATION = re.compile(rf"^(?:和|与|及|以及|、)\s*{RAW_VALUE}")
GROUP_EXCLUDED = re.compile(r"仅供(?:参考|对照)|只作(?:对照|参考)|不(?:倒进去|放进去|参与|计入|算入|加入本次)")
ADDITIONAL_VALUE = re.compile(rf"^(?:另外?|另有|还有|再(?:加|倒|放)|加上|和)\s*(?:{NUMBER}|半)")
EXTRA_MEMBER = re.compile(r"^(?:再(?:加|倒|放)|另加|加上|(?:另有|还有)\s*(?=[0-9半]))")
UNMEASURED_OBJECT = re.compile(rf"^(?:另有|还有|以及|和|再(?:加|倒|放)|加上)(?:另外?|另)?(?:{NUMBER})?[{CONTAINERS}]")
MISSING_IN_DIMENSION = {
    "load_limit": re.compile(r"重(?:量)?|质量|净重|称重"),
    "fill_limit": re.compile(r"体积|容量|容积|液量|毫升数"),
}


@dataclass(frozen=True)
class MemberTotal:
    amount: Quantity | None
    omitted_spans: tuple = ()


def member_total(text, projected, field, *, collective=False):
    """Bind a requested set to named records before doing dimension-specific arithmetic.

    Offsets refer to the normalized source. The projected text has its reported,
    stale and unrelated numerical spans blanked by the operand resolver.
    """
    if len(text) != len(projected) or INDIVIDUAL.search(text):
        return None
    records = {}
    active = None
    selection = None
    counts = []
    unbound = []
    excluded = set()
    extras = []
    for segment in re.finditer(r"[^，,。；;？！!?]+", text):
        fragment = segment[0].strip()
        start, end = segment.span()
        if exclude := EXCLUDED_MEMBER.match(fragment):
            excluded.add(exclude["name"])
            active = None
            continue
        if selected := MEMBER_SELECTION.match(fragment) or SINGLE_SELECTION.match(fragment):
            names = MEMBER_JOIN.split(selected["list"])
            # Two independent operations or a repeated name have no unique total.
            if (selection is not None or len(names) != len(set(names))
                    or ANY_MEASUREMENT.search(fragment[selected.end():])):
                return MemberTotal(None)
            selection = names
            active = None
            continue
        if (count := MEMBER_COUNT.search(fragment)) and not ANY_MEASUREMENT.search(fragment[count.end():]):
            counts.append((count["side"], number(count["count"]), count["noun"]))
            active = None
            if not ANY_MEASUREMENT.search(fragment):
                continue
        if EXTRA_MEMBER.match(fragment) and ANY_MEASUREMENT.search(fragment):
            extras.append((start, end))
            active = None
            continue
        declared = None
        if not (GROUP_HEAD.fullmatch(fragment) or COUNTED_GROUP.match(fragment)
                or AGGREGATE_USE.search(fragment) or GROUP_OPERATION.search(fragment)):
            declared = MEMBER_START.match(fragment)
        if declared:
            name = declared["name"]
            noun = re.search(MEMBER_NOUN + "$", name)[0]
            if not GENERIC_MEMBER.fullmatch(name[:-len(noun)]):
                active = name
                records.setdefault(active, []).append((start, end))
                continue
        if active and (MEMBER_CONTINUATION.match(fragment) or MISSING_CONTINUATION.match(fragment)):
            records[active].append((start, end))
        else:
            if ANY_MEASUREMENT.search(projected[start:end]) or UNMEASURED_OBJECT.match(fragment):
                unbound.append(fragment)
            active = None
    if not records or len(records) < 2 and not (selection or counts):
        return None
    if not (collective or AGGREGATE_USE.search(text) or GROUP_OPERATION.search(text) or selection or counts):
        return None
    if unbound:
        return MemberTotal(None)
    names = _selected_members(records, selection, counts, excluded)
    if not names:
        return MemberTotal(None)
    omitted = [span for name, spans in records.items() if name not in names for span in spans]
    members = [records[name] for name in names] + [[extra] for extra in extras]
    scenario = bool(ASKS_SCENARIO.search(text))
    amounts = [_current_member_value(spans, text, projected, field, scenario, omitted) for spans in members]
    if any(amount is None for amount in amounts):
        return MemberTotal(None)
    total = sum(amount.lower for amount in amounts)
    label = " + ".join(amount.label for amount in amounts)
    return MemberTotal(Quantity(label, total, total, "point"), tuple(omitted))


def _selected_members(records, selection, counts, excluded):
    if not excluded.issubset(records) or selection and excluded.intersection(selection):
        return None
    names = [name for name in records if name not in excluded] if selection is None else selection
    for side, count, noun in counts:
        if not (1 <= count <= 1000) or int(count) != count:
            return None
        count = int(count)
        if side:
            if selection or excluded:
                return None
            # Ordinals are identities. The answer cannot depend on the order in
            # which a buyer happens to list them.
            ordinals = {}
            for name in records:
                ordinal = re.fullmatch(rf"第({NUMBER}){noun}", name)
                if not ordinal or int(number(ordinal[1])) != number(ordinal[1]):
                    return None
                position = int(number(ordinal[1]))
                if position in ordinals:
                    return None
                ordinals[position] = name
            positions = sorted(ordinals)
            if not positions or positions != list(range(1, len(positions) + 1)) or count > len(positions):
                return None
            names = [ordinals[i] for i in (positions[:count] if side == "前" else positions[-count:])]
        elif count != len(names) or (noun not in "份件个" and any(not name.endswith(noun) for name in names)):
            return None
    return names if all(name in records for name in names) else None


def _current_member_value(spans, text, projected, field, scenario, omitted):
    units = UNITS[field]
    other = "load_limit" if field == "fill_limit" else "fill_limit"
    usable = []
    uncertain = False
    for start, end in spans:
        source = text[start:end]
        missing = UNMEASURED_PARTICIPANT.search(source)
        if (missing and MISSING_IN_DIMENSION[other].search(source)
                and not MISSING_IN_DIMENSION[field].search(source) and not mentions_explicit_quantity(source, units)):
            omitted.append((start, end))
            continue
        if UNCONFIRMED.search(source) or missing or ASSUMPTION.search(source) and not scenario:
            usable.clear()
            uncertain = True
            continue
        excerpt = projected[start:end]
        if OBSERVED_MEMBER.search(source) and mentions_explicit_quantity(excerpt, units):
            uncertain = False
        usable.append(excerpt)
    amount = None if uncertain else quantities_for_limit("，".join(usable), units)
    return amount if amount and amount.kind == "point" else None


def _symbols(units):
    return "|".join(map(re.escape, sorted(units, key=lambda value: (-len(value), value))))


def _as_fraction(text, unit, units):
    numerator = Fraction(1, 2) if text == "半" else Fraction(number(text.replace("點", "点")))
    return numerator * Fraction(str(units[unit]))


def quantities_for_limit(text, units):
    """Return a single complete quantity or None if operation, quantity or bounds are ambiguous."""
    unit = _symbols(units)
    restatements = re.split(rf"(?:也就是|即为|即|折合|相当于|换算(?:为|成))\s*(?={RAW_VALUE})", text)
    if len(restatements) > 1:
        amounts = [quantities_for_limit(part, units) for part in restatements]
        first = amounts[0]
        return first if first and all(item and item.kind == first.kind == "point" and item.lower == first.lower
                                      for item in amounts) else None
    if (APPROXIMATE_VALUE.search(text) or re.search(r"分之|要么", text)
            or re.search(rf"(?:{unit})\s*(?:左右|上下|多一点|少一点)", text)):
        return None
    closed = re.compile(
        rf"(?<![a-z0-9.\-−])(?P<a>{RAW_VALUE})\s*(?P<ua>{unit})?\s*{INTERVAL_CONNECTOR}\s*"
        rf"(?P<b>{RAW_VALUE})\s*(?P<ub>{unit})(?![a-z0-9])"
    )
    intervals = list(closed.finditer(text))
    bounded = re.compile(rf"(?:(?P<operator>{BOUND_OPERATOR})\s*)?(?P<value>{RAW_VALUE})\s*"
                         rf"(?P<unit>{unit})(?![a-z0-9])(?P<direction>\s*(?:以上|以下))?")
    bounds = [m for m in bounded.finditer(text) if m["operator"] or m["direction"]]
    if intervals:
        if len(intervals) != 1 or COMPOUND_CONTEXT.search(text) or bounds:
            return None
        match = intervals[0]
        before = text[max(0, match.start() - 5):match.start()]
        if re.search(r"(?:负|零下|[-−–—])\s*$", before):
            return None
        if measurement_values(text[:match.start()] + "，" + text[match.end():], units):
            return None
        a = _as_fraction(match["a"], match["ua"] or match["ub"], units)
        b = _as_fraction(match["b"], match["ub"], units)
        return Quantity(match[0], a, b, "interval") if 0 < a <= b else None

    if bounds:
        if len(bounds) != 1 or COMPOUND_CONTEXT.search(text):
            return None
        match = bounds[0]
        if ((match["operator"] and match["direction"]) or INTERROGATIVE.search(text[:match.start()])
                or re.search(r"(?:负|零下|[-−–—])\s*$", text[max(0, match.start() - 5):match.start()])
                or measurement_values(text[:match.start()] + "，" + text[match.end():], units)):
            return None
        value = _as_fraction(match["value"], match["unit"], units)
        if value <= 0:
            return None
        operator = match["operator"] or match["direction"].strip()
        if operator == "以下" or re.fullmatch(UPPER_BOUND, operator):
            return Quantity(match[0], Fraction(0), value, "bound")
        return Quantity(match[0], value, None, "bound", lower_open=operator in {"大于", "超过", "多于", ">"})

    echo = re.search(rf"(?:装|盛|灌|放|倒|搬|扛|承)(?:得)?(?:完|下|进去|住|入)?(?:刚才的|这|那)"
                     rf"\s*(?P<value>{RAW_VALUE})\s*(?P<unit>{unit})(?![a-z])[^。；;!?！？]{{0,5}}[?？吗么呢]*\s*$", text)
    if echo and not EXPLICIT_ADD.search(text):
        declared = measurement_values(text[:echo.start()], units)
        if len(declared) == 1 and declared[0][1] == _as_fraction(echo["value"], echo["unit"], units):
            text = text[:echo.start()]
    values = measurement_values(text, units)
    if len(values) != 1 or values[0][1] <= 0:
        return None
    label, value = values[0]
    return Quantity(label, value, value, "point")


def mentions_explicit_quantity(text, units):
    if measurement_values(text, units):
        return True
    unit = _symbols(units)
    return bool(re.search(rf"{RAW_VALUE}\s*(?:{unit})?\s*{INTERVAL_CONNECTOR}\s*{RAW_VALUE}\s*(?:{unit})(?![a-z])", text))


def is_quantity_reply(text, units):
    unit = _symbols(units)
    prefix = r"(?:(?:实际|准确值|实测|我量的|我称的|刚量出来)(?:是|为)?|(?:目标|实际)?(?:宽|横宽|长|高|厚|重|体积|时长|时间)(?:是|为)?)?"
    body = rf"(?:{BOUND_OPERATOR})?\s*{RAW_VALUE}\s*(?:(?:{unit})?\s*{INTERVAL_CONNECTOR}\s*{RAW_VALUE}\s*)?(?:{unit})半?(?:以上|以下)?"
    return bool(re.fullmatch(rf"{prefix}\s*{body}\s*(?:整|这个数)?[，,。！!？?\s]*", text))


def _respective_readings(text, count, units):
    """Require one explicit, compatible, point reading per member of an anonymous group."""
    matches = list(measurement_pattern(units).finditer(text))
    if (len(matches) != count or len(list(ANY_MEASUREMENT.finditer(text))) != count
            or APPROXIMATE_VALUE.search(text) or text[matches[-1].end():].strip()
            or any(not READING_JOIN.fullmatch(text[left.end():right.start()])
                   for left, right in zip(matches, matches[1:]))):
        return None
    prefix = text[:matches[0].start()]
    if re.search(rf"{BOUND_OPERATOR}|负|零下|{RAW_VALUE}|[\-−–]", prefix):
        return None
    amounts = [quantities_for_limit(match[0], units) for match in matches]
    if any(amount is None or amount.kind != "point" for amount in amounts):
        return None
    total = sum(amount.lower for amount in amounts)
    return Quantity(" + ".join(amount.label for amount in amounts), total, total, "point")


def aggregate_quantity(text, units, *, collective=False):
    """Check that every stated contributor has an operand in the requested dimension."""
    if not (collective or AGGREGATE_USE.search(text)) or INDIVIDUAL.search(text):
        return False, None
    components = []
    fragments = [part.strip() for part in GROUP_BOUNDARY.split(text) if part.strip()]
    index = 0
    while index < len(fragments):
        fragment = fragments[index]
        index += 1
        head = GROUP_HEAD.match(fragment)
        if (head and head.end() == len(fragment) and index < len(fragments)
                and (GROUP_EACH.match(fragments[index]) or GROUP_RESPECTIVE.match(fragments[index]))):
            fragment += fragments[index]
            index += 1
        if head and GROUP_RESPECTIVE.match(fragment[head.end():]):
            while index < len(fragments) and READING_CONTINUATION.match(fragments[index]):
                fragment += fragments[index]
                index += 1
        if head and GROUP_EXCLUDED.search(fragment[head.end():]):
            continue
        has_measurement = bool(ANY_MEASUREMENT.search(fragment))
        introduces = head or PARTICIPANT.match(fragment)
        if (introduces and (has_measurement or UNMEASURED_PARTICIPANT.search(fragment)
                            or UNMEASURED_OBJECT.match(fragment)) or ADDITIONAL_VALUE.match(fragment)):
            components.append(fragment)
        elif has_measurement and not components:
            components.append(fragment)
        elif has_measurement and PARTICIPANT_CONTINUATION.match(fragment):
            components[-1] += "，" + fragment
    requested_counts = [count for fragment in fragments
                        if (count := MEMBER_COUNT.search(fragment))
                        and not ANY_MEASUREMENT.search(fragment[count.end():])]
    if not components:
        return False, None
    head = GROUP_HEAD.match(components[0])
    if len(components) == 1 and not requested_counts and not (head and number(head["count"]) > 1):
        return False, None
    # A group has a cardinality as well as a quantity. A number beside a
    # plural group needs an explicit per-member or whole-group basis.
    counts = []
    quantities = []
    for component in components:
        head = GROUP_HEAD.match(component)
        count = number(head["count"]) if head else 1
        if count < 1 or count > 1000 or int(count) != count:
            return True, None
        counts.append((int(count), head["noun"] if head else None))
        each = None
        if count > 1:
            basis = component[head.end():]
            if GROUP_RESPECTIVE.match(basis):
                quantities.append(_respective_readings(basis, int(count), units))
                continue
            each = GROUP_EACH.search(basis)
            first_measurement = ANY_MEASUREMENT.search(basis)
            total_basis = bool(GROUP_SUM.search(basis) or first_measurement
                               and GROUP_COMBINED_READING.search(basis[:first_measurement.start()]))
            if (total_basis == bool(each)
                    or each and each["noun"] and each["noun"] != head["noun"]):
                return True, None
        quantity = quantities_for_limit(basis if each else component + "，合计", units)
        if each and quantity and quantity.kind == "point":
            total = quantity.lower * int(count)
            quantity = Quantity(f"{head['count']}{head['noun']} × {quantity.label}", total, total, "point")
        quantities.append(quantity)
    for request in requested_counts:
        if (request["side"] or number(request["count"]) != sum(n for n, _ in counts)
                or request["noun"] not in "份件个" and any(noun and noun != request["noun"] for _, noun in counts)):
            return True, None
    if any(quantity is None or quantity.kind != "point" for quantity in quantities):
        return True, None
    total = sum(quantity.lower for quantity in quantities)
    label = " + ".join(quantity.label for quantity in quantities)
    return True, Quantity(label, total, total, "point")

