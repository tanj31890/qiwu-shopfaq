"""Identify a buyer's packing-list or ordered-versus-received observation."""

from functools import lru_cache
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import re
from unicodedata import normalize
from variant_features import routing_text
from service_intent_model import logits
from variant_frames import RECORD as ORDER_RECORD, SLIP, UNSURE, semantic_text
from bundle_consult import DIGITS, NUMBER, number


CLAUSE = r"[^，,。；;！？!?]"
PACKING_RECORD = re.compile(r"(?:清单|装箱单|包装说明|配件表|随附物品|包装上|盒子上|说明书)(?:上|中|里)?"
                    r".{0,6}(?:写|标|列|说|印|注明|显示|包含|随附|应有|应该有)|(?:本来|按说明|按清单)(?:应该|应当|应)(?:有|附|带)")
UNCONFIRMED_CONTENT = re.compile(r"(?:清单|装箱单|说明书|包装|盒子)(?:上|中|里)?.{0,5}(?:没|未|不)(?:有)?(?:写|列|标|含|说|印)|"
                                 r"(?:写|标|列|说明)(?:着|明|了|的是)?(?:没|未|不)(?:有|含|包含|附|带|送)|"
                                 r"(?:没|未)(?:有)?(?:看见|看到|找到|发现)(?:在)?(?:清单|装箱单|说明书|包装)(?:上|中|里)?.{0,4}(?:写|列|标)")
UNPACKED = re.compile(r"(?:收到|签收|到手|拆(?:了|开|完|封|箱)|开(?:了箱|箱)|打开|拿到|到货)|"
                      r"(?:翻|找|查|搜)(?:过|遍|了).{0,5}(?:箱|盒|包装|包裹)|(?:箱|盒|包装|包裹).{0,8}(?:翻|找|查)(?:了|遍|过)")
ABSENCE = re.compile(r"没(?:有)?(?:找(?:到|着|见)|见(?:着|到)?|看(?:见|到)|翻(?:到|着)|发现|装|放)|"
                     r"(?:怎么|一直|都|也|还是)?(?:找|翻|寻|看)(?:了也)?不(?:到|着|见)|"
                     r"(?:盒|箱|包裹|包装)(?:子)?(?:里|内|中)(?:头|面)?(?:却|就是|也)?没(?:有)?")
COUNTED = re.compile(rf"(?:应(?:该)?有|[了着的有是共计])*\s*({NUMBER})\s*([根支个套本件条颗把张片枚块瓶袋包对双])"
                     rf"\s*({CLAUSE}{{0,12}})(?=[，,。；;！？!?]|$)")
COUNT_OBSERVED = re.compile(r"(?:(?:我)?(?:点|数|清点|盘点)(?:了|过)?(?:一遍|两遍|一次|两次|一下)|"
                            r"实际|实收|实物|到手|拆开|清点|数了数|数过|我数|盒里|箱里|里面|收到的?)"
                            r"(?:到手|清点|里面|后|发现|数了数|下来|却|也|一共|总共|只有|就|只|有|才|是|剩)*")
EXPECTED = re.compile(r"(?:我(?:自己)?(?:原本|本来|明明)?(?:买|订|定|拍|选|下单)(?:购)?(?:的|了)|"
                      r"(?:我)?(?:买|订|拍|下单|选)(?:的(?:明明)?是)|订单(?:上|里|中)?(?:写着|列着|显示|写|列|是))"
                      rf"(?:的是|是)?(?P<item>{CLAUSE}{{1,35}}?)"
                      r"(?=[，,。；;]|但(?:是)?|可是|结果|然而|实际|却|收到的|送来的|寄来的|包裹里)")
ARRIVED = re.compile(r"(?:(?:实(?:际|物)|真正|结果|反而|居然)?(?:收(?:到|到手)|拿到|到手|寄来|发来|送来|拆出来|"
                     r"打开(?:快递|包裹|盒子)?(?:一看)?|拆开(?:后|一看)?)(?:手里)?的?|"
                     r"(?:包裹|快递|箱子|盒子|包装|箱|盒)(?:里|里面|内|中))"
                     r"(?:发来|装着|装的|放着|放的|到手)?(?:竟然|居然|反而|倒|却|竟|明明|实际|结果|只有|只有个|只)?"
                     rf"(?:是|为|成了|变成了|只有|有|装着|放着)(?P<item>{CLAUSE}{{1,35}})")
THIRD_PARTY = re.compile(r"评价|评论|听说|听人说|据说|网[友上](?:说|有人)|有人(?:说|反馈|提到)|"
                         r"(?:别人|其他买家|朋友|同事|同学|邻居|室友|家人|妈妈|爸爸|客服)(?:的订单|的包裹|收到|买的|下单|说|讲|也说|反馈)|"
                         r"举个?例|举例|例句|假设|转述|模拟对话")
HYPOTHETICAL = re.compile(r"如果|假[如使设]|要是|万一|还没(?:有)?(?:买|下单|拆|开箱)|购买前|买之前|下单前|担心|到时候|等收到")
RESOLVED = re.compile(r"(?:后来|随后|刚才|现在|原来|最后|又|已经|终于).{0,9}(?:找到了|找着了|看到了|找出来了|确认齐了|都在)|"
                      r"(?:找到了|找着了)[，,。!！]?\s*(?:没事|不用|不必)|虚惊一场|原来.{0,10}(?:夹|放|藏|压)在")
UNCERTAIN = re.compile(r"赠品|赠送|附赠|送的|试用装|小样|说不准|不确定|记不清|搞不清|分不清|可能|好像|好象|也许|是不是|会不会|看错")
NOT_INCIDENT = re.compile(r"(?:并非|不是|并没有|没有|并未|没)(?:发错|寄错|缺件|少件|漏发|少发)")
ARRIVAL_DAMAGE = re.compile(
    r"(?:收到|拿到|签收|拆箱|开箱)(?:货|包裹|快递)?(?:的时候|时候|时|那会儿|那一刻)"
    r"[，,\s]*(?:(?:我|就|才|便|已经|发现|看见|看到|一看|这只|这个|这件)\s*)*"
    r"(?:[\u4e00-\u9fff]{0,4}?(?:瓶(?:子|身|盖|口)?|罐(?:子|身|盖)?|杯(?:子|身|盖|柄)?|盒(?:子|盖)?|"
    r"外壳|外包装|商品|屏幕|把手|零件|配件|拉链|卡扣))"
    r"(?:(?:就|已(?:经)?|都|是|明显)\s*)*(?P<denial>并没有|并未|没有|没|不是|并非)?"
    r"(?:裂了|碎了|破了|坏了|破损|损坏|压瘪)")
