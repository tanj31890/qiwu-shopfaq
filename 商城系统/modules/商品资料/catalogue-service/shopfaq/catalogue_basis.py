"""Relate a complete measurement request to the basis of an official column."""

from functools import lru_cache
import json
from pathlib import Path
import re
from unicodedata import normalize

from catalogue_counts import COUNT_FIELDS, verified_count


INDEX = Path(__file__).resolve().parent / "v6_public" / "catalogue" / "registry-columns.json"
MANUFACTURER_INDEX = INDEX.with_name("registry-manufacturer.json")
COLUMN_KEYS = ("dataset", "source_field", "source_column_title", "field", "unit")
ROW_KEYS = ("source_dataset", *COLUMN_KEYS[1:])
MANUFACTURER_KEYS = ("id", "product_id", "source_group", "source_section", "field", "label", "unit")
REQUIRES_COMPLETE_BASIS = frozenset({"stroke_volume", "chuck_range", "formula_ph", "serving_temperature"})


def _basis(subject, attribute, basis, **conditions):
    return subject, attribute, basis, json.dumps(conditions, sort_keys=True, separators=(",", ":"))


@lru_cache(maxsize=1)
def _columns():
    index = json.loads(INDEX.read_bytes())
    if index["schema_version"] != 1 or tuple(index["key_fields"]) != COLUMN_KEYS:
        raise ValueError("Unsupported public registry column index")
    rows = {}
    for column in index["columns"]:
        key = tuple(column[field] for field in COLUMN_KEYS)
        if key in rows:
            raise ValueError("Duplicate public registry column")
        proof = column["proof"]
        semantics = _basis(proof["subject"], proof["attribute"], proof["basis"], **proof["conditions"]) if proof else None
        rows[key] = column["family"], semantics
    return rows


@lru_cache(maxsize=1)
def _manufacturer_rows():
    index = json.loads(MANUFACTURER_INDEX.read_bytes())
    if index["schema_version"] != 1:
        raise ValueError("Unsupported public manufacturer column index")
    rows = {}
    for row in index["rows"]:
        proof = row["proof"]
        if not proof or row["review_level"] != "retained_source_metadata":
            continue
        source = row["source"]
        key = (row["card_id"], source["document_id"], row["publisher"], source["section"], row["field"],
               row["label"], row["unit"])
        if key in rows:
            raise ValueError("Duplicate public manufacturer field")
        rows[key] = _basis(proof["subject"], proof["attribute"], proof["basis"], **proof["conditions"])
    return rows


LEAD = re.compile(r"^(?:(?:请问|麻烦|帮我|我(?:想|要)(?:知道|查|问|确认|了解)|想(?:问|知道)|"
                  r"(?:查|核对|确认|看)一下|查|核对)[,，:：\s]*)+")
PRODUCT_PRONOUN = re.compile(r"^(?:(?:这|该|本)(?:一)?(?:个|台|款|部|件|支|把)|此款|它)(?:的)?")
PUBLISHED = r"(?:(?:公示|登记|公开认证|认证|官方|官方认证|原厂(?:公布)?|厂家(?:公布|标注)?|标称|额定)(?:的|表里|记录里)?[,:，：]?)?"
EXACT_ASK = r"(?:的)?(?:是|为|有|能到|算作)?(?:多少|什么|哪种|哪一类|几(?:个|套|核)?)?"
UNIT_ASK = r"(?:英寸|寸|厘米|毫米|公分|华氏度|°f|分钟|秒|瓦特?|w|度电|千瓦时|kwh|升|(?:美制)?加仑|wh|瓦时|英尺|平方英尺|平方英寸|立方厘米|像素|gb|流明|千克|公斤|克|斤)?"
HOW_MANY = rf"(?:的)?(?:是|为|有|到|能到|大约|最多){{0,2}}(?:多少|几){UNIT_ASK}"
POWER = rf"(?:耗电(?:的)?功率|(?:总)?(?:输入)?(?:功耗|功率)|(?:用电|耗电)(?:有|要)?)\s*{EXACT_ASK}{UNIT_ASK}"
DURATION = rf"(?:还)?(?:可以|可|能)?(?:维持(?:供电)?|撑|坚持|续航|供电|运行|备电|持续)(?:时间|时长)?(?:多久|多长时间|{EXACT_ASK}{UNIT_ASK})"
WHOLE = r"(?:整机|(?:整|本)(?:台|体|机身)|机身|机器本身|机体|从整机外缘|机身外廓)的?"
TIME = r"(?:一个小时|一小时|一钟头|每个小时|每小时|单位小时|一小时内|一小时里)"
DENIED_CUP = (r"(?:(?:我)?(?:不用|不按|不要|不是按|别用|排除)(?:每杯)?\d+(?:\.\d+)?"
              r"(?:美制液量盎司|英制液量盎司|液量盎司|毫升|升)(?:每杯|的杯(?:子)?)?[,，])?")


