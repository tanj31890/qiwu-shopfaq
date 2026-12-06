"""Bind counts to the group a source actually enumerates."""

from dataclasses import dataclass
from functools import lru_cache
import re


FILLER = (r"(?:[,:，：;；。]|请|问一下|想知道|我只想问|我就问|我只看|我想问|想确认|说的是|我要的是|"
          r"我想|所以|那么|本身|里面|里头|那几格|其中|原配里|它的|的){0,5}")
SOURCE = (r"(?:(?:按|根据|依据)?(?:原厂|出厂|厂家|品牌|官方|公开认证|原认证|认证|登记|宜家|迪卡侬|ikea|decathlon)"
          r"(?:资料|数据|表|网页|页面|那份)?(?:上|里|中)?(?:登记|列了|列出|标出|写|给出|标|公布|估)?"
          r"(?:的|说法|口径)?[,，:]?)?")
SELECT = r"(?:(?:我)?(?:只|仅|单|就)(?:数|算|计|问|看|查|计算|点|要)(?:这类|这一类|其中的)?|(?:有|专看))?"
TOTAL = r"(?:总共|一共|合计|统共|共计|共|总计)?"
GROUP_SIZE = r"(?:数量|个数|数目|合计数量|总数|有几个|几位|有几块|有几层|有几档|核数|区数|档位数|输出数|口数)"
AMOUNT = r"(?:多少|几)"
UNSPECIFIED = (r"(?:(?:几|多少)(?:个|块(?!钱)|片|层|档|挡|套|核|位|口|组|颗|处)|"
               r"多少(?=$|[?,，。？！?\s]|个数))")
COUNT_ASK = re.compile(rf"{UNSPECIFIED}|{GROUP_SIZE}")
COUNT_AMOUNT_ASK = re.compile(UNSPECIFIED)
COUNT_JOIN = re.compile(r"合计|相加|加在一起|加起来|并进|加上|一并(?:计|算)|一起(?:计|算|数)|算(?:进|上)|计入|也算|连同|连着|总共|一共|统共")
EXCLUDE_START = r"(?:先|请|我|就)?(?:不|别|不要|不用|不必|不再|不需要|无需|排除|撇开|除开|除去)"
EXCLUDE = r"(?:计数|算数|数进去|计入(?:总数|在内)?|考虑|计算(?:在内)?|包括|包含|算(?:在内|进来|进去|上|入)?|(?:单独|额外|另)(?:算|计|加)|数|计|含)"
INCLUDED_PREFIX = r"(?:包括|包含|连同|连着|再(?:加|算|计)|还(?:加|算|计)|另加|加上|算上|计入|算入|外加|同时(?:计|数|算))"
OPERAND_CHANGE = re.compile(
    r"(?:不|别|不要|不用|不必|不再|无需)(?:另加|计算|计入|包括|包含|算(?:进|上|在内)?|数|计|含)|"
    r"(?:不|别|不要|不用|先)(?:把|将)[^，,。；;！？?!]{1,22}(?:撇开|去掉|排除|不要(?:数|算)|另加|算(?:在内|进来|进去|上|入)|计入)|"
    r"(?:排除|撇开|除开|除去)|(?:也|一并|一起|一块)(?:计|算|数)|"
    r"(?:加在一起|加起来|相加|加上|加进去|另加|算进去|算上|计入|算入)"
)
GROUP_SUM = re.compile(r"(?:和|与|跟|加上|以及|[+＋])[^，,。；;！？?!]{1,22}?(?:合计|总共|一共|统共)")
GROUP_SELECTION = re.compile(r"^(?:我|我们|先|这次|这回|现在){0,3}(?:只|仅|就|单)(?:数|点|算|计|计算)[^，,。；;！？?!]+$")


@dataclass(frozen=True)
class CountGroup:
    field: str
    aliases: str
    document_basis: str
    classifier: str
    parent: str
    outside: str
    display: str = ""
    components: tuple[int, ...] = ()

    def covers(self, proof):
        return proof is not None and proof[2] == self.document_basis and proof[3] == "{}"


BACKPACK_OTHER = (r"(?:外(?:部|围|边|面|侧|挂)(?:的)?|另配的?|左右(?:两)?侧的?|边上(?:的)?|两侧(?:的)?|小)?"
                  r"(?:水[壶杯瓶](?:边)?(?:袋|兜)|瓶[兜袋]|侧兜|侧袋|插袋|小(?:兜|袋|包)|口袋|副袋|副仓|钥匙袋|挂袋|外袋|外挂(?:配件|袋子?)|松紧网袋)")