DAMAGE_OBSERVER = re.compile(r"照片|图片|视频|通知|消息|好评|差评")
OTHER_DEFECT = re.compile(r"缺件|缺了|少了|漏发|发错|寄错|破损|损坏|裂了|碎了")
AFTER_USE = re.compile(r"(?:(?:清洗|机洗|手洗|刷洗|洗|使用|用)(?:了|过|完)?"
                       r"(?:[一两二三四五六七八九十半几\d]+(?:次|遍|回|天|个月|星期|周))?"
                       r"(?:以后|之后|后|完|过)|(?:洗完|用完|清洗完|洗过|用过|用了[一两二三几\d]+(?:次|天)))")
DISCOVERY = re.compile(r"(?:发现|注意到|看到|看见|看清|才知道|才发觉)")
USED_DEFECT = re.compile(r"开裂|裂(?:了|纹|缝|口)|破损|碎(?:了|裂)|变形|损坏|坏了|掉漆|剥落")
NO_OBSERVATION = re.compile(r"(?:没有|没|未曾|并未|不是|并非|未)(?:有|曾|再)?\s*$")

# Only positively distinguish recognisable product families. Different names, quantities
# or variants alone cannot establish that the wrong product was in the parcel.
PRODUCTS = (
    r"(?:绘图|画图|螺旋绘画|绘画)(?:套件|工具套装|工具|套装)",
    r"彩铅|彩色铅笔|颜色铅笔",
    r"耳机|耳麦", r"水杯|保温杯|马克杯|杯子", r"水壶|烧水壶",
    r"茶叶|红茶|绿茶|乌龙茶|白茶", r"咖啡豆|咖啡粉|咖啡",
    r"衬衣|衬衫", r"连衣裙|连身裙", r"背包|双肩包|书包", r"拖鞋|运动鞋|跑鞋",
    r"椅子|办公椅|座椅", r"笔记本电脑|平板电脑", r"笔记簿|记事簿|记事本",
    r"积木|拼插玩具", r"拼图|拼板玩具",
)
FAMILIES = tuple(re.compile(pattern, re.I) for pattern in PRODUCTS)


def counted_shortage(text, record):
    if not record:
        return None
    stated = COUNTED.match(text, record.end())
    if not stated or not stated[3].strip():
        return None
    observed = COUNT_OBSERVED.search(text, stated.end())
    actual = COUNTED.match(text, observed.end()) if observed else None
    if not actual:
        return None
    if re.search(r"(?:用|装|拿走|送人|丢|扔)(?:掉|完|了|过).{0,6}(?:一|两|几|[0-9])", text[:observed.start()]):
        return "receipt_issue"
    expected, received = number(stated[1]), number(actual[1])
    if expected is None or received is None or re.search(r"[、和与及]|另有|另含|" + NUMBER + r"[根支个套本件]", stated[3]):
        return "receipt_issue"
    if stated[2] != actual[2] or (actual[3].strip() and actual[3].strip() != stated[3].strip()):
        return "receipt_issue"
    if received == expected:
        return "not_reported"
    return "shortage" if received < expected else "receipt_issue"


VARIANT = r"(?:颜色|配色|尺码|码数|款式|规格)"
DISPATCH_ERROR = re.compile(rf"(?:发|寄|送)错(?:了|的)?{VARIANT}|{VARIANT}(?:给我|给)?(?:发|寄|送)错")
SELF_SELECTION = re.compile(rf"(?:自己|我)(?:下单时|当时|不小心|手滑)?(?:选|挑|拍|买)错|(?:自己|我)选的{VARIANT}(?:有点|偏|太)?(?:小了|大了|不合适)")


# Compare the buyer's two reported facts. Never interpret images, a catalogue
# default, or an alternative under consideration as the received variant.
VARIANT_FRAME = re.compile(
    r"(?P<ordered>订单(?:上|里|中)?|(?:购买|付款|交易)记录|我(?:给(?:孩子|家人|自己|父母|对象|朋友))?(?:当时|明明|原本|本来)?(?:拍|买|选|订|勾|要)(?:下|购)?(?:了|的)?|下单(?:时)?(?:选|勾|拍)?|订购)"
    r"|(?P<ordered_short>(?:拍|订|选|买)的(?:是)?)"
    r"|(?P<received>实收|实际收到|拿到手|收到|到手|包裹里|拆封|开箱|拆包|拆箱|拆开|实物|吊牌|寄来|发来|送来|寄过来|给我(?:发|寄|送)(?:成|了|来)?)")
SPEC_VALUES = {
    "颜色":re.compile(r"(?:藏青|酒红|墨绿|米白|奶白|象牙白|浅蓝|深蓝|灰蓝|玫红|宝蓝|粉红|天蓝|香槟金|玫瑰金|银色|金色|米色|咖色)(?:色)?|[杏黑白蓝红绿灰紫黄粉橙棕](?:色|(?=格(?:子|纹)|条纹|碎花|[，。！？,.;；!?\s]|$))"),
    "尺码":re.compile(r"(?<![a-z0-9])(?:xxxl|xxl|xl|xs|s|m|l)(?![a-z0-9])|(?:特大|加大|大|中|小)(?:码|号)|(?<![.0-9])[0-9]{1,2}(?:\.5)?\s*码",re.I),
    "花型":re.compile(r"(?:条纹|波点|圆点|格纹|碎花|纯色)(?=款|图案|花型|的|[，。！？,.;；!?\s]|$)"),
    "容量":re.compile(r"(?<![.0-9])[0-9]+(?:\.[0-9]+)?\s*(?:毫升|ml|升|l)(?![a-z])",re.I),
}
SPEC_UNIT = re.compile(r"(毫升|ml|升|l)$",re.I)

UNITS = {
    "容量": (("毫升", "ml", 1), ("升", "l", 1000)),
    "重量": (("毫克", "mg", 1), ("克", "g", 1000), ("千克", "kg", 1000000), ("公斤", "kg", 1000000)),
    "长度": (("毫米", "mm", 1), ("厘米", "cm", 10), ("米", "m", 1000)),
}
UNIT_SCALE = {unit: (axis, scale) for axis, rows in UNITS.items()
              for chinese, english, scale in rows for unit in (chinese, english)}
# Labels may use imperial units without stating US or Imperial fluid ounces.
# Their dimension is known even when an exact conversion is ambiguous.
UNIT_SCALE.update({"公升": UNIT_SCALE["升"], "公克": UNIT_SCALE["克"],
                   "公分": UNIT_SCALE["厘米"], "公尺": UNIT_SCALE["米"]})
