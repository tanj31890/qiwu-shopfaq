"""Answer single-axis availability questions inside the selected product family."""

import re
from unicodedata import normalize

from bundle_consult import NUMBER, number
from quote_pack_scope import MEASURE, price_scope
from shopper_budget import AMOUNT, EXCLUDED, OUTSIDE, PREFIX_AMOUNT, SAFE_INTEGER, UNSURE, amount_cents, yuan
from shopper_quote import UNITS


AXES = {"颜色":"颜色", "配色":"颜色", "色号":"色号", "尺码":"尺码", "码数":"尺码",
        "鞋码":"尺码", "码":"尺码", "尺寸":"尺寸", "大小":"尺寸", "容量":"容量"}
AXIS = "(?:" + "|".join(AXES) + ")"
# A complete request must consist of a scope, an option question and availability.
# Matching the complete clauses keeps price, delivery and named options on their own routes.
FIXABLE = "(?:" + "|".join((*AXES, "色", "轴体", "类型", "版型", "款式", "材质", "布局")) + ")"
OTHER = r"(?:别的|其他的?|其它的?|另外的?)"
WHICH = r"(?:哪(?:几(?:个|种|款)?|些|个|种|款)?|什么)"
STOCK = r"(?:(?:还|都|是)?有(?:现货|货|库存)|(?:是)?现货|(?:能|可(?:以)?)买(?:到)?|买得到|能下单|在售)"
PRODUCT = r"(?:商品|产品|衣服|衬衫|鞋子?|杯子?|玩具|键盘|背包|项圈|水壶)"
# Recognize only complete availability utterances. Word order is flexible, but
# a named colour, numeric size, price constraint or a second intent cannot disappear.
PREFIX = re.compile(rf"^(?:这(?:个|款|件|双|条|套|种)?|同一?款|当前)?(?:{PRODUCT})?(?:的)?")
INQUIRY = re.compile(rf"{WHICH}|{OTHER}|列(?:出|给|一下)")
CUE = re.compile(STOCK)
WORD = re.compile(rf"{AXIS}|{OTHER}|{WHICH}|{STOCK}|这个|现在|目前|里面|里|"
                  r"我|也|可不可以|可以|想|要|能|还|都|可|有|没有|剩下|剩|列出|列给|列一下|一下|看|选|换到|换成|换|到|的|是|在|这|下|得")
