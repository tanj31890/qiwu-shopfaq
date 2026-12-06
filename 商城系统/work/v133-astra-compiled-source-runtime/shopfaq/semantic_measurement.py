"""Compositional, closed measurement clauses. Spans refer to the supplied buyer clause.

The quantity, its argument, its unit and qualifiers have separate witnesses.
Unknown modifiers and unknown combinations have no interpretation in this grammar.
"""
import re
import unicodedata


# A unit has an independent dimension and canonical value. Seconds, minutes,
# numerator types and SI unit conversions are never interchangeable here.
UNITS = {
    "kg": ("mass", "公斤 千克 kg"), "g": ("mass", "克 g"), "lb": ("mass", "磅 lb"),
    "l": ("volume", "升 公升 l"), "ml": ("volume", "毫升 ml"),
    "mm": ("length", "毫米 mm"), "cm": ("length", "厘米 公分 cm"),
    "m": ("length", "米 m"), "in": ("length", "英寸 in"),
    "c": ("temperature", "℃ °c 摄氏度"), "sheet": ("sheets", "张"),
    "rpm": ("rotation_rate", "转/分 rpm 转每分钟"), "ipm": ("impact_rate", "次/分 次每分钟"),
    "ppm": ("page_rate", "页/分 页每分钟"), "spm": ("side_rate", "印面/分 印面每分钟")
}


def canonical(s):
    return unicodedata.normalize("NFKC", s).casefold()


UNIT_BY_NAME = {canonical(name): key for key, (_, names) in UNITS.items() for name in names.split()}

# Expressions are building blocks, never aliases for a catalogue row. In particular,
# a unit alone cannot identify its subject, a maximum, or a count/rate basis.
WORDS = {
    "whole": "整机 整台 整个产品 商品本体 设备本身 机身本体 整机本身 本体 机体",
    "body": "裸机 机身",
    "mass": "重量 净重 自重 质量 多重 多沉",
    "volume": "容积 容量 能装多少 能容纳多少",
    "width": "宽度 外宽 多宽", "depth": "进深 深度 多深", "height": "高度 外高 多高",
    "diameter": "直径 孔径", "temperature": "温度 水温",
    "min": "最低 下限 至少 不低于", "max": "最高 上限 最大 最多",
    "rpm": "转速 转动速度 旋转速度", "impacts": "冲击次数 冲击频率 冲击",
    "inlet": "进纸 送纸 输入托盘 进纸盘 送进去", "outlet": "出纸 接纸 输出托盘 出纸盘",
    "print": "打印速度 打印 印速", "sheets": "纸张 纸",
    "elapsed": "保温 隔热", "test": "试验 测试 试验条件 测试条件",
    "factory": "官方 原配 原厂 厂家 厂商 厂方 官网",
    "doc": "规格表 技术数据表 规格书 说明书 手册 参数表 规格 标称 额定",
    "join": "和 与 及",
}

AXES = {
    ("fitting","original_stopper"): "原配瓶塞 原厂瓶塞 原装瓶塞",
    ("gear","high"): "高速档 高速挡 高档 高挡 高速",
    ("gear","low"): "低速档 低速挡 低档 低挡 低速",
    ("load","no_load"): "空载 无负载 空转", ("load","loaded"): "有负载 带负载 带载 负载",
    ("media","letter"): "letter us-letter", ("media","a4"): "a4", ("media","a5"): "a5",
    ("media","plain_paper"): "普通纸", ("media","envelope"): "信封",
    ("color","black"): "黑白 单色", ("color","color"): "彩色",
    ("sides","duplex"): "双面", ("sides","simplex"): "单面",
    ("material","wood"): "木材 木料 木头", ("material","masonry"): "砌体 砖石",
    ("tool","spade_bit"): "平钻头 扁钻头", ("tool","hole_saw"): "开孔器 孔锯",
    ("fill","full"): "满装 装满", ("orientation","upright"): "竖放 直立",
}

# Only discourse particles, archival references and table coordinates are ignorable.
# Unknown nouns, negations, additional predicates and alphanumeric qualifiers survive.
FILLER = (
    "请问 我想知道 多少 几个 几 是 为 有 的 在 从 用 按照 依据 根据 按 查 只看 只按 "
    "只填 填 登记 标 记 写 看 所列 所载 所标 标注 规定 标准 标称 条件 口径 "
    "中 上 里 里的 上的 下 时 后 这一行 那一行 这行 那行 这一栏 那一栏 这栏 那栏 "
    "这一列 那一列 这列 那列 那列的 这项 那项 这一项 数值 数据 值 又 该 会 能 可 "
    "多少个 每个 这个 这台 该机 该款 这把 这个型号 这件 这个商品 又是 到底 "
    "和 与 及 同时 和在 我 我只 我只按 先 再 只 仅 先按 正式 日本 美国 抄 列 表 表上 "
    "这两个 两个 两项 资料 原始 记录 那端 端 一个 这份 上面 说明的"
).split()