UNIT_AXIS = {unit: axis for unit, (axis, _) in UNIT_SCALE.items()}
UNIT_AXIS.update({"液量盎司":"容量", "液体盎司":"容量", "fl oz":"容量", "fl. oz.":"容量",
                 "盎司":"重量", "磅":"重量", "英寸":"长度", "英尺":"长度"})
UNIT_NAMES = "|".join(re.escape(name) for name in sorted(UNIT_AXIS, key=len, reverse=True))
CHINESE_DIGITS = "零一二两三四五六七八九十百千"
INTEGER_LITERAL = rf"(?:[0-9]+|[{CHINESE_DIGITS}]+)"
SCALAR_LITERAL = rf"(?:[0-9]+(?:\.[0-9]+)?|[{CHINESE_DIGITS}]+(?:点[零一二三四五六七八九]+)?|半)"
FRACTION_LITERAL = rf"(?:{INTEGER_LITERAL}分之{INTEGER_LITERAL}|[0-9]+\s*[/⁄]\s*[0-9]+)"
MEASURE = re.compile(rf"(?<![a-z0-9.负万点分之又/⁄{CHINESE_DIGITS}])"
                     rf"((?:{INTEGER_LITERAL}又)?{FRACTION_LITERAL}|{SCALAR_LITERAL})"
                     rf"\s*({UNIT_NAMES})(?![a-z])(?P<half>半)?")
DIMENSION = r"(?:长(?:度)?|宽(?:度)?|高(?:度)?|厚(?:度)?|直径|尺寸|大小|重量|净重|净含量|容量|容积)"
COMPARISON = re.compile(rf"一样|一致|一回事|相同|等[于值价]|相等|换算|同一|一个{DIMENSION}|相当|"
                        r"(?:有|没|无)(?:有什么|什么|有)?(?:区别|差别|差异|差)|是不是|是同|"
                        r"(?:哪(?:一?个|款)|哪只).{0,5}(?:多装|装得多|装得更多|装水多)|一种规格|同种规格|(?:多|少|长|短|重|轻)(?:了|出)?多少|差多少|相差|哪个(?:更|比较)?(?:长|高|宽|厚|重|多|大)|算.{0,3}(?:发|寄)错|"
                        r"(?:算|是不是|是否).{0,3}少(?:发|给|装)(?:了)?(?:重量|容量|净重|净含量)")
OTHER_COMPARISON = re.compile(r"(?:价格|售价|邮费|运费|材质|款式|功能|质量|颜色|库存|成分|浓度|功效|型号|折扣|"
                              r"配方|含糖量|剂量|用量|热量|保质期|包装费|单价|性价比|划算|适合|合适吗|"
                              r"包邮|(?:能[否不能]*|是否)?(?:放得下|装得下|能装下|能放下)(?:吗|么|[?？]|$)|净重.{0,12}毛重|毛重.{0,12}净重)")
MEASURE_UNITS = {"容量": ("毫升", 1), "长度": ("毫米", 1), "重量": ("克", 1000)}
RECEIPT_CONTEXT = re.compile(r"订单|实收|实物|签收|下单|寄(?:来|到|的)|收(?:到|货)|错发|少发|发错|不符|少装")
ACTUAL_DEFECT = re.compile(r"缺的是|缺了|缺少|少了|漏发|实收.{0,8}(?:不同|错|不符)|破了|坏了|裂了|色差|尺寸偏|尺码偏|怎么(?:退|换)|登记少件")
FUTURE = re.compile(r"如果|假[如设使]|要是|万一|到时候|等收到|还没(?:有)?(?:买|下单|付款)|(?:打算|准备|考虑)(?:买|下单)|购买前|下单前")


def measure_value(raw):
    if raw == "半":
        return Decimal("0.5")
    if len(raw) > 18:
        return None
    if raw[0].isascii():
        return Decimal(raw)
    whole, _, fraction = raw.partition("点")
    total = number(whole)
    if total is None:
        total, digit = 0, None
        last_scale = 10000
        for char in whole:
            if char in DIGITS:
                if digit not in (None, 0):
                    return None
                digit = DIGITS[char]
            else:
                scale = {"十":10, "百":100, "千":1000}[char]
                if scale >= last_scale or digit == 0:
                    return None
                total += (digit or 1)*scale
                last_scale, digit = scale, None
        if re.search(r"[百千][一二两三四五六七八九]$", whole):
            return None  # 一百五 may mean 150 in speech.
        total += digit or 0
    return Decimal(str(total) + ("."+"".join(str(DIGITS[ch]) for ch in fraction) if fraction else ""))


def read_measure(match):
    raw = match[1]
    whole, separator, fraction = raw.partition("又")
    if not separator:
        fraction, whole = raw, ""
    if "分之" in fraction:
        denominator, numerator = fraction.split("分之")
    elif re.search(r"[/⁄]", fraction):
        numerator, denominator = re.split(r"\s*[/⁄]\s*", fraction)
    else:
        amount = measure_value(raw)
        if amount is None:
            return None
        return Fraction(amount) + (Fraction(1, 2) if match["half"] else 0)
    top, bottom = measure_value(numerator), measure_value(denominator)
    integer = measure_value(whole) if whole else 0
    if top is None or not bottom or integer is None or match["half"]:
        return None
    return Fraction(integer) + Fraction(top) / Fraction(bottom)


def quantity_string(amount):
    """Print a terminating decimal exactly or preserve its exact fraction."""
    factor = amount.denominator
    for prime in (2, 5):
        while factor % prime == 0:
            factor //= prime
    if factor != 1:
        return str(amount)
    result = format(Decimal(amount.numerator) / Decimal(amount.denominator), "f")
    return result.rstrip("0").rstrip(".") if "." in result else result