KEEP = re.compile(
    rf"(?:(?:就按|按|保持|保留|固定|不换|不改)(?:现在|当前|原来)?(?:这个|这种|这款|的)?"
    rf"(?P<keep>{FIXABLE}(?:和{FIXABLE})*)"
    rf"|(?:同(?:一)?(?:个|种)?|相同(?:的)?)(?P<same>{FIXABLE})"
    rf"|(?:这个|当前|原)?(?P<unchanged>{FIXABLE})(?:不变|不换|不用改|不改|要一样|保持不变|照旧|还是这个)"
    rf"|(?:这个|当前|所选)(?P<current>{FIXABLE})的"
    rf"|在(?:这个|当前|所选)(?P<under>{FIXABLE})(?:下面|下))"
    r"(?:的情况下|的话|下)?"
)
CHANGE = re.compile(rf"(?:我)?(?:就|只)?(?:想)?换(?:成|到)?(?:{OTHER})?(?P<axis>{AXIS})")
INTRO = re.compile(r"^(?:你好|请问|麻烦问一下|我想问下)?(?:这(?:件|款|个|双|条|套)(?:已经)?(?:没有库存|没库存|没货|缺货|售罄|卖完|断货)了?)?")
COUNT_PREAMBLE = re.compile(
    rf"^(?:我)?(?:想|要|需要|打算|准备)?(?:购买|买|订|拿|下单)\s*(?P<count>{NUMBER})\s*(?:{UNITS})"
    r"(?:的话)?[，,]\s*(?P<query>.+)"
)
COUNT_SUFFIX = re.compile(
    rf"(?:够(?:我)?买|(?:能|可(?:以)?)(?:购买|买(?:到)?)|至少(?:还有|有|现货)?|(?:现货|库存)(?:至少|有|够)?)"
    rf"\s*(?P<count>{NUMBER})\s*(?:{UNITS})(?:的)?(?:现货|库存)?(?:吗|呢|么)?[?？。！!]?$"
)
REVISED_COUNT = re.compile(
    rf"(?:那(?:么)?|如果|要是)?(?:我)?(?:改成|改为|改买|换成|换买|想买|要买|买|要|选)?"
    rf"\s*(?P<count>{NUMBER})\s*(?:{UNITS})(?:的话)?"
    r"(?:还?(?:有(?:货|现货|库存)?|够)|够不够)?(?:吗|呢|么)?[?？。！!]*"
)
PRICE_REFERENCE = re.compile(
    r"(?:那|那么)(?:这个|那个|这款|那款)?(?:大概)?(?:多少钱|多少元|什么价|怎么卖)(?:呢|呀|啊)?[?？。！!]*"
)
EACH_OPTION = r"每(?:个|种|款)"
DISTRIBUTIVE = rf"(?:各(?:自)?|分别|{EACH_OPTION}(?:都)?)"
PRICE_ASK = r"(?:多少钱|多少元|什么价|怎么卖)"
OPTION_PRICE = re.compile(
    rf"(?:那|那么)?(?:刚才(?:列出|有货)?的)?"
    rf"(?:(?:(?P<each_option>{EACH_OPTION})|(?:这|那)(?:些|几(?:个|种|款)))"
    rf"(?:备选)?(?:(?P<axis>{AXIS})|规格)|"
    rf"(?:(?P<each_alternative>{EACH_OPTION})|这些|那些)?备选(?:规格|(?P<alternate_axis>{AXIS}))?|它们)"
    rf"[,， ]*(?P<before>{DISTRIBUTIVE})?\s*"
    rf"(?:(?:(?P<prior>按刚才(?:说)?的(?:数量|件数))|(?:买|按)?(?P<count>{NUMBER})\s*(?:{UNITS}))"
    rf"\s*(?:的话)?)?\s*(?P<after>{DISTRIBUTIVE})?"
    r"(?P<aggregate>一共|总共|合计)?(?:的)?(?P<price_label>单价|价格|售价)?(?:要|是|为)?"
    rf"(?:{PRICE_ASK}|(?P<bare_amount>多少))(?:呢|呀|啊)?[?？。！!]*"
)
PRICE_BOUNDARY = re.compile(r"[,;。?!]+|(?:以及|并且|并)(?=告诉|报|各|分别|每|这些|那些)|(?=各(?:自)?|分别|每(?:个|种|款))")
PRICE_INTRO = re.compile(r"^(?:再|也|顺便|同时)?(?:请)?(?:告诉我|说说|列一下|报一下)?\s*")
UNSCOPED_PRICE = re.compile(
    rf"(?:(?:(?:这|那)(?:些|几(?:个|种|款))|每(?:个|种|款))?(?:{AXIS}|备选(?:规格)?|规格)|"
    rf"{DISTRIBUTIVE}|(?:这些|那些)|(?:买|按)?(?={NUMBER}\s*(?:{UNITS}))|"
    r"(?=(?:的)?(?:单价|价格|售价)?(?:要|是|为)?(?:多少钱|多少元|什么价|怎么卖)$))"
    r".*(?:多少钱|多少元|什么价|怎么卖|价格(?:是|为)?多少|单价(?:是|为)?多少)(?:呢|呀|啊)?$"
)