def _want(subject, attribute, basis, pattern, **conditions):
    return _basis(subject, attribute, basis, **conditions), re.compile(rf"{PUBLISHED}(?:{pattern})")


DEVICE = {
    "ups": r"(?:不间断电源|ups)", "dishwasher": "洗碗机", "air_cleaner": r"(?:空气)?净化器",
    "ceiling_fan": "吊扇", "television": r"(?:电视(?:机)?)", "display_device": "显示器",
    "imaging_equipment": r"(?:打印机|一体机|多功能一体机)", "coffee_brewer": r"(?:咖啡机|冲煮机)",
    "water_cooler": "饮水机", "downlight": r"(?:筒灯|嵌入式灯具)",
    "room_air_conditioner": r"(?:房间)?空调(?:机)?", "freezer": r"(?:冷冻柜|冰柜)", "washer": "洗衣机",
    "electric_cooking_product": r"(?:电灶|灶具|电烹饪设备|电磁炉)", "dehumidifier": r"(?:抽湿机|除湿机)",
    "refrigerator": r"(?:冰箱|冷藏柜)", "dryer": r"(?:干衣机|烘干机)",
}
DIMENSIONS = {
    "width": rf"(?:外宽|水平宽度|宽度|左右(?:两边|两端)(?:的)?外(?:边|缘|沿)(?:之间|间)?(?:相距|间距|间隔)){EXACT_ASK}{UNIT_ASK}|(?:从)?左(?:侧|边)?外(?:缘|沿)(?:量)?到右(?:侧|边)?外(?:缘|沿)(?:多宽|{HOW_MANY})|(?:到底|究竟)?多宽",
    "depth": rf"(?:外深|外壳进深|前后进深|进深|深度|前后(?:两端)?外(?:缘|沿)(?:间的)?(?:距离|间距|间隔)?){EXACT_ASK}{UNIT_ASK}|(?:从)?前(?:侧|边)?外(?:缘|沿)(?:量)?到后(?:侧|边)?外(?:缘|沿)(?:多深|{HOW_MANY})|(?:到底|究竟)?多深",
    "height": rf"(?:外高|外壳高度|高度|顶端到最底端(?:的)?距离){EXACT_ASK}{UNIT_ASK}|(?:从)?底(?:部|端)(?:外缘)?(?:量)?到顶(?:部|端)(?:外缘)?(?:多高|{HOW_MANY})|(?:到底|究竟)?多高",
}
PROFILE = [
    _want(subject, attribute, "reported_product_dimension", rf"(?:{DEVICE[subject]}的?)?(?:{WHOLE})?(?:在规格上)?(?:{axis})")
    for subject in ("ups", "dishwasher", "room_air_conditioner", "washer", "electric_cooking_product", "refrigerator", "dryer")
    for attribute, axis in DIMENSIONS.items()
]
PROFILE += [
    _want("ups_energy_storage_system", "runtime", "certification_runtime",
          rf"(?:{DEVICE['ups']}的?)?(?:(?:储能系统|备电系统|电池)(?:在)?)?(?:在|按|接到|带)?{load}(?:负载|负荷)?"
          rf"(?:的?(?:认证|测试|运行)?(?:工况|条件|环境))?(?:下|时|之后|测试时)?(?:运行时|情况下)?[,，]?{DURATION}",
          load_fraction=fraction)
    for fraction, load in ((1, r"(?:满(?:载|负荷)|全(?:载|负荷)|100\s*%\s*(?:的)?额定(?:负载|负荷)|100\s*%)"),
                           (0.5, r"(?:半(?:载|负荷)|50\s*%\s*(?:的)?额定(?:负载|负荷)|50\s*%|额定(?:负载|负荷)的一半|一半(?:额定)?(?:负载|负荷))"))
]
PROFILE += [
    _want("ceiling_fan", "power_consumption", "certification_power",
          rf"(?:吊扇的?)?(?:{WHOLE})?(?:在|调到|拨到|开到|用|按|转到|以|把风速调到)?{mode}"
          rf"(?:的?(?:认证|测试)?(?:工况|条件)|运转|运作|转起来|运行|工作|转速)?(?:下|时|的时候)?[,，]?(?:的)?(?:整机的?)?{POWER}",
          fan_speed=speed)
    for speed, mode in (("low", r"(?:低速(?:档|挡)?|最低(?:档|挡|风速)|最慢(?:档|挡|风速))"),
                        ("high", r"(?:高速(?:档|挡)?|最高(?:档|挡|风速)|最快(?:档|挡|风速))"))
]

