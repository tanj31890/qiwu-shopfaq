"""Admit a physical use request against an identified product's limit contracts."""

from dataclasses import dataclass
import re
from product_guidance import number

from spec_intent import NUMBER, measurement_pattern
from spec_quantities import Quantity, UNCONFIRMED, UNITS, quantities_for_limit
from spec_operands import OBJECT_KIND
from spec_semantics import DECK, KNOWN_ENTRY


# These are roles in the stated operation. A unit or a product's name on its
# own does not establish which object receives a load, a liquid or an insert.
OPERATIONS = {
    "fill_limit": re.compile(r"(?:倒|灌|盛|装|汇|注|混)(?:在)?(?:进|入|到)|(?:倒|灌|盛|混)在一起|"
                             r"(?:一起|同时|一并)(?:倒|灌|盛)|(?:液体|水量|液量|体积).{0,7}(?:合计|总量)"),
    "load_limit": re.compile(rf"(?:平放|平铺|平摆|均匀(?:放|摆|压|搁))|(?:承担|承托|承载|承受)(?:重量|载荷)|"
                             rf"(?:放|摆|搁|压)(?:到|在).{{0,8}}(?:{DECK}|凳面|椅面|架面)"),
    "fit_limit": re.compile(rf"(?:塞|夹|插|收|放|装|推)(?:到|入|进).{{0,8}}{KNOWN_ENTRY}|"
                            rf"(?:横向|横宽|宽边|短边|长边).{{0,8}}(?:对齐|对着|贴着).{{0,4}}{KNOWN_ENTRY}"),
    "time_limit": re.compile(r"(?:设置|设定|启动|开)(?:一轮|单次|一次)?(?:定时|计时|倒数)|"
                             r"(?:定时|计时|倒计时|倒数)(?:一轮|单次|一次)?|单次设"),
}
DIMENSIONS = {field: measurement_pattern(units) for field, units in UNITS.items()}
CLAUSE = re.compile(r"[^，,。；;！？!?]+")
EVALUATION = re.compile(
    r"(?:够不够(?:用)?|够用|够了|够吗|够么|够不|合不合适|合适吗|行得通|行吗|可行|有余(?:量|地)|"
    r"有没(?:有)?余(?:量|地)|吃得消|吃不吃得消|撑不撑得住|有没有超|超不超|超出|超过|溢不溢|"
    r"会满出来|会溢|在.{0,8}(?:范围|限度|上限)(?:内|里|以内)|"
    r"(?:分|拆成|拆开|拆分成)(?:两|几|多)[次趟回轮批]|(?:一[次趟回轮]|一口气).{0,5}(?:搞得?定|完成|处理完))"
    r"(?:了|的|呀|吗|嘛|么|呢|吧|不|没有|的样子|还是不够)?\s*$"
)
REQUEST = re.compile(r"[?？]|[吗么嘛呢]|够不够|合不合适|吃不吃|超不超|溢不溢|要不要|用不用|"
                     r"需不需要|是否|有没有|判断|核对|核一下")
FOREIGN_SCOPE = re.compile(r"(?:另(?:一|外一)|别的|隔壁的)(?:只|个|把|件|台)?(?:壶|瓶|桶|杯|架|凳|柜|钟|夹|槽)"
                          r"|(?:示范|演示|视频|例子|照片)(?:里|中|上)(?:面)?")
COLLECTIVE = re.compile(r"(?:把|将|让)(?:它们|这些|那几[份件杯箱])|(?:一起|全部|同时|一并)(?:均匀|平稳)?(?:放|摆|倒|灌|盛|平放|平铺)")
RECEIVER = {
    "fill_limit": r"(?:量?杯|水?壶|桶|瓶|罐|容器)",
    "load_limit": r"(?:凳子?|架子?|推车|台面|托盘|承重面)",
    "fit_limit": r"(?:画?框|夹(?:子|口)?|套(?:子|口)?|槽(?:口)?|袋口)",
    "time_limit": r"(?:[\u3400-\u9fff]{0,3}钟|计时器|定时器)",
}
INSERT_IN = rf"(?:{KNOWN_ENTRY}|{RECEIVER['fit_limit']}(?:里|内|中))"
OPERATIONS["fit_limit"] = re.compile(
    rf"{OPERATIONS['fit_limit'].pattern}|(?:插|塞|夹|放|推|滑)(?:入|到|进).{{0,8}}{INSERT_IN}|"
    rf"(?:往|朝|向).{{0,5}}{INSERT_IN}.{{0,5}}(?:插|塞|夹|放|推|滑)"
)
ONE_RUN = re.compile(r"(?:一轮|一场|一趟|一局|单次)[^，,。！？!?；;]{0,12}(?:连续|持续|不间断)|"
                     r"(?:计时|计数|倒数).{0,6}(?:不(?:间断|中断|重启|重设|归零))|"
                     r"(?:中间|全程)(?:不|没有)(?:重新计|重启|重设|归零)")