COMPARISON_SCOPE = re.compile(
    rf"^(?:那么?)?(?:刚才(?:查到|列出|有货)?的?)?"
    rf"(?:(?:这|那)(?:些|几(?:个|种|款))|有货的|{WHICH})?"
    rf"(?:(?:备选)?(?P<axis>{AXIS})|备选(?:规格)?|规格|它们)"
    r"(?:当中|里面|之中|里|中)?[, ]*"
)
CHEAPEST = re.compile(r"最便宜|价格最低|单价最低|小计最低|总价最低")
CAP = re.compile(r"不超过|不高于|不多于|最多(?:花)?|预算|以内|以下|之内|低于|不到|小于")
UNIT_PRICE = re.compile(rf"单价|每(?P<unit>{MEASURE})")
TOTAL_PRICE = re.compile(r"小计|合计|总价|总共|一共|总预算")
STATED_COUNT = re.compile(rf"(?:买|购买|按|订)\s*(?P<count>{NUMBER})\s*(?P<unit>{MEASURE})(?!装)")
PRIOR_COUNT = re.compile(r"按刚才(?:报价|说|报)?的?(?:数量|件数|份数)")
COMPARE_WORD = re.compile(
    rf"{WHICH}|价格|标价|的|我|想|要|这次|现在|有|能|可(?:以)?|够|买|是|为|在|花|"
    r"满足|符合|筛选|比较|按|控制|挑|选|帮我|找|看|那(?:么)?|如果|的话|和|与|或|[\s,?。!?吗呢呀啊么]"
)
COMPARISON_CLARIFY = "请说明要筛选的商品标价，例如「单价不超过200元」或「买3件的小计不超过600元」。"
BARE_AMOUNT = re.compile(r"\d+(?:\.\d+)?")
NUMERIC_RESIDUE = re.compile(r"[\d.\s零一二两三四五六七八九十百千万左右上下约到至~+\-/或、]+")
FOREIGN_CURRENCY = re.compile(r"(?<![A-Z])(?:USD|HKD|JPY|EUR|GBP|AUD|CAD|SGD|KRW)(?![A-Z])", re.I)
STRICT_CAPS = ("低于", "不到", "小于")
REVISION_END = r"(?:的话)?(?:呢|吗|呀|啊|么)?[?。!]*"
CAP_REVISION = re.compile(
    r"^(?:那么?|如果|要是)?\s*(?:我)?(?:把)?(?:的)?"
    r"(?P<basis>单价|小计|总价)?(?:的)?(?P<label>预算(?:上限)?|价格(?:上限|限制)|上限)?\s*"
    r"(?:改成|改为|改到|调整到|调到|调成|提高到|降到|设为|改|调|是)?\s*"
    r"(?P<cap>不超过|不高于|不多于|最多(?:花)?|低于|不到|小于)?\s*"
)
CAP_REMOVAL = re.compile(
    r"(?:那么?|如果|我|先|这次|暂时)*"
    r"(?:取消|去掉|撤掉|不再限制|不再设|不设|不要|不用|不考虑|不限制|不看|不筛)"
    r"(?:刚才的?|原来的?)?(?:价格限制|价格上限|预算(?:限制|上限)?|价格|上限)(?:了)?"
    + REVISION_END
)
REVISION_AMOUNT = re.compile(
    r"(?:(?:人民币|RMB|CNY|[¥$€£])\s*)?(?:大约|大概|约)?\s*(?:负|-)?"
    r"(?:\d+(?:\.\d+)?|[零一二两三四五六七八九十百千万]+)"
    r"\s*(?:元钱?|块钱?|人民币|美元|美金|港元|港币|欧元|日元|英镑|USD|HKD|JPY|EUR|GBP|AUD|CAD|SGD|KRW)?",
    re.I,
)
REVISION_VALUES = re.compile(
    rf"(?P<value>{REVISION_AMOUNT.pattern}(?:\s*(?:到|至|~|/|或|、|,|-)\s*{REVISION_AMOUNT.pattern})?"
    r"(?:左右|上下)?)(?P<end_cap>以内|以下|之内)?" + REVISION_END,
    re.I,
)


