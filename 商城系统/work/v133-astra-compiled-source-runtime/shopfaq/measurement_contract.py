"""Read the requested quantity and its owner independently of catalogue rows."""

from dataclasses import dataclass
from decimal import Decimal
import re


# A component name near the measured quantity can denote another entity.
# Its mere mention as a condition or source does not change the owner.
SUBJECTS = {
    "whole": r"整机|整台|整件|整套设备|整个设备|设备整体|机身(?:本体)?",
    "package": r"外包装|原箱|外箱|包装盒|纸箱|运输箱|零售包装|整箱|快递箱",
    "screen": r"显示面板|显示屏|屏幕|可视(?:屏幕|区域|画面|部分)|有效显示区|发光面",
    "blade": r"扇叶|叶片|风扇叶|风叶|叶轮",
    "tank": r"原机水箱|原装水箱|储水箱|水箱|水盒|储液罐|蓄水罐",
    "drum": r"滚筒|内筒|洗涤筒|烘干筒|金属筒",
    "filter": r"滤网|滤芯|过滤芯|过滤网|滤片",
    "light": r"灯泡|照明灯|照明部分|照明模块|灯珠|发光组件|背光板|背光模组|灯板",
    "motor": r"驱动电机|马达|电机|电动机|驱动器",
    "battery": r"电池组|储能电池|备用电池|电池|电瓶",
    "output_cord": r"输出线缆|输出电缆|输出连接线|输出线|出线",
    "input_cord": r"电源线|供电线|输入线|输入电缆|进线",
    "duct": r"排风管|排气管|通风管|风管|送风管|管道",
    "rack": r"下层碗篮|上层碗篮|上层餐架|下层餐架|碗篮|碗架|搁架|置物架|餐具架|托架",
    "shelf": r"搁板|层板|托板",
    "base": r"底托|底板|底盖|支脚|底座|安装板|背板",
    "lid": r"盒盖|桶盖|箱盖|罩盖",
    "caster": r"脚轮|滚轮|轮子|万向轮",
    "axle": r"轮轴|轮心销|穿心轴|轴杆|车轴",
    "cylinder": r"泵筒|打气筒筒管|气泵筒|筒身|筒体",
    "seat": r"椅面|椅座|座面|座垫|坐垫",
    "pole": r"立柱|支撑杆|固定立杆|立杆",
    "arm": r"活动臂|升降臂|支架臂",
    "adapter": r"适配器|转换头|转接头|转接件|转换器|充电头|充电器",
    "handle": r"提手|把手|手柄|握柄|握把|扶手",
    "fastener": r"抽绳|松紧绳|系带|鞋带|拉链头?|扣件|卡扣|衣扣|纽扣|螺钉|螺栓|螺丝|铆钉",
    "strap": r"肩带|背带|腕带|固定绑带|固定带",
    "moving_part": r"活塞|柱塞|推杆|齿轮|传动轴|轴承|螺杆",
}

# The measurement owner follows the source column or audited fact definition.
FIELD_OWNERS = {
    "width": {"whole"}, "height": {"whole"}, "depth": {"whole"}, "weight": {"whole"},
    "assembled_dimensions": {"whole"}, "bag_dimensions": {"whole"}, "pump_weight": {"whole"},
    "mass": {"whole"}, "net_weight": {"whole"},
    "tool_body_mass": {"whole"}, "shorts_weight": {"whole"},
    "fan_diameter": {"whole", "blade"}, "use_location": {"whole"},
    "low_speed_power": {"whole"}, "high_speed_power": {"whole"}, "standby_power": {"whole"},
    "network_standby_power": {"whole"}, "sleep_power": {"whole"}, "off_mode_power": {"whole"},
    "on_mode_power": {"whole"}, "input_power": {"whole"}, "annual_energy": {"whole"},
    "annual_water": {"whole"}, "capacity": {"whole"}, "battery_capacity": {"battery"},
    "output_cord_length": {"output_cord"}, "duct_size": {"duct"}, "tank_capacity": {"tank"},
    "drum_capacity": {"drum"}, "filter_type": {"filter"}, "screen_size": {"screen"},
    "resolution": {"screen"}, "display_type": {"screen"}, "backlight": {"screen"},
    "shelf_load": {"shelf"}, "panel_dimensions": {"shelf"}, "lid_dimensions": {"lid"},
    "standard_caster_diameter": {"caster"}, "seat_height_from_floor": {"seat"},
    "seat_depth_travel": {"seat"}, "support_pole_nominal_height": {"pole"}, "arm_vertical_travel": {"arm"},
}

