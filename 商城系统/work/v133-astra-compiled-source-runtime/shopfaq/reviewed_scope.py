"""Bind component descriptions to the type and direction of a requested value."""

import re


# A component can be named by its function. The whole owner phrase must
# finish before the quantity or readout predicate begins.
ROLES = {
    "seat": (r"座板|座面|椅面|椅座|坐面|坐垫|座垫|"
             r"(?:坐人|承托(?:臀部|大腿|坐着的人)|托住(?:臀部|大腿)|臀部(?:坐着|压着|接触)|用来坐)"
             r"的?(?:(?:这|那|一)(?:一)?(?:块|片|部分)(?:座板|平面|垫面|坐板)?|座板|平面|垫面|坐板)"),
    "back": (r"靠背|椅背|背部网面|背面网布|背网|"
             r"(?:后背|背部)(?:靠着|贴着|接触)的那(?:一)?(?:层|片|块)(?:外层|覆面|面料|网面|织物)?"),
    "pole": (r"立柱|立杆|竖柱|竖杆|支撑柱|固定柱|支撑杆|"
             r"(?:底座上)?(?:固定(?:不动)?|竖着不动|竖在底座上)的?(?:那(?:一)?根)?(?:杆子|柱子|直杆|竖杆|立柱|柱杆)"),
    "arm": (r"活动臂|升降臂|活动关节|动臂|支架臂|支臂|"
            r"(?:托|撑|承托)(?:着|住|起)?(?:显示器|显示屏|屏幕)的(?:那(?:一)?(?:截|段))?"
            r"(?:活动(?:的)?(?:臂|那截|一段|支臂|连杆)|能动的(?:部分|那一段))"),
    "caster": (r"脚轮|轮脚|滚轮|椅轮|轮子|"
               r"(?:在(?:地面|地板)上)?(?:滚着走|滚动|滚着移动)的(?:那(?:一)?颗|那(?:一)?只|那个)?轮(?:子)?"),
    "grommet": (r"穿孔(?:固定|安装)件|穿孔底座|穿孔件|"
                r"(?:穿过|从)(?:桌面|桌板)(?:上)?(?:的)?(?:预留)?(?:孔|圆孔|洞)(?:穿过去)?"
                r"(?:来)?(?:固定(?:支架|底座)|锁住(?:支架|底座))的(?:那(?:一)?个)?(?:固定件|部件|配件)"),
    "plate": (r"(?:支架|支臂|支架臂)(?:本身)?(?:原配|自带|附的)(?:的)?(?:挂板|挂片|固定板|安装板|"
              r"(?:固定在|拧到|接到)(?:显示器|显示屏|屏幕)背后(?:的)?那(?:一)?片(?:板)?)"),
    "lid": (r"盒盖|盖子|(?:扣住|扣在|合在|盖住)(?:盒子|盒身|盒体|盒口)(?:上|顶部)?"
            r"的(?:那|这)(?:一)?(?:整片|片|个|块)(?:盖板|盖子|整盖|板子|盖)?"),
    "outer_fabric": (r"表层(?:织物|布料|面料)|外层(?:织物|布料|面料)|裤子(?:最)?外面(?:的)?那层"
                     r"(?:的)?(?:织物|布料|面料)?|短裤(?:的)?(?:外层|表层)(?:织物|布料|面料)?"),
    "liner": (r"内衬|里衬|裤子里面(?:贴着(?:腿|皮肤))(?:的)?那(?:一)?层(?:布|织物|面料)?|"
              r"短裤里面贴身的那(?:一)?层(?:布|织物|面料)?"),
    "shelf_pin": (r"托住(?:层板|隔板|搁板)(?:用)?的(?:那(?:几|一)颗)?(?:小钉|托钉|销子|小销钉)|"
                  r"层板托钉|层板托架|搁板托钉"),
    "pump_mount": (r"(?:把)?气筒(?:卡|夹|固定)在(?:自行车|单车)?车架上(?:用)?的(?:那(?:一)?个)?"
                    r"(?:塑料托|托架|支架|夹子|固定件)|车架固定架|气筒支架"),
    "inseam": (r"(?:裤裆|裆底|裆部)(?:口)?(?:沿|顺着)(?:裤腿)?内侧(?:的)?(?:那条)?(?:缝|缝线)?"
               r"(?:量|到|一直到)(?:裤口|裤脚|下摆)|裤腿(?:里边|里侧|内侧)(?:的)?长度"),
    "empty_tool": (r"不(?:带|装|含|算)电池(?:的)?(?:工具|电钻|机身|机体|裸机)|"
                   r"(?:拆|卸|拿|去)(?:掉|下|除)电池(?:之后|以后|后)(?:的)?(?:工具|电钻|机身|机体|裸机)"),
}
OWNER = re.compile("^(?:" + "|".join(f"(?P<{key}>{pattern})" for key, pattern in ROLES.items()) + ")")