def revised_comparison(text, query, previous):
    """Change just the price ceiling on the last applied comparison."""
    old = previous.get("price_filter")
    if (not isinstance(old, dict) or old.get("operator") not in ("lt", "lte")
            or old.get("basis") not in ("unit", "subtotal")
            or type(old.get("limit_cents")) is not int or not 0 <= old["limit_cents"] <= SAFE_INTEGER):
        return None
    count = previous.get("quote_quantity")
    if old["basis"] == "subtotal" and (type(count) is not int or not 1 <= count <= 9999):
        return None
    scoped = COMPARISON_SCOPE.match(text)
    if scoped:
        text = text[scoped.end():]
    removal = CAP_REMOVAL.fullmatch(text)
    prefix = CAP_REVISION.match(text)
    change = REVISION_VALUES.fullmatch(text[prefix.end():])
    if not (removal or change):
        return None
    if scoped and scoped["axis"] and AXES[scoped["axis"]] != query["axis"]:
        return {"comparison_message": "请先查询想比较的规格，再按对应的有货备选核对价格。"}

    result = dict(query, quote_options=True)
    basis = old["basis"]
    if change and prefix["basis"]:
        basis = "unit" if prefix["basis"] == "单价" else "subtotal"
    if basis == "subtotal":
        if type(count) is not int or not 1 <= count <= 9999:
            return {"comparison_message": "要按每个备选规格买几件比较商品小计？"}
        result["quote_quantity"] = count
    unit = previous.get("comparison_unit")
    if basis == old["basis"] and isinstance(unit, str) and re.fullmatch(MEASURE, unit):
        result["comparison_unit"] = unit
    if removal:
        return dict(result, removed_price_filter=True)

    money = change["value"].strip()
    if OUTSIDE.search(money) or FOREIGN_CURRENCY.search(money):
        return {"comparison_message": "这里只能按备选规格的人民币商品标价筛选。"}
    marked = AMOUNT.fullmatch(money) or PREFIX_AMOUNT.fullmatch(money)
    cap = prefix["cap"] or change["end_cap"]
    bare = BARE_AMOUNT.fullmatch(money)
    amount = amount_cents(marked[1] if marked else money) if (
        marked or (bare and (prefix["label"] or prefix["basis"] or cap))) else None
    if amount is None or (prefix["cap"] in STRICT_CAPS and change["end_cap"]):
        return {"comparison_message": COMPARISON_CLARIFY}
    operator = ("lt" if cap in STRICT_CAPS else "lte") if cap else old["operator"]
    return dict(result, price_filter=dict(basis=basis, operator=operator, limit_cents=amount))