PROFILE += [
    _want(subject, "weight", basis,
          rf"(?:整(?:支|把|条|件|台)|原装)?(?:{object_name})(?:本身|本体)?(?:的)?"
          rf"(?:(?:净重|自重|重量){EXACT_ASK}{UNIT_ASK}|(?:有|是|究竟)?多(?:重|沉)|"
          rf"(?:有|是)?(?:多少|几)(?:千克|公斤|克|斤|磅))")
    for subject, object_name, basis in (
        ("shorts", r"短裤|裤子", "manufacturer_reported_weight"),
        ("hand_pump", r"(?:打)?气筒|手动气泵", "manufacturer_reported_weight"),
        ("room_air_conditioner", DEVICE["room_air_conditioner"], "reported_product_weight"),
    )
]

SCREEN_DIAGONAL = (rf"(?:自身|本身)?(?:的)?(?:可视|有效显示)?(?:屏(?:幕|面)|显示区(?:域)?|画面区(?:域)?)(?:的)?"
                   rf"(?:对角线(?:长度)?{EXACT_ASK}{UNIT_ASK}|两(?:个)?对角(?:点)?(?:之间|间)(?:的)?"
                   rf"(?:直线距离|距离|相隔|相距|间隔|一量)(?:有|为|是)?(?:多长|{HOW_MANY}))")