def compare_label_values(text):
    # Keep composite units, dimensions with exponents and pack totals out of a scalar comparison.
    if OTHER_COMPARISON.search(text) or re.search(r"每|平方|立方|正负|±|(?:至|到)\s*\d+\s*[-~～]|[×*%~～²³]|[负−-]\s*\d|/\s*(?:kg|ml|l|g|千克|升|克)", text):
        return None
    matches = list(MEASURE.finditer(text))
    if len(matches) != 2:
        return None
    first, second = matches
    if any(re.match(r"[23](?!\d)", text[m.end():]) or
           re.search(r"[0-9分之又/⁄]\s+$", text[:m.start()]) for m in matches):
        return None
    joining = text[first.end():second.start()]
    if not (COMPARISON.search(text) or re.fullmatch(r"\s*(?:也?就?是|为|=|等于|/)\s*", joining)):
        return None
    if "盎司" in (first[2], second[2]) and not re.search(r"净重|称重|重量盎司|常衡", text):
        return "请先核对标签的单位：fl oz（液量盎司）表示容量，oz（重量盎司）表示重量。"
    axis, other_axis = UNIT_AXIS[first[2]], UNIT_AXIS[second[2]]
    if axis != other_axis:
        if RECEIPT_CONTEXT.search(text):
            return None
        note = ""
        if {axis, other_axis} == {"重量", "容量"}:
            note = ("容量不能推出容器自重，可核对空杯或空瓶的标示重量。"
                    if re.search(r"本身|自重|空(?:杯|壶|瓶)|杯重|瓶重", text)
                    else "换算重量和容量还需要知道内容物的密度。")
        return f"{first[0]} 表示{axis}，{second[0]} 表示{other_axis}。两者衡量的属性不同，不能直接比较。{note}"
    if first[2] not in UNIT_SCALE or second[2] not in UNIT_SCALE:
        return None
    first_scale, second_scale = UNIT_SCALE[first[2]][1], UNIT_SCALE[second[2]][1]
    first_value, second_value = read_measure(first), read_measure(second)
    if first_value is None or second_value is None:
        return None
    left, right = first_value * first_scale, second_value * second_scale
    if left == right:
        return f"{first[0]} 等于 {second[0]}。按你提供的两个标示值换算，{axis}相同。"
    if RECEIPT_CONTEXT.search(text):
        return None  # Let the order workflow handle a reported discrepancy.
    unit, scale = MEASURE_UNITS[axis]
    difference = quantity_string(abs(left - right) / scale)
    larger = first if left > right else second
    return f"{first[0]} 和 {second[0]} 的{axis}不同。两者相差 {difference} {unit}，其中 {larger[0]} 较大。"


def specification_explanation(question):
    if (re.search(r"(?:别人|朋友|家人|同事|亲友|他人)(?:帮我|替我|给我|代我)(?:买|订|拍|下单)",question)
            and re.search(r"怎么(?:确定|确认|核对|判断)|怎么查|不(?:清楚|确定)|如何核对",question)
            and re.search(r"实物|拿到|收到|手里|手头|标签",question)):
        return "请购买人核对订单里的商品名称、型号和规格，再与手上商品的标签或本体标记逐项比对。若暂时看不到订单，单凭实物无法确认购买时选的是哪一款。"
    text = normalize("NFKC", question).lower()
    defect = ACTUAL_DEFECT.search(text)
    # A defect within a future clause is a policy question.
    if defect and (AFTER_USE.search(text) or not FUTURE.search(text, 0, defect.start())):
        return None
    if not defect:
        answer = compare_label_values(text)
        if answer:
            return answer
    policy_topic = re.search(r"不(?:一样|符|一致|合适)|(?:寄|发|送)错|缺件|缺少|少发|破损|坏了|退换",text)
    receipt_policy = (re.search(r"收到|到货|签收|实收|实物|到手",text)
                      and re.search(r"售后|登记|反馈|退货|换货|找谁处理",text))
    if FUTURE.search(text) and (policy_topic or receipt_policy or defect):
        past = re.split(r"如果|假[如设使]|要是|万一|到时候|等收到",text,maxsplit=1)[0]
        if not re.search(r"(?:已|刚|实际|确实)(?:经|刚)?(?:收到|签收|拆|拿到)|(?:我|昨天|今天)(?:已经)?(?:收到|签收|拆包)",past):
            return "收货时可以先对照订单所选规格、商品标签和包装清单。发现实物有出入或损坏，可在对应订单选中商品登记问题，并说明实际收到的情况。"
    if re.search(r"没(?:有)?|找不到|看不清",text) and re.search(r"容量|净重|尺寸",text) and re.search(r"标[记签注识]|刻度",text) and re.search(r"核对|核实|判断|怎么比",text):
        return "先核对订单规格与实物的型号、商品标签或说明书。标示缺失时，仅凭外观无法确定实物规格，可提供型号和标签信息进一步核对。"
    return None


def reported_variant_difference(text):
    if re.search(r"别人|外箱|箱体|外包装|包裹尺寸|朋友的|同事的|(?:(?:没|未|不)曾?|并未)(?:拍|下单|买|订|选)",text) or NON_OWNER.search(text):
        return None
    text = semantic_text(normalize("NFKC",text).lower())
    comparison = re.sub(r"不(?:完全)?(?:一致|相符)|并非(?:一致|相符)|不是(?:一致|相符)", "有差异", text)
    if re.search(r"不是|并非|没有|没收到|未收|还没|尚未|别的|另一单|另外一|打算|想要|准备|可选|或者|还是|如果|假如|可能|好像|疑似|也许|图片|网页|屏幕|外盒|盒身|包装(?:盒|袋|纸|是|颜色)|赠品|配件|是不是|不同光线|色差|换成|换到|拍照|比起|相符|一致|一模一样",comparison):
        return None
    # “蓝格纹是我订的” places the purchased value before the order verb.
    value_expr = "|".join(p.pattern for p in SPEC_VALUES.values())
    text = re.sub(rf"(?P<value>{value_expr})(?:格子|格纹|条纹|碎花)?是我(?:当时)?(?:订|拍|买|选)的",r"我订的\g<value>",text)
    frames = list(VARIANT_FRAME.finditer(text))
    sides = {"ordered":{},"received":{}}
    for i,frame in enumerate(frames):
        clause=text[frame.end():frames[i+1].start() if i+1<len(frames) else len(text)]
        clause=re.split(r"[。！？?；;]|但是我|不过我",clause,maxsplit=1)[0]
        for axis,pattern in SPEC_VALUES.items():
            for value in pattern.findall(clause):
                value=value.replace(" ","")
                if axis=="容量":
                    number=SPEC_UNIT.sub("",value)
                    value=str((Decimal(number)*(1000 if SPEC_UNIT.search(value)[0] in ("升","l") else 1)).normalize())
                elif axis=="尺码":
                    value={"小码":"s","小号":"s","中码":"m","中号":"m","大码":"l","大号":"l"}.get(value,value)
                elif axis=="颜色":
                    value=value.removesuffix("色")
                sides["ordered" if frame.lastgroup=="ordered_short" else frame.lastgroup].setdefault(axis,set()).add(value)
    for axis,ordered in sides["ordered"].items():
        actual=sides["received"].get(axis,set())
        if len(ordered)==len(actual)==1 and actual!=ordered:
            return axis
    return None