SUBJECT = re.compile("|".join(f"(?P<{owner}>{terms})" for owner, terms in SUBJECTS.items()))
CLAUSE_END = re.compile(r"[，,。；;？?！!\r\n]")
NEGATED = re.compile(r"(?:不是|不要|别|不算|不查|不看|不问|排除|忽略|不含|除开|去掉|拿掉|卸下|扣掉|不带)\s*(?:这[个台件款])?\s*$")
REPORT = re.compile(r"(?:写(?:着|了)|标(?:着|了)|列(?:着|了)|我(?:已经|之前|刚刚)?(?:记过|知道|看过)|说的是|取决于)$")
SOURCE_OWNER_SUFFIX = re.compile(r"^(?:背面|上面|里面|上|中|里)(?:的|所|写|标|列|有|记)|"
                                 r"^(?:自己的?|的)?(?:认证|铭牌|检验|规格|标签|贴纸|上写)")
MEASURE = (r"(?:重量|自重|分量|毛重|净重|"
           r"(?:对角线|外形|外部|内部|整机)?(?:长度|宽度|高度|深度|厚度|尺寸|直径|内径|外径|口径)|"
           r"对角线|距离|容量|容积|大小|能装多少|功耗|功率|用电量|耗电(?:量)?|瓦数|多[重沉长宽高深厚大])")
OPERATING_STATE = (r"(?:在|处于|设到|设为)?(?:最低|最高|最慢|最快|低速|高速|中|低|高|第[一二三四五六七八九十\d]+)[档挡]"
                   r"(?:位)?(?:工作|运行|开启)?(?:时|的时候|期间|状态下)|(?:在|处于)?(?:开机|关机|待机|休眠|关灯)时")
SUBJECT_TO_MEASURE = re.compile(
    rf"^(?:(?:的|这一[件处段块个]|这部分|本体|本身|自身|单独|单算|单看|单件|单[只个]|原装|实际|"
    rf"标示|标称|额定|公布|公示|占地|有效|输入|输出|断电后|离地|上下|水平|垂直|带底座|不带底座|"
    rf"最高|最低|{OPERATING_STATE}|在(?:正常|运行|待机|开机|关机)(?:时|状态下)?|(?:取|拆|抽|拿|卸)(?:下|掉|出来)|"
    rf"称(?:重|一称)?|有|可|能|是多少|为|[ \t]){{0,14}}){MEASURE}"
)
WEIGH_OBJECT = re.compile(r"(?:只|仅|单独)(?:想|要|打算|想要)?(?:称(?:一下|一称|重)?|量(?:重量)?|掂(?:一下)?)"
                          r"\s*(?:把|将)?[^，,。；;！？?!]{0,18}$")
DIMENSION = {
    "width": r"宽度|有多宽|多宽|外宽",
    "length": r"长度|有多长|多长(?!时间)|多长的",
    "height": r"高度|有多高|多高",
    "depth": r"深度|有多深|多深|进深",
    "diagonal": r"对角线|斜对角",
    "diameter": r"直径|外径|内径|口径",
}
DIMENSION_CUES = re.compile("|".join(f"(?P<{name}>{expression})" for name, expression in DIMENSION.items()))
LENGTH_FIELDS = {"width": {"width"}, "height": {"height"}, "depth": {"depth"}, "length": {"length"},
                 "output_cord_length": {"length"}, "fan_diameter": {"diameter"}, "screen_size": {"diagonal"},
                 "standard_caster_diameter": {"diameter"}, "support_pole_nominal_height": {"height", "length"},
                 "seat_height_from_floor": {"height"}}
