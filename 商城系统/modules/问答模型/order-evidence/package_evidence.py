"""Resolve a learned package frame against explicit, scoped receipt metadata."""
from decimal import Decimal, InvalidOperation
import re
from unicodedata import normalize


# Semantic labels for legacy receipt columns. Values stay on the receipt.
LEGACY_ITEMS = {
    "每盒独立袋数": ("独立袋", "小袋", "小包", "独立小袋", "独立包装", "内袋", "独立小包"),
    "每盒筛具数": ("筛具", "工具", "筛子", "沙滩筛具"),
    "每套螺栓数": ("螺栓", "安装螺栓", "固定螺栓"),
}
SCOPED_COUNT = re.compile(r"^(?:每|单)(.)(.+?)(?:数量|件数|个数|数)$")
LIQUID_UNIT = re.compile(r"(?:毫升|公升|升|ml|l|立方厘米|cm[³3])$", re.I)
FILL = re.compile(r"容积|容器|盛满|装满|容量上限|最多|至多|(?:能|可)(?:以)?(?:盛|放|容纳|装)")
SIDES = (("上", "上部", "上面", "上层", "上方", "顶部"), ("下", "下部", "底下", "下面", "下层", "下方", "底部"),
         ("左", "左侧", "左边"), ("右", "右侧", "右边"), ("前", "前部", "前面"), ("后", "后部", "后面"))
# Closed-class operators for counting and supply. A span consisting only of
# these words can describe the operation, but cannot name another accessory.
COUNT_OPERATORS = re.compile(
    r"(?:[\s，,。？！?!、的了着吗么呀呢啊]|按照|按|以|每|各|单|一|这|那|本|成|整|个|原|外|内|"
    r"包装|套装|套|盒|袋|箱|包|组|里|中|会|能|可|还|都|就|随附|随|附|给|配|带|送|"
    r"拿到|取出|拆开|分装|总共|一共|合计|共|算|计|点|清点|数|出来|有|多少|几|件|枚|只|颗|样|个)+"
)


def package_count_topic(question, fragment, aliases):
    if not fragment or not COUNT_OPERATORS.fullmatch(fragment):
        return False
    matches = [(question.rfind(alias), alias) for alias in aliases if alias in question]
    if not matches:
        return False
    start, alias = max(matches, key=lambda x: (x[0] + len(x[1]), len(x[1])))
    # Rebind only a named topic followed entirely by a count operation. A
    # second object, a coordinated request, or another modifier remains open.
    if re.search(r"(?:和|以及|跟|与|、|备用|额外|替换|备件)(?:的)?$", question[:start]):
        return False
    return bool(COUNT_OPERATORS.fullmatch(question[start + len(alias):]))


def primary_count_matches(question, frame, field, meta, role, product):
    """Corroborate a ranked whole-product tally against what the buyer counted."""
    column = re.fullmatch(r"(?:总)?([件片块张枚颗支粒根只个])数", field)
    if frame['kind'] != 'count' or not column:
        return False
    figure = re.fullmatch(r"\s*\d+\s*([件片块张枚颗支粒根只个])?\s*", str(meta.get('value', '')))
    if not figure or (figure[1] and figure[1] != column[1]):
        return False
    noun = frame.get('object', '').split('的')[-1]
    if not noun or re.search(r"备用|替换|附赠|附带|配件|额外|单独|只数|只算", question):
        return False
    if noun in product or any(noun in part for part in role):
        return True
    # Some tallies record the number of pieces that make up an assembled
    # product. The classifier used by the buyer can differ from the column's
    # written unit. Both the role and the question must describe that whole.
    assembling = r"拼|组装|拆散|拆开|分开|组合"
    description = ' '.join(role)
    classifier = re.search(r"(?:一共|总共|合计|总计|总数)(?:是|有)?(?:几|多少)([件片块张枚颗支粒根只个])", question)
    return bool(classifier and classifier[1] in description and noun.endswith(classifier[1])
                and re.fullmatch(r"(?:纸|木|布|板|小)?" + classifier[1], noun)
                and re.search(assembling, description) and re.search(assembling, question))