LEADING_LANGUAGE = re.compile(
    r"^(?:[\s，,:：]+|请(?:问|查一下|核对一下)?|麻烦(?:帮我)?(?:核一下|看一下|查一下)?|"
    r"(?:我)?(?:就想|只想|想|需要)(?:知道|查|问|核对|了解)(?:一下|的是)?|核对一下|查一下|"
    r"(?:这|该)(?:一)?(?:款|件|把|台)(?:的)?|这(?:个)?型号(?:的)?|原配(?:的)?|原装(?:的)?)+"
)
CITED_DOCUMENT = re.compile(
    r"^(?:按(?:照)?|依照|按照|依据|根据)\s*(?:20\d\d\s*年(?:的)?)?(?:原厂|官方|厂家|厂商)?(?:的)?"
    r"(?:技术)?(?:规格指南|规格表|规格书|数据表|安装(?:手册|说明书)|使用(?:手册|说明书)|"
    r"原厂清单|装箱清单|规格|资料|用户手册|说明书)\s*[，,：:]\s*"
)
BRIDGE = r"[\s，,]*(?:的|本体|本身|自身)?[\s，,]*"
LENGTH_UNIT = r"毫米|厘米|公分|英寸|寸"
VALUE = rf"(?:是|为|能有|有|达到|大约|大概|约)?(?:多少(?:{LENGTH_UNIT})?|几(?:{LENGTH_UNIT}))"
RANGE_VALUE = rf"(?:{VALUE}|多远|多长|多大)"
MOTION = r"(?:挪动?|移动|滑动?|推拉?|拉|调(?:整|节)?|走|升降|抬升?|抬高)"
AXES = {"horizontal": r"前后|纵向|往前(?:再)?往后|向前(?:再)?向后",
        "vertical": r"上下|垂直(?:方向)?|往上(?:再)?往下|向上(?:再)?向下"}
ENDPOINTS = {"horizontal": r"(?:最前(?:面|端|边|的位置)?|最靠前(?:的位置)?)到(?:最后(?:面|端|边|的位置)?|最靠后(?:的位置)?)",
             "vertical": r"(?:最低(?:点|处|的位置)?)到(?:最高(?:点|处|的位置)?)"}


def _travel(axis):
    direction = AXES[axis]
    return re.compile(
        rf"{BRIDGE}(?:(?:可(?:以)?|能)?(?:{direction}){MOTION}|(?:{direction})(?:能|可以){MOTION}|"
        rf"(?:能|可以)?{MOTION}(?:{direction})|从(?:{ENDPOINTS[axis]})[，,]?(?:之间|相差|差|能{MOTION}|"
        rf"一共能{MOTION}|总共能{MOTION}|跨度|距离|行程))"
        rf"(?:的|全程|范围|一共|总共|整段|距离|幅度|行程)*{RANGE_VALUE}"
    )


# The same syntax does not make travel, a fixed length and a ground-relative
# height interchangeable. Record selection remains in the catalogue verifier.
RELATIONS = {
    "horizontal_travel": _travel("horizontal"),
    "vertical_travel": _travel("vertical"),
    "floor_height": re.compile(rf"{BRIDGE}(?:(?:距离?|离)(?:地面|地板|地)|从(?:地面|地板)(?:算起|量起))"
                               rf"[\s，,]*(?:(?:能调到|调到)?(?:最高|最低))?(?:的)?"
                               rf"(?:高度(?:范围)?|距离|可调范围)?(?:{VALUE}|多高)"),
    "fixed_height": re.compile(rf"{BRIDGE}(?:本身|竖直(?:方向)?|从底端到顶端|从下端到上端)?"
                               rf"(?:的)?(?:标称|固定)?(?:(?:高度|竖直长度|长度)(?:{VALUE}|多长|多高)|多长|多高)"),
    "diameter": re.compile(rf"{BRIDGE}(?:直径|经过轮心(?:的)?两边(?:的)?距离|"
                            rf"从轮面一边穿过轮心到另一边(?:的)?距离)(?:{VALUE}|多大|多远)"),
    "cover": re.compile(rf"{BRIDGE}(?:接触(?:皮肤|人体)(?:的)?|表面(?:的)?|外层(?:的)?|最外面(?:的)?)*"
                         r"(?:那(?:一)?层)?(?:(?:覆面|织物|面料|布料|网布|用料|用的料|材料|材质)"
                         r"(?:用的是什么|用什么|用的是哪种|用哪种|是什么|是哪种|是哪类|什么|哪种)"
                         r"(?:材料|材质|布料|面料|网布|织物|料(?:子)?)?|"
                         r"(?:用的是什么|用什么|用的是哪种|用哪种|是什么|是哪种|是哪类|什么|哪种)"
                         r"(?:材料|材质|布料|面料|网布|织物|料(?:子)?))"),
    "in_box": re.compile(rf"{BRIDGE}(?:原厂|出厂|原装)(?:的)?(?:盒|箱|包装|装箱清单)(?:中|里面|内|里)?"
                          r"(?:会|有没有|是否|是不是|会不会|可有)?(?:附|配|装|放|带)(?:上|着|了)?(?:吗|没有|不)?"),
    "hole_pattern": re.compile(rf"{BRIDGE}(?:有哪些|什么|哪几种|哪种)?(?:安装孔|固定孔|螺丝孔)(?:的)?"
                                r"(?:孔型|孔距|排列规格|规格|间距|排布)(?:都)?(?:有哪些|哪几种|是什么|多少)?"),
    "length": re.compile(rf"{BRIDGE}(?:{VALUE}|多长|多远)"),
    "mass": re.compile(rf"{BRIDGE}(?:(?:重量|自重)?(?:是|为|有)?(?:多少|几)(?:克|千克|斤|公斤)?|多沉|多重)"),
}
PROFILES = {"seat-depth": ("seat", "horizontal_travel"), "seat-height": ("seat", "floor_height"),
            "support-pole": ("pole", "fixed_height"), "moving-arm-lift": ("arm", "vertical_travel"),
            "standard-caster": ("caster", "diameter"), "seat-cover": ("seat", "cover"),
            "backrest-cover": ("back", "cover"), "grommet-mount-package": ("grommet", "in_box"),
            "stock-vesa-plate": ("plate", "hole_pattern")}