def comparison_request(question, query=None, previous_quote=None, *, selected_quantity=0):
    """Read a price predicate independently of the live stock and option prices."""
    text = EXCLUDED.sub("", normalize("NFKC", question)).strip()
    scope = COMPARISON_SCOPE.match(text)
    if not scope and query is None:
        return None
    if scope:
        text = text[scope.end():]

    cheapest = CHEAPEST.search(text)
    caps = list(CAP.finditer(text))
    unsure = UNSURE.search(text) or re.search(r"约(?:人民币|[￥¥]|\s*\d)", text)
    if not (cheapest or caps or (scope and unsure and UNIT_PRICE.search(text))):
        return None
    if not scope and not cheapest and all(cap[0] == "预算" for cap in caps) and not (
            INQUIRY.search(text) or UNIT_PRICE.search(text) or TOTAL_PRICE.search(text)):
        return None

    outside = OUTSIDE.search(text) or FOREIGN_CURRENCY.search(text)
    amounts = list(AMOUNT.finditer(text))
    amounts.extend(match for match in PREFIX_AMOUNT.finditer(text)
                   if not any(match.start() < other.end() and other.start() < match.end() for other in amounts))
    counts = list(STATED_COUNT.finditer(text))
    prior = list(PRIOR_COUNT.finditer(text))
    residual = text
    for pattern in (PRIOR_COUNT, STATED_COUNT, CHEAPEST, TOTAL_PRICE, UNIT_PRICE, CAP, AMOUNT, PREFIX_AMOUNT):
        residual = pattern.sub(" ", residual)
    leftovers = COMPARE_WORD.sub("", residual)
    bare_value = None
    if leftovers and caps and not (amounts or outside or unsure) and re.search(r"单价|小计", text):
        candidates = BARE_AMOUNT.findall(residual)
        if candidates == [leftovers]:
            bare_value = leftovers
    if leftovers and bare_value is None and not (scope and (outside or unsure)):
        if not NUMERIC_RESIDUE.fullmatch(leftovers):
            return None
        if not scope and not (UNIT_PRICE.search(text) or TOTAL_PRICE.search(text) or counts):
            return None
        return {"comparison_message": COMPARISON_CLARIFY}

    if not query:
        return {"comparison_message": "请先查询想比较的有货备选，再按库存和商品标价筛选。"}
    axis = scope["axis"] if scope else None
    if axis and AXES[axis] != query["axis"]:
        return {"comparison_message": "请先查询想比较的规格，再按对应的有货备选核对价格。"}
    if outside:
        return {"comparison_message": "只能按备选规格的人民币商品标价比较。运费和优惠需要另行核对。"}
    if unsure or len(amounts) > 1 or len(counts) + len(prior) > 1:
        return {"comparison_message": COMPARISON_CLARIFY}

    unit_price = UNIT_PRICE.search(text)
    use_unit = bool(unit_price)
    use_subtotal = bool(counts or prior or TOTAL_PRICE.search(text))
    if (use_unit and use_subtotal) or (caps and not (use_unit or use_subtotal)):
        return {"comparison_message": COMPARISON_CLARIFY}
    count = number(counts[0]["count"]) if counts else previous_quote
    has_count = type(count) is int and 1 <= count <= 9999
    if use_subtotal and not has_count:
        return {"comparison_message": "要按每个备选规格买几件比较商品小计？"}
    if not use_unit and not caps and has_count:
        use_subtotal = True

    predicate = {"operator": "cheapest", "basis": "subtotal" if use_subtotal else "unit"}
    if caps:
        value = amounts[0][1] if len(amounts) == 1 else bare_value
        amount = amount_cents(value) if value is not None else None
        strict = any(match[0] in STRICT_CAPS for match in caps)
        inclusive = any(match[0] != "预算" and match[0] not in STRICT_CAPS for match in caps)
        if amount is None or cheapest or (strict and inclusive):
            return {"comparison_message": COMPARISON_CLARIFY}
        predicate.update(operator="lt" if strict else "lte", limit_cents=amount)
    elif amounts:
        return {"comparison_message": COMPARISON_CLARIFY}

    result = dict(query, quote_options=True, price_filter=predicate)
    if use_subtotal:
        current_minimum = query.get("requested_quantity", query.get("minimum", selected_quantity or 1))
        result.update(quote_quantity=count)
        if count > current_minimum or "requested_quantity" in query:
            result["requested_quantity"] = max(count, current_minimum)
    unit = counts[0]["unit"] if counts else unit_price["unit"] if unit_price else None
    if unit and unit not in ("件", "份"):
        result["comparison_unit"] = unit
    return result


def filter_prices(result, predicate):
    field = "subtotal_cents" if predicate["basis"] == "subtotal" else "unit_price_cents"
    candidates = result["choices"]
    known = [choice for choice in candidates if field in choice]
    unknown = len(candidates) - len(known)
    operator = predicate["operator"]
    if operator == "cheapest":
        lowest = min((choice[field] for choice in known), default=None)
        matches = [choice for choice in known if choice[field] == lowest]
    elif operator == "lt":
        matches = [choice for choice in known if choice[field] < predicate["limit_cents"]]
    else:
        matches = [choice for choice in known if choice[field] <= predicate["limit_cents"]]
    result.update(price_filter=predicate, choices=matches)
    if unknown:
        result["unpriced_count"] = unknown