CONFIRMED_MATCH = re.compile(r"(?:实物.{0,6}订单|订单.{0,6}实物)(?:上|里|写的|标的)?(?:都是|均为|相同|一致|一样)")
CHANGE_MIND = re.compile(r"(?:本来|原来|其实|实际)(?:想|需要|要)|(?:想|要|怎么)(?:改|换|退|重新选)")
SIZE_SELECTION = re.compile(r"(?:买|选|订|拍)(?:偏|得)?[大小](?:了|一[个号码]|半[个号码])")
MIS_SIZED = re.compile(r"(?:估|量)(?:偏|得)?[大小]了(?:半|一|两|二|三)?(?:个)?(?:号|码)|(?:少|多)(?:选|订|拍|买)了?[一二两三半\d]+[个号码]|(?:自己|我)(?:当初|当时)?(?:选|买|订|拍)[大小]了")
LOST_TAG = re.compile(r"(?:标签|吊牌|铭牌|标贴|尺码标)(?:被|已经|给|不小心|都|我|不慎)*(?:撕|扯|剪|弄|丢)(?:下|掉|坏|没|失|丢)|(?:找不到|没有|没找到)(?:实物的?)?(?:标签|吊牌|铭牌|标贴|尺码标)")
NON_OWNER = re.compile(r"(?:朋友|同事|同学|邻居|室友|别人|家人)(?:的(?:这|那)?(?:件|款|单|商品|衣服|鞋|订单|包裹)|(?:说|问|讲)(?:我|他|她)?)")
NEGATED_SELECTION = re.compile(r"(?:没(?:有)?|并非|不是|并不是|并未)(?:我|自己)?(?:把.{0,6})?(?:买|选|订|拍|点|勾|估|量)(?:偏|得)?(?:大|小|错)")
PROXY_RECEIPT = re.compile(r"(?:替我|帮我|给我|代我)(?:代(?:为)?)?(?:签收|收件|收货|收了|收的|拿了快递)")
OWN_CHOICE = re.compile(r"(?:是我|我自己|自己在.{0,5})(?:当时|亲自|下单时)?(?:选|按|点|拍|订|勾|挑)")
NEW_CHOICE = re.compile(r"(?:想|准备|打算|需要).{0,9}(?:换|改|重选|重买|买[一二两三四五六七八九\dA-Za-z大小])",re.I)


# These anchors locate a claimed selection and an observed item. They do not
# imply that two unrecognised surface finishes or product versions differ.
CHOICE_CLAIM = re.compile(r"我(?:这单|当时)?(?:买|订|选|勾|拍)的(?:是)?|这单(?:勾|选)的|订单.{0,4}(?:勾|选|标|写)")
ITEM_OBSERVATION = re.compile(r"(?:盒子|包裹|快递)(?:已|刚)?拆了(?:却|竟然)?是|(?:衣服|鞋子|商品)?(?:侧标|内标|领标|鞋标)(?:上)?(?:标|写|印)(?:着|的)?")
CHOICE_SLIP = re.compile(r"(?:付款|结账|下单|选购)时.{0,5}(?:没看仔细|看岔|没留意|没注意).{0,3}(?:选|挑|勾|拍)(?:成|了)")
OBSERVATION_EXCLUSION = re.compile(r"别人的|上一单|上次|另一单|页面|展示|图片|广告|示意|照片|外盒|外包装|灯光|光线|两面|另一面|内外|正反|并非|其实一样|完全一样|都(?:是|写)|相同|一致|没问题|不想换|不用换")

def variant_eligible(text):
    """A learned suggestion can ask for confirmation, never create an incident."""
    # A recipient in “我给家人买的” is not the person reporting the incident.
    ownership = re.sub(r"我(?:给|替|帮)(?:家人|朋友|同事|同学|室友|妈妈|爸爸)(?=买的|订的|拍的)", "我", text)
    if (len(text)>240 or THIRD_PARTY.search(ownership) or NON_OWNER.search(ownership) or HYPOTHETICAL.search(text)
            or NEGATED_SELECTION.search(text)
            or re.search(r"(?:不用|不必|无需|不需要)(?:再)?(?:登记|反馈|报修)|误会.{0,5}(?:发错|寄错)|没下单|还没买|(?<!是)不是我|并非我|没有选错|别人|网友|评价|评论|购买前|查物流|运费|价格|库存|有货|现货|(?:想|准备|打算)再(?:买|选|订|拍)|多少钱|成分|洗法|清洗|护理|材料|破损|破了|缺件|少件|保养",text)):
        return None
    if re.search(
        r"^(?:我想问|请问)?\s*(?:拆开|打开)(?:快递|包裹|包装|箱子).{0,8}(?:能看见|能看到|能找到|会有|有没有)"
        r"(?:.{0,4}随(?:货|箱|件))?(?:附|送|带)",text
    ):
        return None
    if SHORT_COUNT.search(text) and not re.search(VARIANT,text):
        return None
    received = re.search(r"(?:货|包裹|快递|衣服|鞋子?|东西)到了|(?:已经|都|刚刚)(?:到|拆)(?:了|货了)|收到|签收|拆封|拆开|到手|到货|寄来|送来|包裹|快递|实物|实收|实到|吊牌|货单|标签|发来|发的|发过来|寄过来|寄的|发成|寄成|送的|发货|寄货|给我|给的|拿到|拿回|货不对版|寄到|送到|发到|拆包|拆箱",text)
    selection = re.search(r"我.{0,12}(?:选|买|挑|订|拍|勾|点|按|下单|付款)|自己.{0,8}(?:选|买|挑|订|拍|勾|点|按)|手滑|不小心|误选|点错|勾错|买错|拍错|选错|选小|选大|订错|挑错|穿不下|下单时|付款时|尺码买",text)
    semantic = semantic_text(text)
    return (received or "实物" in semantic or PROXY_RECEIPT.search(text) or ITEM_OBSERVATION.search(text), selection or re.search(SLIP,text)
            or SIZE_SELECTION.search(text) or (received and MIS_SIZED.search(text)) or (CONFIRMED_MATCH.search(semantic) and CHANGE_MIND.search(text)))