ORIGINAL_CARD_PROFILES = {
    ("ikea-cn", "lid_material"): ("lid", "cover"),
    ("ikea-cn", "shelf_hardware"): ("shelf_pin", "in_box"),
    ("patagonia-us", "shell_fiber"): ("outer_fabric", "cover"),
    ("patagonia-us", "liner_fiber"): ("liner", "cover"),
    ("patagonia-us", "inseam"): ("inseam", "length"),
    ("bosch-jo", "tool_body_mass"): ("empty_tool", "mass"),
    ("topeak-global", "mount_bracket"): ("pump_mount", "in_box"),
}
MEASURED_SUBPARTS = {
    "standard-caster": r"轴杆|轮轴|轮心销|轴芯|铁轴|轴套|轴承|那(?:一)?根轴",
    "seat-cover": r"泡沫|泡棉|海绵|填充(?:料|物|层)|内部支撑板|座垫内芯|承重板|承托板|椅座板|座板|坐板",
    "backrest-cover": r"靠背框架|背框|靠背骨架|内芯|里面(?:的)?填充(?:物|料)",
    "support-pole": r"连接头|接头|连接套|插接件|固定座|卡箍|底座|连接板",
    "moving-arm-lift": r"旋钮|转轴|锁紧螺栓|操纵杆|拨杆|接头|固定座",
}
SUBPART_ASK = re.compile(
    r"^(?:的|本身|自己|标称|原装|自带的|能|可以|前后|上下|往上|向下|移动|走|挪|升降|\s){0,10}"
    r"(?:多[高长宽厚远粗重]|(?:直径|厚度|宽度|高度|长度|范围|尺度|行程)(?:是多少|多少|多[高长宽厚远粗重])|"
    r"(?:用的?是|用|是)?什么(?:料|材料|材质|面料)|(?:材质|用料)(?=是什么|[?？。！!\s]*$)|多少[毫米厘米公分英寸瓦克]*)"
)
NEGATED_PART = re.compile(r"(?:不问|不看|不查|不是|别问|排除|忽略|不算)\s*$")
COVER_SURFACE = re.compile(r"表面|表层|外层|最外面|覆面|面料|网面|背网|织物|布料|网布|接触(?:皮肤|人体)")


def matches_reviewed_scope(subject, text):
    if subject in {"seat-cover", "backrest-cover"} and not COVER_SURFACE.search(text):
        return False
    return _matches_profile(PROFILES.get(subject), text)


def matches_original_card(row, text):
    return _matches_profile(ORIGINAL_CARD_PROFILES.get((row.get("source_group"), row["field"])), text)


def measures_a_different_part(subject, text):
    parts = MEASURED_SUBPARTS.get(subject)
    if not parts:
        return False
    return any(SUBPART_ASK.match(text[match.end():]) and not NEGATED_PART.search(text[:match.start()])
               for match in re.finditer(parts, text))


def _matches_profile(profile, text):
    if profile is None:
        return False
    surface = LEADING_LANGUAGE.sub("", text).strip(" ，,。？！?!呢呀啊")
    surface = LEADING_LANGUAGE.sub("", CITED_DOCUMENT.sub("", surface))
    owner = OWNER.match(surface)
    role, predicate = profile
    return bool(owner and owner.lastgroup == role and RELATIONS[predicate].fullmatch(surface[owner.end():]))