def comparison_message(result):
    predicate = result.get("price_filter")
    if not result["supported"]:
        return "此商品没有按所问条件单列库存和价格。"
    if not predicate:
        return "暂时无法核对有货备选规格的标价。"
    basis = "单价" if predicate["basis"] == "unit" else f"{result['quote_quantity']}件商品小计"
    matches = result["choices"]
    unknown = result.get("unpriced_count", 0)
    operator = predicate["operator"]
    if operator == "cheapest":
        if len(matches) > 1:
            message = f"以下{len(matches)}个有货备选的{basis}并列最低。"
        elif matches:
            message = f"此有货备选的{basis}最低。"
        else:
            message = f"暂无有货备选可比较{basis}。"
    else:
        condition = ("低于" if operator == "lt" else "不超过") + yuan(predicate["limit_cents"])
        if matches:
            message = f"以下有货备选的{basis}{condition}。"
        else:
            message = f"暂无{basis}{condition}的有货备选。"
    if unknown:
        if matches and operator == "cheapest":
            message = "按已标价的备选比较，" + message
        message += f"另有{unknown}个有货备选缺少可核对的标价。"
    return message


def option_price(question):
    match = OPTION_PRICE.fullmatch(normalize("NFKC", question).strip())
    if match and (not match["bare_amount"] or match["price_label"] or match["aggregate"]):
        return match
    return None


def quoted_query(query, match, *, preserve_minimum=False, previous_quote=None):
    axis = match["axis"] or match["alternate_axis"]
    total = match["count"] or match["aggregate"] or match["prior"]
    each = any(match[key] for key in ("each_option", "each_alternative", "before", "after"))
    if (axis and AXES[axis] != query["axis"]) or (total and not each):
        return None
    quoted = dict(query, quote_options=True)
    if total:
        if match["count"]:
            amount = number(match["count"])
        elif match["prior"] and type(previous_quote) is int and 1 <= previous_quote <= 9999:
            amount = previous_quote
            preserve_minimum = True
        else:
            amount = query.get("requested_quantity")
        if amount is not None and 1 <= amount <= 9999:
            minimum = max(amount, query.get("requested_quantity", 0)) if preserve_minimum else amount
            quoted.update(requested_quantity=minimum, quote_quantity=amount)
        else:
            quoted["quote_needs_quantity"] = True
    return quoted


def combined_request(question, attributes, *, selected_quantity=0):
    """Bind an availability clause to an explicit per-option price question."""
    text = normalize("NFKC", question).strip()
    for boundary in PRICE_BOUNDARY.finditer(text):
        root = text[:boundary.start()].strip()
        if not (query := request(root, attributes)):
            continue
        tail = text[boundary.end():].strip()
        price, *remainder = re.split(r"[,;。?!]+", tail, maxsplit=1)
        price = PRICE_INTRO.sub("", price).strip()
        remaining = remainder[0].strip() if remainder else ""
        if comparison := comparison_request(price, query, selected_quantity=selected_quantity):
            return {**query, **comparison}, root, remaining
        match = option_price(price)
        if not match:
            implied = option_price("这些备选" + price)
            if implied and (implied["before"] or implied["after"]):
                match = implied
        if match and (quoted := quoted_query(query, match, preserve_minimum=True)):
            return quoted, root, remaining
        if UNSCOPED_PRICE.fullmatch(price):
            return dict(query, price_followup=True), root, remaining
    return None


def counted_request(question, attributes):
    lead = COUNT_PREAMBLE.fullmatch(question)
    end = COUNT_SUFFIX.search(question)
    if not (lead or end):
        return None
    if lead and end:
        return None
    match = lead or end
    count = number(match["count"])
    if not count or not 1 <= count <= 9999:
        return None
    text = lead["query"] if lead else question[:end.start()] + "有货"
    route = request(text, attributes)
    return dict(route, requested_quantity=count) if route and "requested_quantity" not in route else None