def variant_proposal(text):
    frame = variant_eligible(text)
    if not frame or not any(frame):
        return None
    received,selection = frame
    model = variant_weights()
    ranked = sorted(zip(logits(routing_text(text),model),model["labels"]),reverse=True)
    score,label = ranked[0]
    if UNCERTAIN.search(text) or re.search(UNSURE,text):
        # Uncertain ownership never authorizes a sender- or buyer-specific action.
        variant_frame = re.search(r"规格|尺码|码数|颜色|色号|型号|款式|哪(?:一|个)?款|选错|点错|买错|拍错|发错|寄错|发反|寄反|勾错",text)
        if (received or re.search(ORDER_RECORD,text)) and (variant_frame or re.search(SLIP,text)) and not re.search(r"赠品|小样|试用装|附赠|有毒|过敏|受伤|还没收|没到货|未签收",text):
            return "variant_uncertain_check"
        return None
    # Two independent statements resolve responsibility even when the router abstains.
    if (received and MIS_SIZED.search(text) and re.search(r"(?:跟|和|与)订单(?:上|所选|里)?(?:完全)?(?:一样|一致|相符)", text)
            and re.search(r"是我|我自己", text) and re.search(r"想换|怎么换|要换|想退|怎么退", text)):
        return "variant_selection_check"
    if not OBSERVATION_EXCLUSION.search(text):
        if label=="delivery" and CHOICE_CLAIM.search(text) and ITEM_OBSERVATION.search(text):
            return "variant_compare_check"
        if label=="selection" and selection and CHOICE_SLIP.search(text) and re.search(r"想换|换成|能换|可不可以换|可以换",text):
            return "variant_selection_check"
    if label=="delivery" and received and reported_variant_difference(text):
        return "variant_delivery_check"
    if (label=="selection" and selection and OWN_CHOICE.search(text) and NEW_CHOICE.search(text)
            and (received or re.search(ORDER_RECORD,text))):
        return "variant_selection_check"
    if label=="selection" and selection and (CONFIRMED_MATCH.search(semantic_text(text)) or MIS_SIZED.search(text)) and re.search(r"改|再(?:买|选)|重新|换|退",text):
        return "variant_selection_check"
    if score-ranked[1][0] < model["minimum_margin"].get(label,float("inf")):
        if label in ("delivery","selection") and received and re.search(r"却|反而|不对|不一样|不同|不符|对不上|不一致|怎么成",text):
            return "variant_compare_check"
        return None
    if label=="delivery" and received:
        return "variant_delivery_check"
    if label=="selection" and selection:
        return "variant_selection_check"
    return None


@lru_cache(maxsize=1)
def variant_weights():
    return json.loads(Path(__file__).with_name("variant-routing-model.json").read_bytes())


def matching_size_return(text):
    """A fit complaint can coexist with correct fulfilment of the ordered size."""
    evidence = semantic_text(normalize("NFKC", text).lower())
    same = re.search(r"(?:实物(?:和|跟|与)订单|订单(?:和|跟|与)实物)(?:上|里|的尺码)?"
                     r"(?:都(?:写|标|是)|均(?:写|标|为))(?:着|的|是)?\s*", evidence)
    stated_equal = re.search(r"(?:实物(?:的)?(?:尺码|码数)?(?:和|跟|与)订单|订单(?:所选)?(?:尺码)?(?:和|跟|与)实物)"
                             r"(?:上的?|所选的?|码数|尺码|的)?(?:完全)?(?:一样|一致|相符)", evidence)
    if not stated_equal and not (same and SPEC_VALUES["尺码"].match(evidence, same.end())):
        return False
    if (THIRD_PARTY.search(text) or HYPOTHETICAL.search(text) or UNCERTAIN.search(text)
            or re.search(UNSURE, text) or re.search(r"发错|寄错|损坏|破了|缺件|少件|不想换|不用换|(?:颜色|款式|数量).{0,5}(?:不对|不符|有误|不一致|错)", text)):
        return False
    return bool(re.search(r"勒|紧|松|穿不下|不合身|偏大|偏小|太大|太小|挤脚|磨脚", text)
                and re.search(r"(?:想|要|换|改).{0,6}(?:[大小]一[号码]|[大小]码|宽松|合身|换码|换货|退货|别的尺码)", text))


def measured_receipt(text):
    """Bind each length to its source before asking for a measurement check."""
    if not variant_eligible(text) or re.search(r"没量|未量|还没量|估计|大约|如果|尺寸图|平方|立方|[×~～±²³]|包装|身高|房间|桌面|墙面|预留", text):
        return None
    normalized = normalize("NFKC", text).lower()
    lengths = list(MEASURE.finditer(normalized))
    if len(lengths) != 2 or any(UNIT_AXIS[m[2]] != "长度" or m[2] not in UNIT_SCALE for m in lengths):
        return None
    first, second = lengths
    source = first.string[:first.start()]
    observation = first.string[first.end():second.start()]
    if not re.search(r"订单|凭条|小票|订的|下单|拍的|买的", source) or not re.search(r"实测|量出|卷尺|量了|量下来|量起来", observation):
        return None
    axes = set(re.findall(r"长(?=度)|宽|高|厚|直径|半径", normalized))
    if len(axes) > 1 or re.search(r"我家|自己的|自家|手腕|脚长|床架|桌子|柜子|抽屉|身长|肩宽|腰围|腿长|臂长|空间|余量|占地", observation):
        return None
    amounts = [read_measure(m) for m in lengths]
    if any(value is None or value <= 0 for value in amounts):
        return None
    if amounts[0]*UNIT_SCALE[first[2]][1] == amounts[1]*UNIT_SCALE[second[2]][1]:
        return None
    return (f"你说订单标的是{first[0]}，实测是{second[0]}。请先核对量的是同一处，"
            "按商品说明的起止位置再量一次。若仍有差异，可在对应订单登记商品问题，附上规格和带刻度的实物照片。")


def fulfilled_but_unsuitable(text):
    if not variant_eligible(text) or re.search(UNSURE,text) or re.search(r"没发对|没寄对|不一致|不相符|并不|发错|寄错|还没收到",text):
        return False
    fulfilled = re.search(r"(?:寄来|收到|送来|发来)的?(?:跟|与|和)(?:订单|清单|小票)(?:完全)?(?:一致|相符|一样)|(?:商家|店家|卖家)(?:发|寄|送)(?:得|的)?(?:对|没错)",text)
    mismatch = re.search(r"(?:是我|我自己)(?:把|将).{1,14}(?:记成|记反|弄反|看反|记错)|我(?:其实|实际|真正|原本)(?:需要|缺|要的?是)",text)
    return bool(fulfilled and mismatch)