PROFILE += [
    _want("ceiling_fan_blade_sweep", "diameter", "reported_span",
          rf"(?:吊扇的?)?(?:扇叶|叶片|风叶)(?:转动|转一圈|转起来|扫过|划过|旋转|扫掠)(?:所)?(?:形成|画出|扫出)?(?:的)?(?:整(?:个|圈))?"
          rf"(?:圆|圆圈|圆面|范围|区域)(?:的)?(?:直径{EXACT_ASK}{UNIT_ASK}|横跨{HOW_MANY})"),
    _want("television_visible_screen", "diagonal_size", "reported_visible_diagonal", rf"(?:电视(?:机)?的?)?{SCREEN_DIAGONAL}"),
    _want("computer_integrated_display", "diagonal_size", "reported_integrated_diagonal",
          rf"(?:电脑的?)?(?:自带|内置|内建|集成)(?:的)?{SCREEN_DIAGONAL}"),
    _want("display_screen", "screen_size", "reported_screen_size",
          rf"(?:显示器的?)?(?:显示屏|屏幕|可视显示区域)(?:的)?(?:尺寸{EXACT_ASK}{UNIT_ASK}|{HOW_MANY})"),
    _want("display_screen", "resolution", "native_pixel_resolution",
          rf"(?:显示器的?)?(?:屏幕|面板|显示屏|液晶面板)(?:自己|本身|物理上)?(?:的)?(?:原生|本征|物理)?"
          rf"(?:分辨率|像素(?:规格|矩阵|横纵|行列)(?:大小)?){EXACT_ASK}{UNIT_ASK}"),
    _want("dishwasher_tub", "material", "reported_tub_material",
          rf"(?:洗碗机的?)?(?:内桶|内胆|洗涤内腔)(?:本体|本身)?(?:的材质|采用的材料|用的材料|的材料){EXACT_ASK}"),
    _want("dishwasher", "water_use", "certification_per_cycle",
          rf"(?:洗碗机的?)?(?:(?:一次|每次|单次|一个|每个)(?:完整(?:的)?)?(?:洗涤|清洗|运行)(?:周期|循环)?|每(?:周期|轮))"
          rf"(?:的)?(?:要|会)?(?:用|耗|消耗)(?:水量?|掉)?(?:{HOW_MANY}|是(?:多少)?{UNIT_ASK})", period="cycle"),
    _want("coffee_brewer_served_output", "temperature", "maximum_certification_temperature",
          rf"(?:咖啡机的?)?(?:在|采用|按)?(?:重负(?:荷|载)|高负(?:荷|载)|重度使用|高强度使用)(?:的)?(?:冲煮|冲泡|酿造)"
          rf"(?:试验|测试)(?:里的|中|时|下|期间)?的?[,，]?(?:咖啡的?)?(?:最高(?:供应|出品|供饮|出杯)(?:温度|水温){EXACT_ASK}{UNIT_ASK}|"
          rf"(?:供应|出品|供饮|出杯)(?:的)?(?:最高温度{EXACT_ASK}{UNIT_ASK}|温度最高{HOW_MANY}))", test="heavy_use_brew"),
    _want("coffee_brewer", "preheat_time", "reported_preheat_time",
          rf"(?:咖啡机的?)?(?:机器)?(?:预热(?:需要|要|用|得花)?(?:多长时间|多久|{HOW_MANY})|预热(?:时间|时长){EXACT_ASK}{UNIT_ASK})"),
    _want("coffee_brewer", "brew_throughput", "certification_production_rate",
          rf"(?:咖啡机的?)?(?:{TIME})(?:的)?(?:可|能|可以)?(?:出品|产出|生产|冲煮|冲出)(?:咖啡)?(?:量)?{HOW_MANY}(?:咖啡)?", period="hour"),
    _want("coffee_brewer_tank", "capacity", "reported_tank_capacity",
          rf"(?:咖啡机的?)?(?:(?:自带|本机的|原装)(?:的)?)?(?:水箱|储水箱)(?:的)?(?:最大)?(?:容量|容积|能装){EXACT_ASK}{UNIT_ASK}"),
    _want("air_cleaner_served_room", "area", "reported_room_size",
          rf"(?:净化器的?)?(?:登记(?:里)?的)?(?:适用|面向|覆盖)(?:的)?(?:房间|室内)(?:的)?(?:面积){EXACT_ASK}{UNIT_ASK}"),
    _want("air_cleaner_filter", "filter_type", "reported_classification",
          rf"(?:净化器的?)?第(?:一|1)(?:片|个|层|号)?滤(?:网|芯)(?:的)?(?:类型|种类|类别){EXACT_ASK}", filter_index=1),
    _want("certified_computer_cpu", "core_count", "physical_core_count",
          rf"(?:电脑的?)?(?:cpu|处理器)(?:的)?(?:物理核心|物理核)(?:有)?(?:个数|数量|数目|总数|数)?{EXACT_ASK}"),
    _want("certified_computer_system_memory", "memory_capacity", "certified_configuration",
          rf"(?:认证配置(?:中的|的)?|电脑的)?(?:系统内存|原配内存)(?:的)?(?:容量|大小|总量)?{EXACT_ASK}{UNIT_ASK}"),
    _want("certified_computer_battery", "energy_capacity", "total_battery_energy",
          rf"(?:电脑的?)?(?:配备的|自带的|内置的)?(?:电池|电池组)(?:的)?(?:总储能|总能量|总容量|储能总量){EXACT_ASK}{UNIT_ASK}"),
    _want("downlight_emitted_light", "color_rendering_index", "reported_index",
          rf"(?:筒灯的?)?(?:灯光|出光)(?:的)?(?:显色指数|还原色彩指数|cri){EXACT_ASK}"),
    _want("downlight", "luminous_flux", "total_light_output",
          rf"(?:筒灯的?)?(?:{WHOLE})?(?:发出(?:的)?(?:光的)?总光通量|总光通量|总的出光量|出光总量){EXACT_ASK}{UNIT_ASK}"),
]
ANNUAL = r"(?:认证(?:表)?(?:给出|登记|写)(?:的)?)?(?:每年|一年|按年|全年|年度)(?:的)?(?:整机的?)?(?:估算|预计)?"
ANNUAL_ENERGY = (rf"{ANNUAL}(?:(?:电量|用电量|耗电量|消耗电量|用电|耗电|消耗电){HOW_MANY}|"
                 rf"(?:用|耗|消耗|耗费)(?:多少|几)(?:千瓦时|度电|kwh))")