FIXED = r"(?:原装|随附)?(?:固定(?:不动)?(?:的)?(?:层板|搁板|隔板|板)|不能移动的(?:层板|搁板|隔板|板))"
ADJUSTABLE = r"(?:原装|随附)?(?:(?:可调(?:高低|节高度)?|能(?:挪|调|换)(?:高低|位置)?|活动)(?:的)?(?:层板|搁板|隔板|板)|可调式层板)"
NON_SHELF = r"背板|柜背板|顶板|底板|侧板|层板托钉|托钉|托件|配件"
GROUPS = {
    "main_compartments": (
        CountGroup("main_compartments", r"(?:(?:内部|里面|包内)的?)?(?:(?:能独立装东西的?|独立(?:的)?)(?:主要|大(?:号)?|主)?|主要的?|主|大)"
                   r"(?:储物)?(?:隔(?:舱|层|仓|间)|仓(?:位|室)?|收纳隔间)|(?:主|大)(?:仓|隔舱)",
                   "manufacturer_reported_count", "个格处", r"(?:背包|包(?:里|内)?)", BACKPACK_OTHER),
    ),
    "shelf_count": (
        CountGroup("shelf_count", ADJUSTABLE, "manufacturer_package_configuration", "块片层", r"(?:毕利(?:书架)?|书架|书柜|柜子?)",
                   rf"{FIXED}|固定的|{NON_SHELF}", "可调层板", (2,)),
        CountGroup("shelf_count", FIXED, "manufacturer_package_configuration", "块片层", r"(?:毕利(?:书架)?|书架|书柜|柜子?)",
                   rf"{ADJUSTABLE}|{NON_SHELF}", "固定层板", (1,)),
        CountGroup("shelf_count", rf"(?:(?:{FIXED})(?:与|和|跟|加|加上|及|、)(?:{ADJUSTABLE})|"
                   rf"(?:{ADJUSTABLE})(?:与|和|跟|加|加上|及|、)(?:{FIXED}))(?:一起算|合起来|加在一起|加起来|合计)?",
                   "manufacturer_package_configuration", "块片层", r"(?:毕利(?:书架)?|书架|书柜|柜子?)",
                   NON_SHELF, "固定层板与可调层板", (1, 2)),
    ),
    "cpu_cores": (
        CountGroup("cpu_cores", r"(?:物理(?:的)?(?:处理)?(?:核心|核)|(?:实体|实际硬件)(?:的)?(?:cpu)?(?:核心|核))",
                   "physical_core_count", "个核颗", r"(?:电脑|处理器|cpu|中央处理器)",
                   r"(?:逻辑(?:处理器|线程|核心|核)|(?:超)?线程|显卡(?:核心|核)|图形核心)"),
    ),
    "cooking_zones": (
        CountGroup("cooking_zones", r"(?:烹饪(?:区域?|位|位置)|加热(?:区域?|位|位置)|(?:独立的?)?锅位|摆锅加热的(?:那些)?(?:位置|区域)|可给锅加热的(?:位置|区域))",
                   "reported_zone_count", "个处位", r"(?:灶具|电灶|灶台|电磁炉|面板|台面)",
                   r"(?:控制(?:键|按钮|件|区)|操作(?:键|按钮|区)|旋钮|(?:接线|供电)端子|端子|接线柱|线头)"),
    ),
    "gigabit_ports": (
        CountGroup("gigabit_ports", r"(?:千兆(?:以太网)?(?:网口|网线口|端口|接口|口)|千兆的(?:网线口|网口|网络接口))",
                   "reported_gigabit_port_count", "个处口", r"(?:话机|电话机?|设备)",
                   r"(?:(?:usb|电源|模拟|百兆|语音|耳机|音频)(?:接口|端口|口|插孔)|其它接口|其他接口|电话线口)"),
    ),
    "speed_count": (
        CountGroup("speed_count", r"(?:风速(?:设置|档位|档|挡)?|转速(?:设置|档位|档|挡)|(?:可选的?)?速度(?:设置|档位|档|挡))",
                   "reported_speed_count", "个档挡", r"(?:通风扇|风扇|排气扇|换气扇|机器)",
                   r"(?:设置(?:按钮|键)|(?:开关|控制|调速)(?:键|按钮|位置)|按钮|旋钮|转速数值|每分钟转数)"),
    ),
    "output_count": (
        CountGroup("output_count", r"(?:认证)?(?:交流)?(?:充电输出(?:路数|路|通道|数)?|输出通道|输出路数|输出数|输出端)",
                   "reported_output_count", "个路", r"(?:充电桩|充电设备|充电器|设备)",
                   r"(?:枪头|插头|充电枪|(?:输出|充电)?接口|接口类型|输入端|输入口|车辆|同时充电的车)"),
    ),
    "place_settings": (
        CountGroup("place_settings", r"(?:(?:最多|最大)(?:标准)?(?:餐具|碗盘)?套数|标准餐具套数)",
                   "maximum_place_settings", "套", r"(?:洗碗机|一?整机|整台机器|机器)",
                   r"(?:(?:单个|单层|上层|下层)(?:餐具篮|碗篮|碗筐|筐)|单个餐具篮|餐具篮|碗篮|上层|下层)"),
    ),
}
COUNT_FIELDS = frozenset(GROUPS)