MULTIPLE_UNITS = (r"(?<![a-z0-9-])(?:[2-9]\d*|1\d+|[二两三四五六七八九十百]+|\d+\s*[×x*]\s*\d+)"
                  r"\s*(?:台|件|只|块(?:板|电池)?|把|份|套|次|周期|回|轮|段|小时|天|年|杯|组|个(?:周期|小时|运行周期))")
ROLLUP = re.compile(r"(?:加起来|相加|相乘|乘(?:以|上)?|累计|凑一起|合在一起|合起来|合计|总共|一共|总量|"
                    r"耗掉多少|用掉多少|统共|总(?:承重|载重|耗电|能耗|用电量?|用水量?|废水|功率|重量|容量|电量))")
ROLLUP_OPERAND = re.compile(MULTIPLE_UNITS + r"|(?:[2-9]\d*|1\d+|[二两三四五六七八九十百]+)\s*(?:个|份|套)?"
                            r"(?:同型号|同款|一样的(?:商品|设备|机器))|(?:俩|仨)(?:同型号|同款)|"
                            r"全部(?:搁板|层板|电源|设备|水箱)|各层|每一次数值")
DISTRIBUTED_OPERANDS = re.compile(
    r"(?:这(?:一)?|那(?:一)?|第一|其中一|一)(?P<item>台|部|件|只|把|套|块|份|次|轮|杯|组)"
    r"[^。；;？！!?\r\n]{0,64}?(?:另(?:外)?一|第二|再加(?:上)?一)(?P=item)"
)
PER_ITEM = re.compile(r"(?:(?:每|单|仅一|只一)(?:台|件|只|块|份|次|套|个(?:运行)?周期)(?:分别|各自|的)?"
                      r"[^，,。；;？?！!\r\n]{0,16}" + MEASURE + r")")
PURCHASE_COUNT = re.compile(r"^\s*(?:(?:我|我们|准备|打算|想|要|计划|已经|刚|这次|还){0,5})"
                            r"(?:买|购入|采购|订|下单|租|选|装)(?:了|来|到)?")
CALCULATION_BASIS = re.compile(r"(?:按(?:照)?|以|照着|根据|依据|用|拿)\s*(?:原厂|公开资料里的|它的|数据里的)?$")
ACTUAL_OPERAND = re.compile(r"(?:我(?:手上|手里|这台|这件|已收到)|买来后|收到后|到手后)[^。；;？?！!]{0,32}"
                            r"(?:(?:换|改|加装|拆)(?:过|了|装|掉|下|成)|实际的?(?:重量|尺寸|功率|效果|用量))|"
                            r"(?:另(?:外)?买的|单买的|单独卖的|后配的|自己装的|我换上的|我拆下的|第三方换上的)"
                            r"(?:无牌|别家的|另配的?|非原厂的?|通用的?|第三方的?)?(?:零件|部件|配件|备件|"
                            + "|".join(f"(?:{pattern})" for pattern in SUBJECTS.values()) + r")")
CALCULATED_DIFFERENCE = re.compile(
    r"(?:相比|(?:跟|和|与|同)[^，,。；;！？?!]{1,18}?(?:相比|比起来|比)|比(?!如|方|例|较)[^，,。；;！？?!]{1,18}?)"
    r"(?:的?话|到底|大概|约|能|会|还|可以|要){0,4}(?:多|少|高|低|长|短|省|节省)"
    r"(?:耗|耗电|用(?:电|水)?|撑|供电|运行|持续|等待|重|喝|装)?(?:了|大概|约)?(?:多少|几|多久)"
    r"|(?:除以|乘以|减去|扣除)[^，,。；;！？?!]{1,18}(?:得出|等于|结果|总计)(?:有|为|是)?(?:多少|几)"
    r"|(?:离|距(?:离)?)\s*\d+(?:\.\d+)?[^，,。；;！？?!]{0,10}?(?:相差|还差|差了?)(?:多少|几)"
)
WEIGHT_UNITS = {"克": Decimal(1), "g": Decimal(1), "千克": Decimal(1000), "公斤": Decimal(1000),
                "kg": Decimal(1000), "斤": Decimal(500)}
