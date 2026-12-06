"""Answer a single scoped dimension from the selected product's catalogue."""
import re
from unicodedata import normalize

from receipt_observation import MEASURE, UNIT_SCALE, quantity_string, read_measure

DETACHABLE = re.compile(
    r"(?P<part>帽子|帽兜|帽檐|内胆|内衬|杯盖|肩带|坐垫|外罩|电池).{0,6}"
    r"(?:能不能|能|可不可以|可以|可否|是否可|可|能否)(?:单独)?(?:拆|卸|取)"
)
INCLUDED = re.compile(
    r"(?:带不带|有没有(?:送|附|带|配)|会不会(?:送|附|带|配)|随(?:箱|件|货)附|附送|附带|标配|"
    r"内含|含不含|包不包括|是否(?:配|附|带)|(?:里面|盒里|箱里|买回来|到手).{0,6}(?:有|送|附|带|配))"
)
ACCESSORY = re.compile(
    r"膨胀(?:螺丝|螺钉|螺栓|管)|螺丝|螺钉|螺栓|挂钩|充电器|数据线|电池|转接头|固定件|"
    r"(?:固定|压书|压页|书页|防风|弹簧)?夹(?:子|片)?(?=[吗么呢呀啊？?。！，,、]|$)"
)
PART_PRESENCE = re.compile(
    r"(?:有没有|有无|是否有|有没有带|配不配|有没有配).{0,14}$"
)
CLIP = re.compile(r"夹(?:子|片)?$")
CLIP_COUNT_QUERY = re.compile(
    r"(?:几|多少)(?:个|只|枚|颗|件).{0,14}夹(?:子|片)?|夹(?:子|片)?.{0,16}(?:几个|几只|几枚|多少件|多少枚|数量)"
)
BATTERY_SPEC_QUERY = re.compile(r"电池(?:规格|型号|配置)|(?:几|多少)节.{0,6}(?:几号|电池)|(?:几号|什么型号|哪(?:一)?种|什么样)的?电池")
INCLUSION_QUESTION = re.compile(r"带不带|含不含|包括不包括|有没有(?:送|附|带|配)|随箱|附带|附送|另买|自备")
HOLE_INSIDE = re.compile(r"(?:内径|内(?:圈|环|孔)(?:有效|最小|最大)?直径)$")
INNER_CIRCLE = re.compile(
    r"(?:戒口|戒圈|戒环|戒指|指环|耳圈|环口|圆孔|管口).{0,18}"
    r"(?:里面|里边|内侧|内缘|内边|内沿|内圈|内径)"
    r"|(?:内侧|内边|内沿|内缘|内圈|内径).{0,12}(?:戒口|戒圈|戒环|戒指|指环|耳圈|环口|圆孔|管口)"
)
INCLUSION_EVIDENCE = re.compile(r"清单|附带|附送|随附|附有|包装内|配件|自备|标配|内含|另购")
MEASUREMENT_REQUEST = re.compile(r"几(?:厘米|毫米|米|公分)|多少|多[长宽厚]|间距|间隔|尺寸|长度|厚度|相距|隔多")
FOLDED = re.compile(r"叠起|折起|折叠|叠放|合拢|折起来|收起|折好|折完")
SPAN = re.compile(r"(?:单[边侧翼]|一[边侧翼]).{0,5}(?:竿|杆)|(?:晾衣|晾晒|挂衣|晾)杆.{0,6}(?:单[边侧翼]|一[边侧翼])")
SIZE_LIMIT = re.compile(r"(?P<maximum>不超过|不大于|最多|至多)|(?P<strict_max>不到|小于)|"
                       r"(?P<over>超过|大于)|(?P<minimum>至少|不小于|不少于|够不够)|"
                       r"(?P<bigger>大不大于)|(?P<reach>有(?:没有)?|够|到)|(?P<over_short>过)")
MULTIPLE = re.compile(r"或(?:者)?|还是|分别|分别要|各自|同时|以及|顺便|另外|还想问|还有个|另一款|展开.{0,6}折叠|承重|撑得住|会断|结实")
RANGE = re.compile(r"[~～×x*±²³至到]$")
MEASUREMENT_CUES = {
    "衣身后中长": re.compile(r"(?:后领|后脖子|后颈|背面.{0,4}领).{0,14}(?:下摆|衣摆|下缘)"),
    "背孔左右间隔": re.compile(r"(?:背面|背后|后面|挂|安装|两[个颗]).{0,8}(?:孔|钉|眼).{0,8}(?:左右|中心|之间|间距|相隔|相距|隔多)"),
}
UNIT_DISPLAY = {"m": "米", "cm": "厘米", "mm": "毫米"}