def lexicon():
    terms = {}
    for tag, words in WORDS.items():
        terms.update((canonical(w), tag) for w in words.split())
    terms.update((canonical(w), "axis:" + k + "=" + v) for (k,v), words in AXES.items() for w in words.split())
    terms.update((w, "unit:" + key) for w,key in UNIT_BY_NAME.items())
    terms.update((w, "_") for w in FILLER if w not in terms)
    return terms


TERMS = lexicon()
TOKENS = re.compile("|".join(re.escape(w) for w in sorted(TERMS, key=len, reverse=True)))
DURATION = re.compile(r"([1-9]\d?|[一二三四五六七八九十两])\s*(?:个)?(?:小时|钟头)")
NUMBERS = dict(zip("一二三四五六七八九十两", [1,2,3,4,5,6,7,8,9,10,2]))
PER_MINUTE = re.compile(r"每\s*分钟(?:标|为|是|有|能)?(?:多少|几(?:个)?)?\s*(转|次|页|印面)")
RATE_UNITS = {"转":"rpm","次":"ipm","页":"ppm","印面":"spm"}
ASK = re.compile(r"多少|几|多重|多高|多宽|多深|多沉")
LAYOUT = re.compile(r"(?:我(?:想|要|准备)?)?(?:把|将)?(?:表格?|清单|表单)(?:上|里|中|内)?(?:的)?"
                    r"(?:这|那)?(?:[一二三四五六七八九十两\d]+(?:个|项|组|列|行)?)?(?:数据|项目|数值|条目)"
                    r"(?:分别|分开|逐项|逐行|逐列)(?:填|填写|登记|列出|抄录)")
ACTIVE_FIELD = re.compile(r"(?:这次|本次)?(?:只|仅)(?:看|问|查|填)(.+)")
DEFER_FIELD = re.compile(r"(.+?)(?:留待|留到|等到|推迟到)?(?:下次|以后|稍后)(?:再)?(?:记|填|问|查)")


def tokenize(text):
    # Per-character normalization preserves offsets even for expanding unit symbols.
    chunks = [canonical(c) for c in text]
    normalized = "".join(chunks)
    origins = [i for i, chunk in enumerate(chunks) for _ in chunk]
    answer = []
    pos = 0
    while pos < len(normalized):
        if normalized[pos] in " ，,；;。?？：:\t\n":
            pos += 1
            continue
        if m := DURATION.match(normalized,pos):
            t = m[1]
            tag = "axis:duration_h=" + str(NUMBERS.get(t,t))
        elif m := PER_MINUTE.match(normalized,pos):
            tag = "unit:" + RATE_UNITS[m[1]]
        elif m := TOKENS.match(normalized,pos):
            tag = TERMS[m[0]]
        else:
            return None
        if tag != "_":
            answer.append((tag,origins[pos],origins[m.end()-1]+1))
        pos = m.end()
    return answer


def describe(raw, context=()):
    if not isinstance(raw,str) or not ASK.search(raw):
        return {"reason":"no_measurement_question"}
    conditions = {}
    tags = set()
    units = set()
    trace = []
    protocol = set()
    included,excluded=set(),set()
    local_order=[]
    for i,t in enumerate([*context, raw]):
        if i < len(context):
            if LAYOUT.fullmatch(t.strip()):
                continue
            positive = ACTIVE_FIELD.fullmatch(t.strip())
            negative = DEFER_FIELD.fullmatch(t.strip())
            selected = positive or negative
            if selected and (atom := WORD_TAGS.get(canonical(selected[1]))) in PROPERTY_TAGS:
                (included if positive else excluded).add(atom)
                trace.append((i,selected.start(1),selected.end(1),"include:"+atom if positive else "exclude:"+atom))
                continue
        terms = tokenize(t)
        if terms is None:
            return {"reason":"unparsed_scope" if i<len(context) else "unparsed_request"}
        for j,(tag,a,b) in enumerate(terms):
            trace.append((i,a,b,tag))
            if tag == "join":
                if (j == 0 or j+1 == len(terms) or not terms[j-1][0].startswith("axis:")
                        or not terms[j+1][0].startswith("axis:")):
                    return {"reason":"unresolved_coordination"}
                continue
            if i==len(context):
                local_order.append(tag)
            if tag.startswith("axis:"):
                k,v = tag[5:].split("=",1)
                if k in conditions and conditions[k]!=v:
                    return {"reason":"conflicting_conditions"}
                conditions[k] = v
            elif tag in {"factory","doc","test","elapsed"}:
                protocol.add(tag)
            elif i==len(context):
                if tag.startswith("unit:"):
                    units.add(tag[5:])
                else:
                    tags.add(tag)
            else:
                # Context may establish conditions or provenance, never substitute
                # another row's field, unit, or subject for the current question.
                return {"reason":"cross_question_predicate"}
    if len(units)>1 or ("min" in tags and "max" in tags) or not included <= tags or excluded & tags:
        return {"reason":"ambiguous_measurement"}
    for i,tag in enumerate(local_order):
        if tag in {"min","max"}:
            neighbors = local_order[max(0,i-1):i] + local_order[i+1:i+2]
            if not any(t in PROPERTY_TAGS for t in neighbors):
                return {"reason":"unbound_extremum"}
    if any(local_order.count(t)>1 for t in PROPERTY_TAGS):
        return {"reason":"more_than_one_measured_operand"}
    return dict(reason="complete",tags=sorted(tags),conditions=conditions,unit=next(iter(units),None),
                protocol=sorted(protocol),witnesses=trace)