def variant_incident(text):
    if matching_size_return(text) or fulfilled_but_unsuitable(text):
        return "variant_exchange"
    uncertainty_text=re.sub(r"送的(?=(?:跟|和|与)我(?:选|拍|买|订))","实收",text)
    if (UNPACKED.search(text) and not (THIRD_PARTY.search(text) or HYPOTHETICAL.search(text)
            or UNCERTAIN.search(uncertainty_text) or re.search(UNSURE,text) or NOT_INCIDENT.search(text) or RESOLVED.search(text))
            and re.search(r"不(?:一样|符|一致|相符)|有(?:差别|差异)|对不上|(?:发|寄|送)错码|登记|反馈|反映|(?:从|在|去)哪(?:里|儿)?(?:填|报)",text)
            and reported_variant_difference(text)):
        return "wrong_item"
    wrong = DISPATCH_ERROR.search(text)
    if not wrong:
        # Bind the sender and the error inside the same assertion. Mentions
        # of a warehouse elsewhere do not assign the buyer's error to it.
        for clause in re.split(r"[，,；;。！？!?]",text):
            actor_error = re.search(rf"(?:卖家|商家|店家|店里|仓库|发货员)(?:给我|把|给|打包时)?(?:配|拣|捡|装|挑)错(?:了|的)?{VARIANT}",clause)
            if not actor_error:
                actor_error = re.search(rf"(?:卖家|商家|店家|店里|仓库|发货员)[^我]{{0,14}}{VARIANT}.{{0,4}}(?:搞反|弄反|发反|寄反|弄错|搞错|发岔|发串|寄串)",clause)
            # “卖家寄给我的衣服颜色搞反” uses 我 as recipient.
            if not actor_error:
                actor_error = re.search(rf"(?:卖家|商家|店家|仓库)(?:寄给|发给|送给)我(?:的)?.{{0,6}}{VARIANT}(?:搞反|弄反|发反|寄反|弄错|搞错|发岔)",clause)
            if not actor_error:
                continue
            if re.search(r"没|未|不|并非|自己|是不是|是否|听说|别人|朋友|评价",clause):
                continue
            if (not THIRD_PARTY.search(text) and not NON_OWNER.search(text) and not HYPOTHETICAL.search(text) and not UNCERTAIN.search(text)
                    and not re.search(r"没收到|还没收|尚未收|开玩笑|后来发现|看错了",text)
                    and (UNPACKED.search(text) or re.search(r"取完快递|已经签|取件后",text))):
                return "wrong_item"
    if not wrong and not SELF_SELECTION.search(text):
        return None
    if THIRD_PARTY.search(text):
        return None
    if HYPOTHETICAL.search(text) or re.search(r"还没(?:有)?收到|尚未收货",text):
        return "issue_policy" if wrong else None
    if SELF_SELECTION.search(text) and re.search(r"换(?:货|一|个|成|大|小)|退换",text):
        if not re.search(r"(?:不是|并非|并不是)(?:我)?自己(?:选|挑|拍|买)错",text) and (
                not wrong or NO_OBSERVATION.search(text[:wrong.start()])):
            return "variant_exchange"
    if wrong and UNPACKED.search(text) and not (NO_OBSERVATION.search(text[:wrong.start()]) or
            UNCERTAIN.search(text) or NOT_INCIDENT.search(text) or RESOLVED.search(text)):
        return "wrong_item"
    return None


COUNT_UNIT = r"[包袋盒瓶罐支根枚颗件套本只双片张把个]"
SHORT_COUNT = re.compile(rf"(?:短缺|缺(?:的|少|了)?|少(?:了|寄了?|发了?|装了?)?|漏(?:寄|发|装)(?:了)?)\s*({NUMBER})\s*({COUNT_UNIT})(?!装)")
COUNTED_DELIVERY = re.compile(rf"(?:只|仅)(?:有|收到|拿到|点(?:到|出)|数(?:到|出)|给(?:了)?|装(?:了)?|剩)?\s*({NUMBER})\s*({COUNT_UNIT})(?!装)")
PACK_SIZE = re.compile(rf"({NUMBER})\s*({COUNT_UNIT})装")


ORDER_COUNT = re.compile(rf"(?:我(?:当时)?(?:买|订|拍)(?:下)?(?:了|的是|的)?|订单(?:上)?(?:写着|写的|显示|是)|(?:本来|原本|按单|按清单)?应(?:该)?有)\s*({NUMBER})\s*({COUNT_UNIT})")
ARRIVAL_COUNT = re.compile(rf"(?:实际收到|实收|只(?:给我)?(?:装|寄|发|送|给|拿到|收到|点到|数到)|(?:箱子|盒子|包裹|里面)(?:里)?只有|(?:我)?(?:数|点|清点)(?:了(?:一下)?|过|完|下来|一数|一点)?[，,\s]*(?:结果)?(?:只|仅|才)(?:有|剩)?)"
                           rf"(?:了|来)?\s*({NUMBER})\s*({COUNT_UNIT})(?!装)")


def bound_count_report(text):
    """Compare separately grounded purchase and delivery counts in either order."""
    orders, arrivals = list(ORDER_COUNT.finditer(text)), list(ARRIVAL_COUNT.finditer(text))
    if len(orders) != 1 or len(arrivals) != 1:
        return None
    order, arrival = orders[0], arrivals[0]
    if order[2] != arrival[2]:
        return None
    object_names = []
    for mention in (order, arrival):
        name = re.match(r"(?:装的?)?([\u3400-\u9fff]{1,10})(?=[，,。；;！？!?]|$)", text[mention.end():])
        if name and name[1] not in ("装", "而已"):
            object_names.append(name[1])
    if len(object_names) == 2 and object_names[0] != object_names[1]:
        return None
    expected, actual = number(order[1]), number(arrival[1])
    if expected is None or actual is None or actual >= expected:
        return None
    if re.search(r"赠品|配件|另一(?:单|款)|分开发|分批|没到|没收|并非|不是|退了|吃了|用掉|已经补|不缺|没少|没有少|没漏|没缺|都到齐", text):
        return None
    if THIRD_PARTY.search(text) or NON_OWNER.search(text) or RESOLVED.search(text):
        return None
    if HYPOTHETICAL.search(text):
        return "issue_policy"
    if UNCERTAIN.search(text) or re.search(UNSURE, text):
        return "receipt_issue"
    # Require a request about missing contents; a bare comparison may span products.
    if re.search(r"少(?:了|寄|发|的)|漏(?:发|寄|装)|缺(?:了|的|少)|没给够|数量不对|售后|登记", text):
        return "shortage"
    return None