def request(question, attributes=None):
    question = normalize("NFKC", question).strip()
    if counted := counted_request(question, attributes):
        return counted
    option_list = re.fullmatch(
        rf"(?:我)?(?:想看|想知道|请问)?(?:一下)?(?:这(?:条|件|款|双|个))?"
        rf"(?:裤子|上衣|衣服|衬衫|鞋子|鞋)?(?:现在)?(?:有)?哪些({AXIS})(?:可以|能)(?:选|买)[?？。]*",
        question)
    if option_list:
        return dict(axis=AXES[option_list[1]], fixed_axes=[], other_only=False)
    # A shopper may ask about the selected SKU first, then alternatives.
    parts = re.split(r"[?？。;；]+", question.strip("?？。;； "))
    if len(parts) == 2 and re.fullmatch(
        rf"(?:我)?(?:就|只)?(?:想要|要)?(?:现在|当前|所选|选中)(?:这个|的|这款)?"
        rf"(?:规格|{AXIS}(?:和{AXIS})*)[,， ]*(?:能|可以)?(?:直接)?(?:买到|买|下单|有货|有库存)(?:吗|么)?", parts[0]
    ):
        alternative = re.sub(r"(换(?:成|到)?(?:颜色|尺码|配色|容量|尺寸))(?:的话|以后|之后)", r"\1", parts[1])
        options = request(alternative, attributes)
        if options and options["other_only"]:
            return dict(options, include_selected=True)
    # A named size may qualify the selected offer, but cannot change it.
    selected = re.match(r"^(?:如果|要是)?(?:这(?:个|款|件)?)?\s*([0-9a-zA-Z.]+)\s*码(?:现在)?(?:没货|缺货|售罄)(?:了)?(?:的话)?[,， ]*",question)
    if selected:
        size = normalize("NFKC", str((attributes or {}).get("尺码",""))).strip().removesuffix("码")
        if size.casefold() != selected[1].casefold():
            return None
        question=question[selected.end():]
    # Fold an availability follow-up only when it names the same varied axis.
    again = re.fullmatch(rf"(.+?)(?:呢|吗)?[?？,，。]+\s*(?:换|改|切换)({AXIS})(?:以?后)(?:还)?(?:库存(?:有)?多少|有多少库存|有货吗)[?？。]*",question)
    if again:
        base=request(again[1] + "有货")
        return base if base and base["axis"]==AXES[again[2]] else None
    text = re.sub(r"[\s，,、。！？?！]", "", normalize("NFKC", question))
    text = re.sub(r"(?:吗|呢|呀|啊|么)$", "", text)
    text = text[INTRO.match(text).end():]
    fixed_axes = []
    changed = None
    if keep := KEEP.match(text):
        raw = next(value for value in keep.groups() if value)
        fixed_axes = ["颜色" if key == "色" else AXES.get(key,key) for key in raw.split("和")]
        text = text[keep.end():]
    elif change := CHANGE.match(text):
        changed = AXES[change["axis"]]
        text = text[change.end():]
    text = text[PREFIX.match(text).end():]
    if not (INQUIRY.search(text) and CUE.search(text)):
        return None
    offset = 0
    while offset < len(text):
        word = WORD.match(text,offset)
        if not word:
            return None
        offset = word.end()
    if re.search(r"没有(?:货|库存|现货)|没货|缺货|不能买", text):
        return None
    axes = {AXES[m[0]] for m in re.finditer(AXIS,text)}
    if changed:
        axes.add(changed)
    if len(axes) != 1:
        return None
    axis = axes.pop()
    if axis in fixed_axes:
        return None
    return dict(axis=axis, fixed_axes=fixed_axes,
                other_only=bool(changed or "换" in text or re.search(rf"{OTHER}|还有{WHICH}{AXIS}",text)))