OPERATIONS["time_limit"] = re.compile(rf"{OPERATIONS['time_limit'].pattern}|{ONE_RUN.pattern}")
PREFIX = r"(?:还|都|能否|能不能|能|会不会|会|是否|可以|可否|到底|究竟)*"
ARGUMENT = r"(?:(?:这|那)(?:一|两|几)?(?:些|堆|批|份|杯|箱|组|摞|整轮)(?:东西|货|水|样品)?|下去)?"
POLAR_END = rf"{ARGUMENT}(?:了|不|没|吧|吗|嘛|么|呢|呀|啊)*\s*$"
# A result predicate is typed by its grammatical complement. Its subject can
# be implicit or a deictic receiver. A new unrelated subject cannot authorize
# an earlier operation. No fixed whole question is required.
OUTCOMES = {
    "fill_limit": rf"{PREFIX}(?:(?:接|收|盛|灌|装|容)(?:得|不)?(?:完|下|进)|(?:溢|漫|冒)(?:不(?:溢|漫|冒))?(?:出(?:来|去)?|到外面))",
    "load_limit": rf"{PREFIX}(?:(?:托|撑|顶|承|扛|支)(?:得|不)?(?:住|动)|吃(?:得|不)消)",
    "fit_limit": rf"{PREFIX}(?:卡不卡|卡(?:住|着)|(?:塞|插|滑|推|夹)(?:得|不)(?:进(?:去)?|下|住))",
    "time_limit": rf"{PREFIX}(?:撑|陪|跑|走|跟|数|计|维持|覆盖)(?:得|不)?(?:完|到|满|住)"
                  r"(?:(?:这|那|本)?(?:一|整)?(?:轮|场|趟|程|段)(?:结束|终点|最后|末尾)?|结束|最后|全程)?",
}
OUTCOMES = {field: re.compile(pattern + POLAR_END) for field, pattern in OUTCOMES.items()}
POLAR = re.compile(r"[?？吗么嘛呢吧]|能否|能不能|会不会|是否|(.)不\1")
RECEIVER_PREFIX = {field: re.compile(
    rf"(?:(?:那么|请问|那|这回|这次|本次|按这样|这样|这一|这个|这只|这台|这款|这把|该|整只|整个|整轮|全程|边上|边缘|开口|还能|还能不能|能|会|到底)\s*)*"
    rf"(?:{noun})?\s*$"
) for field, noun in RECEIVER.items()}
RESULT_VERB = re.compile(
    r"(?:装|盛|灌|收|夹|塞|放|推|插|搁|摆|撑|托|扛|承|走|数|跑)(?:得|不)(?:下|进|住|起|动|完|开)"
    r"(?:去|来|这一[次回批份]|这[些么多]|不|了)?[吗嘛么呢吧]?\s*$"
)
CHECK_COMMAND = re.compile(r"(?:麻烦|请|帮我)(?:你)?(?:核对|判断|核算|比较|核)(?:一?下)?"
                           r"(?:[上述这本当]次|这个|上述|一下)?(?:实际)?(?:总量|总重|摆法|用量|这次用法)?\s*$")
# A detached question can refer to the preceding setup or introduce a new
# subject. Only carry the setup across the boundary for the former.
REFERENCE_LEAD = re.compile(
    r"(?:那么|那|请问|麻烦|看看|看下|帮我|判断|核对|一下|到底|还|这个|这次|这批|这|么|样|个|种|用|做|按照|按|照|"
    r"安排|方案|摆法|用法|放法|装法|这次|一次|一回|一趟|搞定|的话|数值|量|总重|重量|横宽|"
    r"这批|全部|同时|一起|都|给我|需不需要|要不要|用不用|是否|有没有|会不会|能不能|是不是|"
    r"会|能|就|要|得|有|不|真的|仍然|实际|规格|上限|核算|来|看|算|照办|处理|[\s，,])"
)


