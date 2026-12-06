"""Use explicit quantity cues before a ranker suggests a catalogue field."""

import re


UNCERTAIN = re.compile(
    r"不(?:是|用|要|看|问|想|算)|别|哪个|还是|或者|分别|各自|以及|同时|也(?:想|查|记|量)|"
    r"(?:两个|两项|两种)(?:都|各)(?:得|要|须|需要)|都要|对比|相比|除了|退款|退货|订单|售后|物流|实收"
)
MEASURE = {
    "width": re.compile(r"横向|左右|左(?:侧|边)?到右|两边之间|宽度|多宽|(?:外|前|净|内|总|有效)宽"),
    "depth": re.compile(r"前后|前(?:缘|沿|面|端|脸)?到后|前(?:缘|沿|面|端|脸)一直到.{0,4}后|椅背到.{0,4}前|深度|多深|外深"),
    "height": re.compile(r"上下|底(?:部|边)?到顶|地(?:面|板).{0,6}(?:到|直至).{0,5}顶|竖直|高度|多高|外高"),
}
OBJECTS = {
    "whole": re.compile(r"整(?:件|体|个|把|机|套|椅)|外轮廓|最外侧"),
    "seat": re.compile(r"坐垫|座垫|座面|座板|人坐着那块|坐人的那块"),
}
PER_UNIT = re.compile(r"(?:每|单|一|整)(?:小|大)?(袋|包|盒|箱|套|台|组)(?!装|式)")
COUNT = re.compile(r"数量|(?:几|多少)(?:个|件|袋|包|套|盒|组|枚|片|只|颗|支)|多少[零配部]件|数目")

INTERNAL_FIT = re.compile(r"(?:塞进|塞入|装进|插进|能塞|能放|放得下).{0,14}(?:多深|多长|首尾.{0,5}多远)")
MOUNT_BASE = re.compile(r"墙(?:面|边|板|壁)?|柜(?:壁|体|侧)|背板|后板|安装(?:面|平面)|隔断|竖板")
PROJECTION_EDGE = re.compile(r"最前(?:面|方|沿|边|端)?|正前|前沿|前端|突出|凸出|探(?:出|进)|向外|往外|向前|往前|外伸")
FIXING_REFERENCE = re.compile(r"孔|螺[丝钉栓]|圆心|中点|安装位|固定点|卡扣.{0,6}(?:相距|间距|间隔)")
INTERNAL_REFERENCE = re.compile(r"槽内|盒内|内部|内腔|内侧|底(?:部|面).{0,9}(?:顶部|盖)")
PROJECTION_FIELD = re.compile(r"突出(?:量|距离)|伸出(?:墙面)?(?:量|距离|长度)|总伸出|"
                              r"(?:安装|装妥)(?:占深|纵深|进深)|(?:离|距)(?:墙|柜|板)(?:距|间距)?$")
TYPED_MEASURES = (
    (re.compile(r"(?:合上|合拢|折起来|收起).{0,35}(?:多厚|厚度|几(?:公分|厘米|毫米))"),
     re.compile(r"(?:折起|折叠|收起|合拢).{0,6}(?:总厚|外厚|整体厚|全厚)")),
    (INTERNAL_FIT,
     re.compile(r"(?:内部|内腔|内槽|套内|可用|有效|净).{0,6}(?:长|深)$")),
    (re.compile(r"(?:手围|腕围|手腕).{0,24}(?:拉到头|放到最松|最多|最大|上限)"),
     re.compile(r"(?:腕围|腕带|手围|手链).{0,8}(?:上限|最大|最松)")),
    (re.compile(r"(?:电池|电池仓|电源).{0,28}(?:几节|几号|多少节|什么型号|哪(?:种|号))"),
     re.compile(r"电池(?:规格|型号|配置)$")),
)
WEIGHT = re.compile(r"(?:几|多少)(?:千克|公斤|克|毫克)|净重|有多重")
WEIGHT_FIELD = re.compile(r"净重|净质量|净含量[（(]g[）)]")
ADDITIONAL_REQUEST = re.compile(r"(?:顺便|另(?:外|想)|还(?:想|要|问)|再查).{0,16}(?:几|多少|什么|多[长宽深高重厚]|数量|件数)")
EXCLUDED_MARGIN = re.compile(r"(?:袋底)?(?:封口|封边|压边|装订边)(?:留白|余量)?(?:不用算|不计入|不计)")
QUANTITY_QUERY = re.compile(r"几|多少|多[长宽深高重厚远]")
CONTINUE_FIELD = re.compile(
    r"(?:还是问|我还是问|我想核对|继续核对|再说一下|麻烦再说一下|请再确认)?"
    r"(?:刚才|前面|上一轮)(?:那个|那项|那一项|那条|的规格|的那个|的那项)"
    r"(?:再说一遍|是多少|怎么写|能确认吗|再确认一下|可以再说一次吗|呢|就好|就行|吗)?"
    r"|(?:最后|上面记的)(?:那个|那项)(?:能查吗|有结果了吗|呢)"
)
PASSIVE_TURN = re.compile(
    r"(?:好的|明白了|好|谢谢|先稍等|等一下|我记一下|我再看一眼|我对照一下|"
    r"等等|我找下笔|我找下卷尺|"
    r"颜色(?:晚点再看|以后再挑|先不用选)|样式晚点看|外观先放着|运费(?:我之后再看|晚点再看))"
)
FIELD_CORRECTION = re.compile(r"^(?:改问|刚才问的是|帮我记的是)\s*[：:]\s*(.+)$")
CONTEXT_SWITCH = re.compile(
    r"换(?:款|个|了|一种)|改(?:为|成|用|查|问|看)|更正|另(?:一款|一个型号)|"
    r"(?:型号|修订|版本|工况|出处|资料).{0,9}(?:变|换|改)|"
    r"撤回|不用查|先不问|先不查|不查了|取消|误吞|误食|订单|实物|退款"
)
LABEL_FIELDS=(
    (re.compile(r"配料(?:表|栏|名单|写)|原材料.{0,12}(?:列|写|印)"),re.compile(r"^标签配料$")),
    (re.compile(r"共线.{0,8}(?:提醒|提示)|(?:同一|共用|共享)(?:条)?产线|可能含有.{0,4}(?:提示|标注)"),
     re.compile(r"^可能含有提示$")),
    (re.compile(r"过敏原.{0,8}(?:标签|印|标|写|声明)|(?:标签|包装|背标).{0,8}(?:声明|标注|写).{0,5}过敏原"),
     re.compile(r"^标签过敏原$")),
)