def resume(question, previous, history, sku, attributes, *, selected_quantity=0):
    """Carry the last alternatives query through an unambiguous count or price follow-up."""
    text = normalize("NFKC", question).strip()
    changed = REVISED_COUNT.fullmatch(text)
    wants_price = PRICE_REFERENCE.fullmatch(text)
    option_quote = option_price(text)
    if not isinstance(previous, dict) or not history:
        return None
    root = previous.get("root")
    if (previous.get("sku") != sku or previous.get("question") != history[-1]
            or not isinstance(root, str) or not 1 <= len(root) <= 140):
        return None
    query = request(root, attributes)
    if not query:
        return None
    if changed:
        count = number(changed["count"])
        if not count or not 1 <= count <= 9999:
            return None
        return dict(query, requested_quantity=count), root
    count = previous.get("requested_quantity")
    if type(count) is int and 1 <= count <= 9999:
        query["requested_quantity"] = count
    comparison_scope = query
    prior_minimum = previous.get("minimum")
    if type(prior_minimum) is int and 1 <= prior_minimum <= 9999:
        comparison_scope = dict(query, minimum=prior_minimum)
    comparison = revised_comparison(text, comparison_scope, previous)
    if comparison is None:
        comparison = comparison_request(text, comparison_scope, previous.get("quote_quantity"),
                                        selected_quantity=selected_quantity)
    if comparison:
        last_quote = previous.get("quote_quantity")
        if "comparison_message" in comparison and type(last_quote) is int and 1 <= last_quote <= 9999:
            comparison["quote_quantity"] = last_quote
        return {**comparison_scope, **comparison}, root
    if option_quote:
        quoted = quoted_query(query, option_quote, previous_quote=previous.get("quote_quantity"))
        return (quoted, root) if quoted else None
    return (dict(query, price_followup=True), root) if wants_price else None


def available(query, current, family, reserved, quantity, *, priced=False):
    attrs = current["attributes"]
    axis = query["axis"]
    minimum = query.get("requested_quantity", query.get("minimum", max(1, quantity)))
    supported = axis in attrs and all(key in attrs for key in query["fixed_axes"])
    result = dict(axis=axis, minimum=minimum, other_only=query["other_only"],
                  supported=bool(supported), choices=[])
    if "requested_quantity" in query:
        result["requested_quantity"] = minimum
    if query.get("include_selected"):
        result["selected_stock"] = max(0, current["stock"] - reserved.get(current["id"], 0))
    if not supported:
        return result
    quoting = priced and query.get("quote_options")
    quote_quantity = query.get("quote_quantity")
    if quoting:
        result["quote_options"] = True
        if quote_quantity is not None:
            result["quote_quantity"] = quote_quantity
    unit = query.get("comparison_unit") if quoting else None
    fixed = {key:value for key,value in attrs.items() if key != axis}
    for item in family:
        values = item["attributes"]
        if axis not in values or {key:value for key,value in values.items() if key != axis} != fixed:
            continue
        if query["other_only"] and values[axis] == attrs[axis]:
            continue
        stock = max(0, item["stock"] - reserved.get(item["id"], 0))
        if stock >= minimum:
            choice = {"sku":item["id"], "stock":stock}
            price = item.get("price_cents")
            if unit and (scope := price_scope(item, f"买{quote_quantity or 1}{unit}多少钱", price_cents=price)):
                if message := scope.get("message"):
                    result.update(choices=[], price_scope_message=message)
                    return result
            if quoting and type(price) is int and 0 <= price <= SAFE_INTEGER:
                choice["unit_price_cents"] = price
                if quote_quantity is not None and price * quote_quantity <= SAFE_INTEGER:
                    choice["subtotal_cents"] = price * quote_quantity
            result["choices"].append(choice)
    if predicate := query.get("price_filter"):
        if quoting:
            filter_prices(result, predicate)
        else:
            result["choices"].clear()
    return result