@dataclass(frozen=True)
class ComparisonRequest:
    fields: tuple
    observed_dimensions: frozenset
    collective: bool

    @property
    def field(self):
        return self.fields[0] if len(self.fields) == 1 else None


def comparison_request(source, owned, contracts=UNITS):
    """Require a decision and an applicable, directed use. Preserve ambiguity."""
    clauses = CLAUSE.findall(source)
    if not clauses:
        return None
    tail = clauses[-1].strip()
    outcomes = {field for field, pattern in OUTCOMES.items() if POLAR.search(tail) or source.rstrip().endswith(("?", "？"))
                if (result := pattern.search(tail)) and (RECEIVER_PREFIX[field].fullmatch(tail[:result.start()])
                                                         or OPERATIONS[field].search(tail[:result.start()]))}
    judgment = CHECK_COMMAND.search(tail) or (EVALUATION.search(tail) or RESULT_VERB.search(tail)
                                             if REQUEST.search(source) else None)
    if not judgment and not outcomes:
        return None
    if (not outcomes and not any(pattern.search(tail) for pattern in OPERATIONS.values())
            and REFERENCE_LEAD.sub("", tail[:judgment.start()])):
        return None
    # Prefer an operation supplied by the buyer after a quoted/background use.
    actions = set()
    for clause in clauses:
        if FOREIGN_SCOPE.search(clause):
            continue
        actions.update(field for field, pattern in OPERATIONS.items() if pattern.search(clause))
    dimensions = frozenset(field for field, pattern in DIMENSIONS.items() if pattern.search(owned))
    if not dimensions and not any(pattern.search(source) for pattern in DIMENSIONS.values()):
        return None
    if outcomes:
        # A typed result resolves generic placement or transfer verbs, but a
        # verdict still needs an operation in scope and a supported contract.
        actions &= outcomes
    if not actions:
        if not any(FOREIGN_SCOPE.search(clause) and any(p.search(clause) for p in OPERATIONS.values()) for clause in clauses):
            return None
    # An insertion can share a generic transfer verb with a fill. An explicit
    # slot is a stronger receiver, even if the catalogue has no slot contract.
    if "fit_limit" in actions:
        actions.discard("fill_limit")
    eligible = tuple(sorted(actions.intersection(contracts)))
    joint = any((COLLECTIVE.search(clause) or re.search(r"(?:同时|一起|一并|都)(?:均匀|平稳)?(?:搁|摆|放|灌|塞|倒)", clause))
                and not FOREIGN_SCOPE.search(clause) for clause in clauses)
    return ComparisonRequest(eligible if actions == set(eligible) else (), dimensions, joint)


STAGE = re.compile(rf"^(?:(?:然后|接着|再|随后)\s*)?(?:第(?P<n>{NUMBER})|(?P<next>下一?|接下来的一?))"
                   r"(?:段|阶段|环节|节)(?:[活动发言计时比赛程序课程工作]{0,6})?")
SEPARATE_RUN = re.compile(r"(?<!不)(?<!没)(?<!未)(?:重启|重置|归零|重新计时|分开计时|单独计时)|"
                          r"或者|二选一|各自计时|分别计时|轮流选")
STAGE_COUNT = re.compile(rf"(?:一共|总共|总计|共计|共有|全程有|分成|分为)(?:有|是)?"
                         rf"(?P<n>{NUMBER})(?:个)?(?:阶段|环节|段|节)")
EXTRA_STAGE = re.compile(r"(?:另(?:外)?|还(?:要|有|得)|余下|剩下|再(?:加|留|有))[^，,；;。!?！？]{0,16}"
                         r"(?:阶段|环节|[一两三四五六七八九十\d]段|间歇|休息)")
FINAL_STAGE = r"(?:最后(?:的一|一个|一)?|末)(?:阶段|环节|段|节)"
STAGE_REFERENCE = re.compile(rf"第{NUMBER}(?:个)?(?:阶段|环节|段|节)|{FINAL_STAGE}")
FINAL_ONLY = re.compile(rf"(?:只|仅)(?:给|对|为){FINAL_STAGE}(?:单独)?(?:定时|计时|计数)|"
                        rf"(?:只|仅)(?:单独)?(?:计|算|定时|计时)(?:这次的)?{FINAL_STAGE}|"
                        rf"(?:只剩|仅剩)(?:下)?{FINAL_STAGE}[^，,。；;!?！？]{{0,8}}(?:要计时|需计时|需要计时)")