def shipment_shortfall(text):
    """Distinguish missing sale units from a different labelled package size."""
    listed=re.search(rf"({NUMBER})({COUNT_UNIT})(?:一起卖|一组|一套|装)",text)
    held=re.search(rf"(?:手(?:头|里)|到手|实收)(?:才|只(?:有)?|就)({NUMBER})({COUNT_UNIT})",text)
    deficit=re.search(rf"(?:还差|还缺|缺了|少了)({NUMBER})({COUNT_UNIT})",text)
    if (listed and held and deficit and listed[2]==held[2]==deficit[2]
            and not re.search(r"吃|喝|用掉|用完|退了|扔|送人|想买|手头有|还没|没收|没差|不是|库存|预算|凑单|补货",text)
            and not (THIRD_PARTY.search(text) or NON_OWNER.search(text) or HYPOTHETICAL.search(text) or UNCERTAIN.search(text))):
        total,received,missing=(number(m[1]) for m in (listed,held,deficit))
        if None not in (total,received,missing) and missing>0 and total==received+missing:
            return "shortage"
    if grounded := bound_count_report(text):
        return grounded
    if not (UNPACKED.search(text) or re.search(r"打开(?:箱|盒|快递|包裹)|实收|清点",text)):
        return None
    counted = COUNTED_DELIVERY.search(text)
    missing = SHORT_COUNT.search(text)
    if not missing:
        return None
    if (THIRD_PARTY.search(text) or NON_OWNER.search(text) or RESOLVED.search(text)
            or NO_OBSERVATION.search(text[:missing.start()]) or NOT_INCIDENT.search(text)
            or re.search(r"(?:吃|喝|用|送人|转卖|扔|丢)(?:掉|完|了)(?:[零一二两三四五六七八九十半几\d]+|一部分)",text[:missing.start()])
            or re.search(r"也没少|并没少|没(?:有)?缺|已(?:经)?补齐|已经齐了|没有少|原来.{0,8}齐了",text)):
        return "not_reported"
    if HYPOTHETICAL.search(text):
        return "issue_policy"
    if UNCERTAIN.search(text) or re.search(UNSURE,text):
        return "receipt_issue"
    deficit = number(missing[1])
    if deficit is None or deficit<=0:
        return "receipt_issue"
    if not counted:
        return "shortage" if not re.search(r"少(?:选|买|拍|订)|缺货|库存|应该少|还能少|送的|赠品|少买",text) else None
    if counted[2]!=missing[2]:
        return "receipt_issue"
    found=number(counted[1])
    if found is None:
        return "receipt_issue"
    pack=PACK_SIZE.search(text,0,counted.start())
    if pack and pack[2]==counted[2] and number(pack[1])!=found+deficit:
        return "receipt_issue"
    return "shortage"


def receipt_observation(text):
    if shortfall:=shipment_shortfall(text):
        return shortfall
    if (re.search(r"(?:拆包|拆箱|开箱|收到货|签收)[^。；？！]{0,9}(?:发现|一看)错寄(?:成|来)",text)
            and not (THIRD_PARTY.search(text) or HYPOTHETICAL.search(text) or RESOLVED.search(text)
                     or re.search(r"(?:还没|没|未)(?:收到|拆包|拆箱|签收)|评论|评价|网友|别人",text))):
        return "wrong_item"
    expected = EXPECTED.search(text)
    arrived = ARRIVED.search(text, expected.end()) if expected else None
    record = PACKING_RECORD.search(text)
    opened = UNPACKED.search(text) or re.search(r"(?:^|[，,。；;])\s*(?:我)?实收.{1,12}", text)
    counted = counted_shortage(text, record) if opened else None
    if not counted:
        # Bind counts to the purchased unit and the explicitly opened shipment.
        # A different package size or an accessory quantity cannot prove shortage.
        units = r"[包袋盒瓶支件套本只双]"
        pair = re.search(rf"(?:订|拍|买|下单)(?:了|的是|的)?\s*({NUMBER})\s*({units})(?:[，,。；;\s]|$)"
                         rf".{{0,14}}?(?:拆(?:开|包|箱)|打开(?:箱|盒|快递|包裹)|实收|收到|到手)"
                         rf".{{0,5}}?(?:只有|仅有|只剩|仅收到)\s*({NUMBER})\s*\2", text)
        if pair and (n:=number(pair[1])) is not None and (m:=number(pair[3])) is not None and n>m:
            counted="shortage"
    missing = bool(record and opened and ABSENCE.search(text))
    damage = ARRIVAL_DAMAGE.search(text)
    if not (missing or arrived or counted or damage):
        after = AFTER_USE.search(text)
        if after:
            # Bind the defect to the observation after use, not to unrelated sentences.
            discover = DISCOVERY.search(text, after.end(), after.end()+14)
            if discover:
                clause = re.split(r"[，,。；;！？!?]",text[discover.end():],maxsplit=1)[0]
                defect = USED_DEFECT.search(clause[:24])
                if defect:
                    if (THIRD_PARTY.search(text) or NO_OBSERVATION.search(text[:discover.start()]) or
                            NO_OBSERVATION.search(clause[:defect.start()]) or DAMAGE_OBSERVER.search(clause)
                            or re.search(r"(?:不必|不用|不想|不要)(?:再)?(?:登记|申请|报修)",text)):
                        return "not_reported"
                    if HYPOTHETICAL.search(text) or re.search(r"可能会|会不会|是否会",clause):
                        return "post_use_policy"
                    return "post_use_issue"
        return None
    if THIRD_PARTY.search(text):
        return "not_reported"
    if HYPOTHETICAL.search(text):
        return "issue_policy"
    if RESOLVED.search(text) or NOT_INCIDENT.search(text) or ((missing or counted) and UNCONFIRMED_CONTENT.search(text)):
        return "not_reported"
    if damage and not (missing or arrived or counted):
        if DAMAGE_OBSERVER.search(damage.group()) or re.search(r"(?:并非|不是|并没有|没有|尚未|还未|并未|还没|没)\s*$",text[:damage.start()]):
            return "not_reported"
        if damage["denial"]:
            remainder = text[damage.end():]
            other = any(not re.search(r"(?:并非|不是|没有|并未|未|没)\s*$",remainder[:m.start()])
                        for m in OTHER_DEFECT.finditer(remainder))
            return "issue" if other else "not_reported"
        return "receipt_issue" if UNCERTAIN.search(text) else "issue"
    if UNCERTAIN.search(text) or ((missing or counted) and arrived):
        return "receipt_issue"
    if counted:
        return counted
    if missing:
        return "shortage"
    # A bundle may legitimately contain accessories. Treat its contents as a
    # mismatch only when the buyer explicitly contrasts the actual item.
    if not re.search(r"却|竟|结果|反而|但是|可是|而是|实际|不是|不一样|不一致|不符|完全不同", text):
        return "receipt_issue"
    ordered = {i for i, pattern in enumerate(FAMILIES) if pattern.search(expected["item"])}
    delivered = {i for i, pattern in enumerate(FAMILIES) if pattern.search(arrived["item"])}
    return "wrong_item" if len(ordered) == len(delivered) == 1 and ordered.isdisjoint(delivered) else "receipt_issue"