def missing_information(question, fields):
    if re.search(r"别问|不问|不用(?:查|看)|先不|我不想", question):
        return None
    if (match := DETACHABLE.search(question)) and not any(
        match["part"] in field or re.search(r"可拆|拆卸|结构|清洁|洗护|说明书", field)
        for field in fields
    ):
        return f"当前规格的资料未说明{match['part']}能否拆卸。"
    for clause in re.split(r"[，,。；;！？?]",question):
        part = ACCESSORY.search(clause)
        if not part:
            continue
        if (part[0]=="电池" and BATTERY_SPEC_QUERY.search(clause)
                and not INCLUSION_QUESTION.search(clause)):
            continue
        included = bool(INCLUDED.search(clause))
        present = PART_PRESENCE.search(clause[:part.start()]) and CLIP.search(part[0])
        if not (included or present):
            continue
        names = (part[0], "夹") if CLIP.search(part[0]) else (part[0],)
        if not any(INCLUSION_EVIDENCE.search(field) or (
            any(name in field for name in names)
            and (present or re.search(r"数量|件数|个数|配置|清单|每套|每盒",field))
        ) for field in fields):
            conjunction = "是否随商品附带" if included else "是否带有"
            return f"当前规格的资料未说明{conjunction}{part[0]}。"
    return None


def scoped_quantity(question, field, datum):
    """Use the model-selected field only when the question supports its scope."""
    unit = datum["unit"]
    if (field=="电池规格" and unit=="code" and BATTERY_SPEC_QUERY.search(question)
            and not INCLUSION_QUESTION.search(question) and not MULTIPLE.search(question)
            and not re.search(r"续航|多久|替代|改用|电压|锂|能充|什么时候",question)):
        return f"{field}为{datum['value']}。"
    if (unit=="count" and "夹" in field and re.search(r"数量|个数|件数|夹数",field)
            and CLIP_COUNT_QUERY.search(question) and not MULTIPLE.search(question)
            and not re.search(r"最多|最少|能(?:装|夹|搭|塞|放)|少了|找不到|退|补发|承重",question)):
        return f"{field}为 {datum['value']} {datum['display_unit']}。"
    if unit not in UNIT_DISPLAY or MULTIPLE.search(question):
        return None
    text = normalize("NFKC", question).lower()
    if (HOLE_INSIDE.search(field) and INNER_CIRCLE.search(text)
            and re.search(r"多[宽大粗]|几(?:毫米|厘米|公分)|多少|内径|直径",text)
            and not re.search(r"外圈|外径|外侧|厚度|半径|周长|手寸|指围|适合|哪一档|调到|最大|最小|到头|椭圆|不(?:问|量|查|看)",text)
            and not MEASURE.search(text)):
        return f"{field}为 {datum['value']} {UNIT_DISPLAY[unit]}。"
    cue = MEASUREMENT_CUES.get(field)
    if cue and cue.search(text) and MEASUREMENT_REQUEST.search(text) and not re.search(
        r"孔径|直径|周长|前领|帽顶|连帽|斜着|不是问|不(?:量|问|看|查)",text
    ):
        return f"{field}为 {datum['value']} {UNIT_DISPLAY[unit]}。"
    folded = field == "折叠外厚" and FOLDED.search(text) and re.search(r"厚|贴墙|靠墙", text)
    span = field == "单翼杆有效长" and SPAN.search(text) and re.search(r"平摊|平铺|摊开|展平", text)
    if not folded and not span:
        return None
    lengths = list(MEASURE.finditer(text))
    if len(lengths) != 1:
        return None
    target = lengths[0]
    if target[2] not in UNIT_SCALE or UNIT_SCALE[target[2]][0] != "长度":
        return None
    before, after = text[:target.start()], text[target.end():]
    if RANGE.search(before[-1:]) or re.match(r"\s*(?:以上|以下|以内|左右|至|到|[-—~～×x*±²³])", after):
        return None
    required = read_measure(target)
    if required is None or required <= 0:
        return None
    # Parse the sourced scalar with the same exact unit handling as the question.
    actual_match = MEASURE.fullmatch(f"{datum['value']}{unit}")
    actual = read_measure(actual_match) if actual_match else None
    if actual is None:
        return None
    scale = UNIT_SCALE[target[2]][1]
    value = actual * UNIT_SCALE[unit][1] / scale
    display_unit = UNIT_DISPLAY.get(target[2], target[2])
    amount = f"{quantity_string(required)} {display_unit}"
    fact = f"{field}为 {datum['value']} {UNIT_DISPLAY[unit]}"
    if unit != target[2]:
        fact += f"（{quantity_string(value)} {display_unit}）"
    if span and re.search(r"能|够|放得下|搭下|容得下", text):
        if value >= required:
            difference = quantity_string((value - required) * scale / UNIT_SCALE[unit][1])
            return f"{fact}。只按长度比较，能搭下宽 {amount} 的物品，余量为 {difference} {UNIT_DISPLAY[unit]}。"
        return f"{fact}。只按长度比较，无法平搭宽 {amount} 的物品。"
    if not folded:
        return None
    relation = next((match for match in SIZE_LIMIT.finditer(before) if not before[match.end():].strip()), None)
    if not relation or not re.fullmatch(r"(?:了|吗|么|呢|没)?[吗么呢？?。！! ]*", after):
        return None
    if relation.lastgroup == "maximum":
        outcome = "未超过" if value <= required else "超过"
    elif relation.lastgroup == "strict_max":
        outcome = "小于" if value < required else "达到或超过"
    elif relation.lastgroup in {"over", "bigger", "over_short"}:
        outcome = "超过" if value > required else "未超过"
    else:
        outcome = "达到" if value >= required else "未达到"
    return f"{fact}，{outcome} {amount}。"