PROFILE += [
    _want(subject, "energy_use", "certification_estimated_annual_energy" if subject == "dryer" else "certification_annual_energy",
          rf"(?:{DEVICE[subject]}的?)?{ANNUAL_ENERGY}", period="year")
    for subject in ("air_cleaner", "dishwasher", "room_air_conditioner", "freezer", "washer", "electric_cooking_product",
                    "dehumidifier", "refrigerator", "dryer")
]
PROFILE.append(_want("washer", "water_use", "certification_annual_water",
                     rf"(?:洗衣机的?)?{ANNUAL}(?:(?:用水量|耗水量|消耗水量|用水|耗水|消耗水){HOW_MANY}|"
                     rf"(?:用|耗|消耗)(?:多少|几)(?:升|(?:美制)?加仑))", period="year"))
PROFILE += [
    _want("television", "power_consumption", "certification_average_power",
          rf"(?:电视(?:机)?的?)?(?:在)?(?:打开(?:电源)?|开着|开机|开的|正常开机)(?:时|状态下|模式|模式下)?(?:的)?"
          rf"(?:认证值里的|认证表的|认证测试的|认证的)?(?:平均){POWER}", power_mode="on"),
    _want("display_device", "power_consumption", "certification_power",
          rf"(?:显示器的?)?(?:在)?(?:打开(?:电源)?|开着|开机|开的|正常开机)(?:时|状态下|模式|模式下)?(?:的)?{POWER}", power_mode="on"),
]
PROFILE += [
    _want("imaging_equipment", "power_consumption", "certification_power",
          rf"(?:打印机|一体机)?(?:的)?(?:在)?{mode}(?:时|状态下|模式|模式下|的时候)?(?:的)?{POWER}", power_mode=value)
    for mode, value in ((r"(?:休眠|睡眠)", "sleep"), (r"(?:关机|关闭电源)", "off"))
]

PROFILE += [
    _want(f"dispensed_{side}_water", "temperature", "certification_dispensed_temperature",
          rf"(?:饮水机的?)?(?:从)?(?:{stream}(?:出水口|出口|端|龙头|口)(?:直接)?(?:流出|放出|接出|出来)(?:的)?(?:{stream})?|"
          rf"(?:出水口|出口)(?:直接)?(?:流出|放出|接出)(?:的)?{stream}|{stream}(?:出水口|出口)(?:的)?)"
          rf"(?:的)?(?:水温|温度|有多(?:烫|冷|热|凉)){EXACT_ASK}{UNIT_ASK}", water_stream=side)
    for stream, side in (("冷水", "cold"), ("热水", "hot"))
]
PROFILE += [
    _want("cold_water_dispenser", "throughput", "certification_dispensing_rate",
          rf"(?:饮水机的?)?(?:{TIME})(?:冷水(?:口|出口|龙头|端)(?:能|会|可)?(?:放|接|出)|(?:能|可)?(?:从)?冷水(?:口|出口|端|龙头)(?:放|接|出))"
          rf"(?:出|到)?{HOW_MANY}(?:冷水)?", period="hour", water_stream="cold"),
    _want("hot_water_dispenser", "throughput", "certification_cup_rate",
          rf"(?:饮水机的?)?{DENIED_CUP}(?:按|照)?(?:(?:每杯|一杯)(?:是|按|装|为|算)?(?:6(?:\.0+)?|六)美制液量盎司|"
          rf"(?:6(?:\.0+)?|六)美制液量盎司(?:每杯|/杯))(?:算|计算|计)?[,，]?"
          rf"(?:{TIME})(?:热水(?:口|出口|龙头|端)?(?:能|可以|可)?(?:放|供|出|接)(?:出|给|到)?(?:多少|几)杯|"
          rf"(?:能|可以|可)?(?:放|供|出|接)(?:出|给|到)?(?:多少|几)杯热水)",
          period="hour", water_stream="hot", cup_volume_fl_oz_us=6),
    _want("hand_pump", "displaced_air_volume", "manufacturer_full_push_pull_volume",
          rf"(?:(?:这款)?气筒(?:的)?)?(?:(?:往里)?推(?:一下|一次|一回)(?:再|和|加上|并且|并|随后|然后)(?:往外)?拉(?:一下|一次|一回)|"
          rf"(?:往外)?拉(?:一下|一次|一回)(?:再|和|加上|并且|并|随后|然后)(?:往里)?推(?:一下|一次|一回)|"
          rf"一推一拉|一拉一推|完整(?:的)?一(?:个)?推拉循环|一个完整(?:的)?推拉循环)(?:的)?[,，]?(?:总共|合在一起|加起来|加总|合计|总计)?"
          rf"(?:能|可|可以)?(?:排出|排气(?:量)?(?:有)?|打出|送出)(?:的)?(?:空气|气体)?(?:体积)?{EXACT_ASK}{UNIT_ASK}(?:气|空气)?",
          cycle="one_pull_and_one_push"),
    _want("tool_chuck", "diameter_grip_range", "manufacturer_clamping_range",
          rf"夹头(?:可|能|可以)?(?:夹持|夹住|夹紧|夹)(?:的|得住的)?(?:钻柄|(?:钻头|钻杆)(?:的)?(?:柄部|柄|杆部))"
          rf"(?:的)?(?:直径范围|直径区间|能有多粗(?:到多细)?){EXACT_ASK}{UNIT_ASK}"),
    _want("serum_formula", "ph_range", "manufacturer_market_formula",
          rf"(?:原始|原厂|未稀释的?|原液|未兑水的?)?(?:精华(?:液)?|原液|配方)(?:原液|原始配方|原配方)?(?:的)?"
          rf"(?:酸碱度|酸碱范围|ph(?:值|范围)?){EXACT_ASK}"),
]
PATTERNS = dict(PROFILE)
UNIT_TYPES = {
    "length": ("英寸", "寸", "厘米", "毫米", "公分", "英尺", "mm", "cm", "in"),
    "temperature": ("华氏度", "摄氏度", "°f", "°c", "度"),
    "time": ("分钟", "秒", "小时", "钟头", "min"),
    "power": ("瓦", "瓦特", "w"),
    "energy": ("度电", "千瓦时", "kwh", "wh", "瓦时"),
    "volume": ("毫升", "升", "美制加仑", "加仑", "立方厘米", "usgal"),
    "area": ("平方英尺", "平方英寸", "平方米"),
    "pixels": ("像素",), "memory": ("gb",), "light": ("流明",), "cups": ("杯",),
    "mass": ("千克", "公斤", "克", "斤", "磅", "kg", "lb", "g"),
}
UNITS = {unit: kind for kind, units in UNIT_TYPES.items() for unit in units}
UNIT_PATTERN = re.compile(r"(?:多少|几)(" + "|".join(sorted(UNITS, key=len, reverse=True))
                          + r")(?=$|咖啡$|热水$|冷水$|气$|空气$)")