def key(value):
    return normalize("NFKC", str(value or "")).strip().casefold()


def whole_count(value):
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return None
    return number if number.is_finite() and number >= 0 and number == number.to_integral_value() else None


def entries(purchase):
    """Only explicitly scoped counts or annotated contents constitute pack evidence."""
    for field, meta in purchase.get("fields", {}).items():
        if meta.get("count_scope", "package") != "package":
            continue
        number = whole_count(meta.get("value"))
        if number is None:
            continue
        unit, item = meta.get("package_unit"), meta.get("counted_item")
        if not (unit and item):
            match = SCOPED_COUNT.fullmatch(field)
            if not match or (meta.get("unit") != "count" and field != purchase.get("package_field")):
                continue
            unit, item = match.groups()
        aliases = meta.get("counted_item_aliases") or ()
        aliases = aliases if isinstance(aliases, (list, tuple)) else ()
        names = {key(x) for x in (item, *aliases, *LEGACY_ITEMS.get(field, ())) if x}
        yield field, key(unit), names, number


def grounded_package(frame, purchase, name, facts, question=""):
    """Return field, text, method. Never treat transaction quantity as package contents."""
    item, unit = frame["object"], frame.get("unit")
    prefix = "每" + unit if unit else "包装内"
    if not item:
        field = purchase.get("package_field")
        if frame["kind"] == "count" and field in facts:
            if any(f == field and (not unit or key(unit) == u) for f,u,_,_ in entries(purchase)):
                return field, f"{name}的{field}是{facts[field]}。", "model"
        return "包装内容", "你想核对包装里的哪件物品？可以告诉我物品名称。", "clarify"
    request = f"{prefix}是否附带{item}" if frame["kind"] == "included" else f"{prefix}{item}的数量"
    same_item = []
    for field, scope, names, count in entries(purchase):
        noun = re.sub(r"^(?:(?:固定|安装)用的?|随包的|附送的|随附的)?小?", "", key(item))
        classifier = purchase["fields"][field].get("display_unit")
        # '几袋茶' counts the bags of the purchased tea. A different item
        # counted by the same classifier needs its own receipt column.
        content = item.removeprefix(classifier) if classifier else item
        product_portions = (frame["kind"] == "count" and classifier and content and key(content) in key(name)
                            and re.search(r"(?:多少|几)" + re.escape(classifier + content), question))
        if key(item) in names or noun in names or product_portions:
            same_item.append((field, scope, count))
    candidates = [(f,n) for f,u,n in same_item if not unit or key(unit) == u]
    if len(candidates) == 1:
        field, count = candidates[0]
        lead = ""
        if frame["kind"] == "included":
            lead = f"包装内{'有' if count else '没有'}{item}。"
        return field, f"{lead}{name}的{field}是{facts[field]}。", "model"
    if candidates:
        return "包装内容", f"{name}有多项与{item}相关的包装规格，请选择要核对的那一项。", "clarify"
    if same_item:
        scopes = "、".join(dict.fromkeys(f"每{u}" for _,u,_ in same_item))
        return "包装内容", f"{name}的{item}按{scopes}标注，资料未列明{request}。要按{scopes}查看吗？", "clarify"
    if frame["kind"] == "included":
        text = f"{name}的成交资料没有列明{request}。可以查看装箱清单，或向商家确认。"
    else:
        text = f"{name}的成交资料没有列明{request}。可以查看装箱清单，或向商家核实。"
    return "包装内容", text, "clarify"


def volume_role(field, meta):
    """Recognize liquid volume in both structured units and legacy text values."""
    unit = key(meta.get("display_unit") or meta.get("unit"))
    value = key(meta.get("value"))
    if re.search(r"净含量|净体积", field):
        return "net" if LIQUID_UNIT.fullmatch(unit) or re.search(r"\d\s*" + LIQUID_UNIT.pattern, value, re.I) else None
    if re.search(r"容量|容积|容积率|容积量", field) and not re.search(r"电池|存储|内存|硬盘|容积率", field):
        if unit in {"", "code"} or LIQUID_UNIT.fullmatch(unit):
            if unit != "code" or LIQUID_UNIT.search(value):
                return "vessel"
    return None