def timed_stages(source, owned):
    """Use one reading per consecutive stage only for an explicitly uninterrupted run."""
    clauses = CLAUSE.findall(source)
    if len(source) != len(owned):
        return True, None
    # Knowing only the final stage and timing only the final stage are different
    # requests. Historical durations do not belong in a remaining-stage check.
    if FINAL_ONLY.search(source):
        final_readings = []
        for clause in CLAUSE.finditer(source):
            if not re.search(FINAL_STAGE, clause[0]):
                continue
            local = owned[clause.start():clause.end()]
            if not DIMENSIONS["time_limit"].search(local):
                continue
            if (len(STAGE_REFERENCE.findall(clause[0])) != 1 or UNCONFIRMED.search(clause[0])
                    or SEPARATE_RUN.search(clause[0])):
                return True, None
            final_readings.append(quantities_for_limit(local, UNITS["time_limit"]))
        return True, final_readings[0] if len(final_readings) == 1 else None
    if not any(STAGE.match(clause.strip()) for clause in clauses):
        return bool(STAGE_REFERENCE.search(source)), None
    if not ONE_RUN.search(source) or SEPARATE_RUN.search(source):
        return True, None
    amounts = []
    for clause in CLAUSE.finditer(source):
        segment = clause[0].strip()
        marker = STAGE.match(segment)
        if not marker:
            if (DIMENSIONS["time_limit"].search(owned[clause.start():clause.end()])
                    or EXTRA_STAGE.search(segment)):
                return True, None
            continue
        position = len(amounts) + 1
        if marker["n"] and number(marker["n"]) != position or marker["next"] and position == 1:
            return True, None
        if UNCONFIRMED.search(segment):
            return True, None
        item = quantities_for_limit(owned[clause.start():clause.end()], UNITS["time_limit"])
        if not item or item.kind != "point" or " + " in item.label:
            return True, None
        amounts.append(item)
    totals = [number(match["n"]) for match in STAGE_COUNT.finditer(source)]
    if (not amounts or len(amounts) == 1 and not totals
            or any(count != len(amounts) for count in totals)):
        return True, None
    total = sum(item.lower for item in amounts)
    return True, Quantity(" + ".join(item.label for item in amounts), total, total, "point")


INSERT_OBJECT = rf"(?:包装|衬板|封套|{OBJECT_KIND})"
CHOSEN_INSERT = re.compile(
    rf"(?:只|仅)(?:(?:往|朝|向).{{0,8}}{INSERT_IN})?(?:塞|插|推|放)(?:进(?:去)?|入)?"
    rf"(?:这|那)?(?:一?[张份件块个])?(?P<payload>{INSERT_OBJECT})|"
    rf"(?:只|仅)(?:把|将)(?:这|那)?(?:一?[张份件块个])?(?P<front>{INSERT_OBJECT})(?:往|塞|插|推|放)"
)


def inserted_width(source, owned):
    """Match multiple width readings to the explicitly selected inserted object."""
    length = DIMENSIONS["fit_limit"]
    chosen = list(CHOSEN_INSERT.finditer(source))
    if not chosen:
        return False, None
    targets = {match["payload"] or match["front"] for match in chosen}
    if len(targets) != 1 or len(source) != len(owned):
        return True, None
    target, = targets
    readings = []
    for clause in CLAUSE.finditer(source):
        projected = owned[clause.start():clause.end()]
        amounts = list(length.finditer(projected))
        if not amounts:
            continue
        subjects = set(re.findall(INSERT_OBJECT, clause[0][:amounts[0].start()]))
        if not subjects and len(list(length.finditer(owned))) == 1:
            return False, None
        if len(subjects) != 1:
            return True, None
        if target in subjects:
            readings.append(quantities_for_limit(projected, UNITS["fit_limit"]))
    return True, readings[0] if len(readings) == 1 else None


def edition_text(text):
    """A batch used as the direct object of a physical result is cargo."""
    for field in ("load_limit", "fill_limit"):
        match = OUTCOMES[field].search(text.rstrip("?？。"))
        if match:
            return text[:match.start()] + re.sub(r"[这那](?:一)?批(?:货|水|样品)?", "", text[match.start():])
    return text