WEIGHT_UNIT = "|".join(WEIGHT_UNITS)
WEIGHT_REFERENCE = re.compile(
    rf"(?P<measure>.+?)(?:离|距(?:离)?)\s*(?P<amount>\d{{1,8}}(?:\.\d{{1,6}})?)\s*(?P<unit>{WEIGHT_UNIT})"
    rf"\s*(?:相差|还差|差了?)(?:多少|几)\s*(?P<output>{WEIGHT_UNIT})?[?？。\s]*"
)
NUMERIC_REQUEST = re.compile(r"(?:多少|几)(?:枚|瓦(?:特)?|行|列|伏特|伏|安培|度电|像素|公斤|毫米|厘米|英寸|分钟|小时|杯|毫升)|"
                             r"瓦数|瓦特数|用水量|逻辑(?:处理器|核)个数|(?:像素|处理器)(?:的)?(?:行数|列数|个数|数量)")


def affirmed(pattern, text):
    return (match for match in pattern.finditer(text) if not NEGATED.search(text[:match.start()]))


@dataclass(frozen=True)
class MeasurementContract:
    owners: frozenset[str]
    axes: frozenset[str]
    rollup: bool
    changed_item: bool
    asks_quantity: bool
    aggregate_intent: bool

    @classmethod
    def from_request(cls, text):
        owners = set()
        for match in affirmed(SUBJECT, text):
            following = text[match.end():]
            boundary = CLAUSE_END.search(following)
            if boundary:
                following = following[:boundary.start()]
            if SOURCE_OWNER_SUFFIX.search(following) or REPORT.search(text[:match.start()]):
                continue
            prefix = CLAUSE_END.split(text[:match.start()])[-1]
            if SUBJECT_TO_MEASURE.match(following) or any(affirmed(WEIGH_OBJECT, prefix)):
                owners.add(match.lastgroup)
        axes = frozenset(match.lastgroup for match in affirmed(DIMENSION_CUES, text))
        # The normal specification row may report a rated total. It cannot
        # substitute for a sum across multiple independent items or periods.
        summed = [match for match in affirmed(ROLLUP, text) if not (
            match[0] in {"一共", "总共", "统共"} and PURCHASE_COUNT.match(text[match.end():])
        )]
        # A per-unit measurement cited as a calculation input does not replace
        # the quantity actually being asked.
        per_item = [match for match in affirmed(PER_ITEM, text) if not CALCULATION_BASIS.search(text[:match.start()])]
        operands = any(affirmed(ROLLUP_OPERAND, text)) or any(affirmed(DISTRIBUTED_OPERANDS, text))
        rollup = bool(summed and operands and (not per_item or summed[-1].start() > per_item[-1].start())
                      or any(affirmed(CALCULATED_DIFFERENCE, text)))
        return cls(frozenset(owners), axes, rollup, any(affirmed(ACTUAL_OPERAND, text)),
                   bool(NUMERIC_REQUEST.search(text)), bool(summed))

    def permits(self, row):
        if self.rollup or self.changed_item:
            return False
        if self.asks_quantity and row.get("source_column_title") and not row["unit"]:
            return False
        field = row["field"]
        if (allowed := FIELD_OWNERS.get(field)) is not None and not self.owners <= allowed:
            return False
        axes = LENGTH_FIELDS.get(field)
        return axes is None or not self.axes or bool(axes & self.axes)