# Each relation has a dimension, required local operators and permitted operators.
# Context selects conditions only. All other operators must be accounted for.
MEASURES = {
    "product_weight": ("mass", {"whole","mass"}, {"whole","mass"}),
    "body_weight": ("mass", {"body","mass"}, {"body","mass"}),
    "capacity": ("volume", {"volume"}, {"whole","volume"}),
    "width": ("length", {"width"}, {"whole","width"}),
    "height": ("length", {"height"}, {"whole","height"}),
    "depth": ("length", {"depth"}, {"whole","depth"}),
    "heat_retention_lower_bound": ("temperature", {"min","temperature"}, {"min","temperature"}),
    "drill_bit_capacity": ("length", {"max","diameter"}, {"max","diameter"}),
    "no_load_rpm": ("rotation_rate", {"rpm"}, {"rpm"}),
    "no_load_impacts_per_minute": ("impact_rate", {"impacts"}, {"impacts"}),
    "paper_input_capacity": ("sheets", {"inlet","max"}, {"inlet","max","sheets","volume"}),
    "paper_output_capacity": ("sheets", {"outlet","max"}, {"outlet","max","sheets","volume"}),
    "print_speed": ("print_rate", {"print","max"}, {"print","max"}),
}
PROPERTY_TAGS = set().union(*(r[1] for r in MEASURES.values())) - {"min","max","whole","body"}
WORD_TAGS = {canonical(w):k for k,words in WORDS.items() for w in words.split()}
SUBJECTS = {
    "heat_retention_lower_bound": {"thermal_bottle"}, "drill_bit_capacity": {"cordless_drill"},
    "no_load_rpm": {"cordless_drill"}, "no_load_impacts_per_minute": {"cordless_drill"},
    "paper_input_capacity": {"printer"}, "paper_output_capacity": {"printer"}, "print_speed": {"printer"},
    "body_weight": {"digital_camera"},
}
WHOLE_PRODUCT = {"product","printer","thermal_bottle","cordless_drill","projector","digital_camera","wristwatch"}
COMPONENT = {"product_weight":"whole_product", "width":"whole_product","height":"whole_product","depth":"whole_product",
             "heat_retention_lower_bound":"bottle_liquid","drill_bit_capacity":"work_material",
             "no_load_rpm":"drill_motor","no_load_impacts_per_minute":"drill_motor",
             "paper_input_capacity":"paper_path_input","paper_output_capacity":"paper_path_output",
             "print_speed":"print_engine","body_weight":"camera_body"}
PROTOCOL_AXES = {"ambient_c","initial_water_c","fill","orientation"}


def matches(request, contract):
    relation = contract["relation"]
    measure = MEASURES.get(relation)
    if not measure or contract["subject"] not in SUBJECTS.get(relation, WHOLE_PRODUCT):
        return False
    dimension, required, allowed = measure
    tags = set(request["tags"])
    if contract["subject"]=="product" and "whole" not in tags:
        return False
    documented_unit = UNIT_BY_NAME.get(canonical(contract["unit"]))
    if documented_unit is None or request["unit"] not in (None, documented_unit):
        return False
    kind = UNITS[documented_unit][0]
    if (not required <= tags <= allowed or
            (kind not in {"page_rate","side_rate"} if dimension=="print_rate" else kind!=dimension)):
        return False
    wanted = request["conditions"]
    official = dict(contract["conditions"])
    if "component" in official:
        component = official.pop("component")
        if relation == "capacity" and component=="bottle_liquid":
            if request["conditions"].get("fitting")!="original_stopper":
                return False
        elif component != COMPONENT.get(relation):
            return False
    if relation == "body_weight" and official.get("configuration") == "body_only":
        official.pop("configuration")
    if any(official.get(k)!=v for k,v in wanted.items()):
        return False
    missing = official.keys() - wanted.keys()
    if missing:
        # A named manufacturer retention test may supply standard ambient/setup
        # defaults, but never the duration requested by the buyer.
        return (relation=="heat_retention_lower_bound" and missing <= PROTOCOL_AXES and
                {"elapsed","test"} <= set(request["protocol"]) and
                bool({"factory","doc"} & set(request["protocol"])))
    return True