def active_measurement(question):
    parts=re.split(r"[，,；;]",question.rstrip("。！？!? "))
    if len(parts)==2 and EXCLUDED_MARGIN.fullmatch(parts[1].strip()):
        request=parts[0]
        if INTERNAL_FIT.search(request):
            return request
    return question


def signals(text, patterns):
    return {label for label, pattern in patterns.items() if pattern.search(text)}


def explicit_field(question, fields):
    question = active_measurement(question)
    if UNCERTAIN.search(question) or ADDITIONAL_REQUEST.search(question):
        return None
    if sum(bool(QUANTITY_QUERY.search(part)) for part in re.split(r"[，,；;。？?！!]",question)) > 1:
        return None
    if not fields:
        return None
    fields = sorted(fields, key=lambda field: (-len(field), field))
    literal = re.compile("|".join(re.escape(field) for field in fields))
    named = {match[0] for match in literal.finditer(question)}
    if named:
        return next(iter(named)) if len(named) == 1 else None
    if MOUNT_BASE.search(question) and PROJECTION_EDGE.search(question) and not (
            FIXING_REFERENCE.search(question) or INTERNAL_REFERENCE.search(question)
            or MEASURE["height"].search(question) or MEASURE["width"].search(question)):
        matches = [field for field in fields if PROJECTION_FIELD.search(field)]
        return matches[0] if len(matches) == 1 else None
    typed = [field_pattern for request,field_pattern in TYPED_MEASURES+LABEL_FIELDS if request.search(question)]
    if WEIGHT.search(question):
        # Preserve the last explicit packaging level. An earlier outer package can be context.
        packages = PER_UNIT.findall(question)
        matching = [field for field in fields if WEIGHT_FIELD.search(field)
                    and (not packages or PER_UNIT.findall(field)==[packages[-1]])]
        return matching[0] if len(matching)==1 and not typed else None
    if typed:
        matching = [field for field in fields if typed[0].search(field)]
        return matching[0] if len(matching)==1 and len(typed)==1 else None
    denominators = set(PER_UNIT.findall(question)) if COUNT.search(question) else set()
    axes = signals(question, MEASURE)
    if len(denominators) == 1 and not axes:
        matching = [field for field in fields if set(PER_UNIT.findall(field)) == denominators]
    elif len(axes) == 1 and not denominators:
        objects = signals(question, OBJECTS)
        if len(objects) > 1:
            return None
        matching = [field for field in fields if signals(field, MEASURE) == axes
                    and (not objects or signals(field, OBJECTS) == objects)]
    else:
        return None
    return matching[0] if len(matching) == 1 else None


def choose_field(question, fields, v169_order):
    if not fields or len(fields) != len(set(fields)) or set(fields) != set(v169_order):
        raise ValueError("Expected one full order of the available fields")
    if len(v169_order) != len(fields):
        raise ValueError("Duplicate field in model order")
    explicit = explicit_field(question, fields)
    if explicit is None:
        return tuple(v169_order), "v169"
    return (explicit, *(field for field in v169_order if field != explicit)), "explicit_quantity"


def choose_field_from_turns(turns, fields, v169_order):
    """Reuse a verified preceding field request for a single anaphoric follow-up."""
    if not turns:
        raise ValueError("Expected at least one customer turn")
    order, reason=choose_field(turns[-1],fields,v169_order)
    if reason!="v169" or not CONTINUE_FIELD.fullmatch(turns[-1].strip(" 。！？!?")):
        return order,reason
    for previous in reversed(turns[:-1]):
        text=previous.strip(" 。！？!?")
        if PASSIVE_TURN.fullmatch(text):
            continue
        correction=FIELD_CORRECTION.fullmatch(text)
        request=correction[1] if correction else text
        if CONTEXT_SWITCH.search(request):
            break
        selected=explicit_field(request,fields)
        if selected is not None:
            return (selected,*(field for field in order if field!=selected)),"confirmed_field_followup"
        break
    return order,reason