def volume_subject(question, item, field, role, name, kind, ranked=False):
    component = re.sub(r"(?:净含量|容量|容积|净体积)$", "", field)
    if not item or (kind == "net" and item in name) or (component and component in item) or item in role[0]:
        return True
    descriptor = " ".join((component, role[0]))
    # Match the requested compartment using its position and its function.
    # Distinct compartments may both have values expressed in litres.
    sides = {axis[0] for axis in SIDES if any(word in item for word in axis[1:]) or item.startswith(axis[0])}
    stated = {axis[0] for axis in SIDES if any(word in descriptor for word in axis[1:]) or component.startswith(axis[0])}
    if sides and stated and sides.isdisjoint(stated):
        return False
    if ranked:
        return True
    words = {word[i:i + 2] for word in (role[0], component) for i in range(len(word) - 1)}
    if any(word in item for word in words):
        return True
    # A pronoun can refer to the compartment described earlier in the question.
    if re.search(r"[这那](?:一)?[层格盘槽]|里[边面]|下方|上方", item):
        return any(word in question for word in words if word not in name)
    return False


def usage_answer(frame, purchase, name, facts, question="", roles=None, ranked_field=None):
    kind, item = frame["kind"], frame["object"]
    roles = roles or {}
    if kind == "compatibility":
        # State a compatible specification verbatim, including its qualifiers.
        # An unlisted size or alternative is not proved by the closest value.
        matching = [f for f in facts if re.search(r"适配|兼容|适用", f) and item and key(item) == key(facts[f])]
        if len(matching) == 1:
            field = matching[0]
            return field, f"{name}的{field}是{facts[field]}。", "model"
        return "使用适配", (f"{name}的成交资料未列明是否适用于{item}。可以核对说明书中的适用范围。"
                          if item else "你想在哪种场景使用，或与什么物品搭配？"), "clarify"
    if kind == "volume":
        # Net contents belongs to the purchased product. Vessel capacity may
        # describe a specific compartment and is a separate physical property.
        matches = []
        for field, meta in purchase.get("fields", {}).items():
            typ = volume_role(field, meta)
            if not typ or (typ == "net" and FILL.search(question)):
                continue
            role = roles.get(field) or (str(meta.get("component") or field), "", "")
            if volume_subject(question, item, field, role, name, typ, ranked=field == ranked_field):
                matches.append(field)
        if len(matches) == 1:
            field = matches[0]
            return field, f"{name}的{field}是{facts[field]}。", "model"
        return "容积", f"{name}的成交资料未列明{item or '所问部位'}的容积。", "clarify"
    if not item:
        prompt = "想查能放下哪种物品？" if kind == "capacity" else "想核对使用时需要哪种配件？"
        return "核对物品", prompt, "clarify"
    matches = []
    for field, meta in purchase.get("fields", {}).items():
        if (meta.get("count_scope") != kind or key(meta.get("counted_item")) != key(item)
                or whole_count(meta.get("value")) is None):
            continue
        matches.append(field)
    if len(matches) == 1:
        field = matches[0]
        return field, f"{name}的{field}是{facts[field]}。", "model"
    if kind == "required":
        for field, value in facts.items():
            role = " ".join(roles.get(field, ()))
            counted = re.search(r"[一二两三四五六七八九十百\d]+\s*[节枚颗件片根个只支张]", value)
            if counted and re.search(r"需要|所需|需用|必需", field + role) and item in value:
                return field, f"{name}需要{value}。", "model"
    if kind == "capacity":
        return "可容纳数量", f"{name}的成交资料未列明可容纳的{item}数量。可以查看产品说明中的容量或使用限制。", "clarify"
    return "使用所需数量", f"{name}的成交资料未列明使用时需要多少{item}。可以查看安装或使用说明。", "clarify"