ATTRIBUTE_UNITS = {
    "width": "length", "height": "length", "depth": "length", "diameter": "length", "diagonal_size": "length",
    "screen_size": "length", "diameter_grip_range": "length", "temperature": "temperature", "runtime": "time",
    "preheat_time": "time", "power_consumption": "power", "energy_use": "energy", "energy_capacity": "energy",
    "water_use": "volume", "brew_throughput": "volume", "throughput": "volume", "capacity": "volume", "displaced_air_volume": "volume",
    "resolution": "pixels", "memory_capacity": "memory", "luminous_flux": "light", "area": "area", "weight": "mass",
}


@lru_cache(maxsize=2048)
def _request_text(question):
    question = normalize("NFKC", question).casefold().strip(" ,，:：。？！?!")
    question = LEAD.sub("", question)
    question = PRODUCT_PRONOUN.sub("", question)
    return re.sub(r"\s+", "", question.strip(" ,，:：。？！?!").rstrip("呢呀啊吗"))


def _row_proof(row, record):
    proof = None
    if record.issuer == "certification" and record.dataset and record.entry and record.dataset == row.get("source_dataset"):
        column = _columns().get(tuple(row.get(key) for key in ROW_KEYS))
        if column and row["family"] == column[0]:
            proof = column[1]
    elif record.issuer == "manufacturer" and row.get("source_group"):
        proof = _manufacturer_rows().get(tuple(row.get(key) for key in MANUFACTURER_KEYS))
    return proof


def catalogue_count(row, record, question):
    if row["field"] in COUNT_FIELDS:
        return verified_count(row, _row_proof(row, record), _request_text(question))
    return None


def verifies_catalogue_basis(row, record, question):
    proof = _row_proof(row, record)
    pattern = PATTERNS.get(proof)
    if not pattern:
        return False
    text = _request_text(question)
    if not pattern.fullmatch(text):
        return False
    if unit := UNIT_PATTERN.search(text):
        expected = "cups" if proof[2] == "certification_cup_rate" else ATTRIBUTE_UNITS.get(proof[1])
        return expected == UNITS[unit[1]]
    return True