@lru_cache(maxsize=None)
def _exclusions(group):
    outside = group.outside
    if group.field == "place_settings":
        # A rack can be part of the certified loading configuration. Only
        # an explicit decision not to add separate rack ratings is neutral.
        return re.compile(rf"(?:{outside})(?:不用|无需|不必)(?:另|单独)(?:加|算|计)")
    return re.compile(
        rf"{EXCLUDE_START}(?:(?:把|将|数|算|计|含|包括|包含|算(?:上|进去))\s*)?(?:{outside})(?:{EXCLUDE})?"
        rf"|(?:{outside})(?:这一类|这些|我|也|都)?{EXCLUDE_START}(?:{EXCLUDE})"
        rf"|(?:我)?(?:先)?(?:把|将)(?:{outside})(?:先)?(?:排除|撇开|除外|不(?:{EXCLUDE}))"
    )


def _affirmative_extra(question, group):
    join = r"(?:以及|还有|跟|和|与|及|加上|连同|、)"
    inclusion = re.compile(rf"{INCLUDED_PREFIX}(?:{group.outside})|(?:{group.outside})(?:也|都)(?:{EXCLUDE})|"
                           rf"(?:{group.aliases}){join}(?:{group.outside})|(?:{group.outside}){join}(?:{group.aliases})")
    return bool(inclusion.search(_exclusions(group).sub(" ", question)))


def _match_count(question, group):
    if ((group.field != "shelf_count" and re.search(r"宜家|ikea", question))
            or (group.field != "main_compartments" and re.search(r"迪卡侬|decathlon", question))):
        return False
    exclusion = _exclusions(group)
    # Only the row's recorded outside groups may be discarded, and only as
    # explicitly excluded operands. Unknown words remain in the question.
    question = exclusion.sub(" ", question)
    if _affirmative_extra(question, group):
        return False
    question = re.sub(r"\s+", "", question).strip("，,。；;:：？！?!")
    ask = rf"(?:{AMOUNT}(?:[{group.classifier}])?)"
    operation = rf"(?:{SELECT}{TOTAL}|{TOTAL}{SELECT})"
    owner = rf"(?:(?:{group.parent})(?:里|中|内|的|里面|里头){{0,2}})?"
    noun = rf"(?:{group.aliases})"
    announce = r"(?:有|是|为|报|报了|列|列了)?"
    count_after = rf"(?:的)?(?:{GROUP_SIZE}(?:到底|具体|一共|总共)?{announce}(?:{ask})?|{TOTAL}{announce}{TOTAL}{ask})"
    lead = rf"{FILLER}{SOURCE}{FILLER}{operation}{owner}{FILLER}{operation}{FILLER}"
    rated_capacity = (rf"|(?:一(?:回|次)|每周期)(?:能|可以)?(?:摆|摆下|装|放|洗)(?:多少|几)套(?:标准餐具)?"
                      if group.field == "place_settings" else "")
    return bool(re.fullmatch(rf"{lead}(?:{noun}{FILLER}{SOURCE}{FILLER}{operation}{count_after}|"
                             rf"(?:存有|设有|设了|装了|分成|分为|分了|有|带有|随附)?{TOTAL}{ask}(?:{noun}){rated_capacity})"
                             rf"(?:来着|左右|啊|呀|呢)?", question))


def verified_count(row, proof, question):
    """Return one recorded group and its count, if the entire request fits it."""
    groups = GROUPS.get(row["field"], ())
    for group in groups:
        if not group.covers(proof) or not _match_count(question, group):
            continue
        if group.components:
            parts = re.fullmatch(r"固定板\s*(\d+)\s*块[，,、]\s*可调板\s*(\d+)\s*块", row["value"])
            if parts is not None:
                return group.display, tuple(parts[i] for i in group.components), "块"
        elif re.fullmatch(r"\d+(?:\.0+)?", row["value"]):
            return "", (row["value"],), row["unit"]
    return None


def conflicting_count(field, question):
    """Prevent legacy field matching from silently adopting other operands."""
    groups = GROUPS.get(field, ())
    if not groups or not COUNT_ASK.search(question):
        return False
    if any(_match_count(question, group) for group in groups):
        return False
    return bool(OPERAND_CHANGE.search(question) or GROUP_SUM.search(question)) or any(_affirmative_extra(question, group) or (COUNT_JOIN.search(question)
               and re.search(group.outside, _exclusions(group).sub(" ", question))) for group in groups)


def count_operands_connected(before, after):
    # For a single counting command, preserve a conjunction of operands.
    return bool(not COUNT_ASK.search(before) and COUNT_ASK.search(after) and COUNT_JOIN.search(after))


def count_premise(text):
    return not COUNT_AMOUNT_ASK.search(text) and bool(OPERAND_CHANGE.search(text) or GROUP_SELECTION.match(text))
