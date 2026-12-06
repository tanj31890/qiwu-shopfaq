"""Interpret a requested catalogue measurement independently of available cards."""

from dataclasses import dataclass
from decimal import Decimal
import re
from unicodedata import normalize

from catalogue_record import RecordRequest, hide_source_locations, requested_record
from inquiry_parts import REQUEST_VERB, STRONG_QUESTION
from measurement_contract import CALCULATED_DIFFERENCE, MeasurementContract
from purchase_intent import QUESTION


@dataclass(frozen=True)
class CatalogueReading:
    # None is a recognized relation for which the catalogue cannot supply a value.
    field: str | None
    ambiguous: bool = False


TIME_UNIT_SUFFIX = r"\s*(?:[·⋅∙/\-]\s*)?(?:小时|时|h)"
MEASUREMENT_ASK = re.compile(r"多[宽高深厚大重沉长久]|(?:有|包括)哪些|几(?:千?瓦|(?:华氏|摄氏)?度|公分|厘米|毫米|斤|公斤|克|分钟|秒|小时|杯|盎司|加仑|套)")
POWER = rf"(?:瓦特|瓦数|瓦)(?!特|{TIME_UNIT_SUFFIX})|功率|功耗|(?<![a-z])w(?![a-z]|{TIME_UNIT_SUFFIX})"
ENERGY_ASK = re.compile(rf"(?:多少|几|用电量(?:是|为)?)[\s\d.约]*(?:度电|(?:千?瓦(?:特)?|k?w){TIME_UNIT_SUFFIX})")
POWER_SETTING = re.compile(r"档|挡|档位|挡位|风速|最慢|最快|待机|休眠|闲置|无人使用")
DURATION = r"多久|多长时间|几(?:分钟|秒|小时)|多少(?:分钟|秒|小时)"
CAPACITY = r"容积|容量|多少(?:公)?升|几(?:公)?升"
RATE = r"(?:每(?:个)?|一(?:个)?|单个?|连续.{0,8}一(?:个)?)\s*(?:小时|钟头)|(?:供|接|出|放).{0,8}(?:每小时|小时累计)"
WATER_AMOUNT = r"多少(?:美制)?(?:加仑|杯|升|毫升)|几(?:大|小|标准)?杯|供水量|出水量"
TEMPERATURE = r"水温|华氏|摄氏|(?:多少|几)度(?!电)"
COLD = r"冷水|冷端|冷的那边|冰水|制冷的那边"
HOT = r"热水|热端|热的那边|开水|加热的那边"
MINIMUM = re.compile(r"最小|最少|至少|下限|不小于")
MAXIMUM = re.compile(r"最大|最多|至多|上限|不超过|能塞(?:进|下)多大")
UNLISTED_MODE = re.compile(r"中(?:间|速)?(?:那一)?[档挡]|中等风速|超过.{0,6}额定|三分之一|四分之一")
ALTERED_WATER = re.compile(
    r"兑(?:水|冷|热)|混合后|放凉|保温壶|烧开后|存放|放了(?:一|\d)|冷却后|再次加热|"
    r"(?:静置|搁置|晾)(?:了|后|一|几|\d)|加(?:了|过)?冰(?:块|后)?"
)
WATER_DISPENSING_FIELDS = frozenset({"cold_water_temp", "hot_water_temp", "cold_water_rate", "hot_water_rate"})
WATER_POINT = re.compile(
    r"(?P<inlet>(?:进|入)水(?:口|端|侧|管(?:路)?|接口|处)?|供水管(?:路)?|(?:原|源)水(?:管|桶)?|"
    r"进入(?:机器|机子|设备|饮水机)之前)|"
    r"(?P<external>外接(?:水龙头|水嘴|软管|水管|管路)|(?:出水口|龙头)(?:以外|下游)|"
    r"(?:杯子?|水杯|茶杯|纸杯|保温杯|水壶|水瓶|暖水瓶|碗|罐|桶|容器)(?:[里中内]|里面|的水))|"
    r"(?P<outlet>出水(?:口|端|处)?|(?:冷|热)(?:水)?(?:口|端|龙头|水嘴)|水龙头)"
)
WATER_TEMPERATURE_LIMIT = re.compile(
    r"[上下]限|阈值|不(?:得|能)?(?:高于|低于|超过)|"
    r"(?:最高|最低|允许|许可)[^，,。！？!?；;]{0,10}(?:水温|温度|多少度|几度)"
)
WATER_VALUE_REQUEST = re.compile(r"多少|几(?:华氏度|摄氏度|度|(?:大|小|标准)?杯|毫升|公?升|加仑)|多[烫冷热凉]")
WATER_PURPOSE = re.compile(
    r"以便|(?:好|方便)(?:我|我们)?(?:选|挑|配|买|接|装|换)|用来|"
    r"(?:供给|提供给|输送给|送往)(?=外接|另外的|另一|我家|自家)|才(?:可以|能)(?:送入|接到|接入|供给)"
)
HOT_WATER_SUBJECT = re.compile(
    r"(?:热水|开水)(?=(?:的)?(?:出水|出口|口|龙头|水嘴|流出|从(?:出水口|龙头|水嘴)|"
    r"接出来|放出来|水温|温度|(?:有|是|为)?(?:多少|几)度|供应量))"
)
OFFLINE = re.compile(r"(?:(?:关|断|拔)(?:掉|闭|开|了)?|不|没|未)(?:联网|网络|网线|路由器|wifi)|"
                     r"(?:联网|网络|网线|路由器|wifi).{0,4}(?:关掉|关闭|拔掉|断开)|不让(?:它|设备|机器)连(?:上|得上|网)")

POT_SCOPE = re.compile(r"(?:内盆|里盆|花盆|小盆|外套的盆|放进去的盆|放进去的.{0,3}盆|里面的.{0,3}盆|套在里面.{0,4}盆)")
CONTAIN = re.compile(r"适配|套(?:在|进|入)|放(?:在|进|入|下)|装(?:在|进|入|得下)|容纳|塞(?:进|入)")
DIAMETER = re.compile(r"直径|多宽|多大|几厘(?:米)?|多少(?:厘|公分)")
POT_AS_INSERT = re.compile(
    r"(?:把|将|让)(?P<insert>本款|这款|该款|它|这(?:个|只|款)?(?:花)?盆).{0,8}(?:套|放|装|塞|嵌)(?:进|入|在|到)|"
    r"(?:本款|这款|该款|这(?:个|只|款)?(?:花)?盆)(?:整个)?(?:被|要|该|想要)?(?:套|放|装|塞|嵌)"
    r"(?:进|入|在|到).{0,6}(?:外盆|另(?:一|个|只)|别的|我家|我自己的)|"
    r"(?:容纳|套住|装下|放下|罩住)(?:本款|这款|该款|它|这个盆|这只盆|这盆)"
)
POT_RECEIVER = re.compile(r"(?:套|放|装|塞|嵌)(?:进|入|在|到)\s*(?:本款|该款|这款)(?:里面|里|内|中)?")
LID = re.compile(r"盖|盒盖")
BOX = re.compile(r"盒[身体子]|箱[身子体]|储物盒|收纳盒")
MATCH_LID = re.compile(r"扣合|扣得上|配得上|配合|匹配|适配|搭配|盖(?:到|在|上)|合得上|对得上")
LID_BODY = re.compile(r"盖(?:本身|自己|本体)|盖(?:面|板)(?:自身|的)?")
ONE_SENTENCE = re.compile(r"[^。！？!?；;\r\n]+[?？]?")
LIST = re.compile(r"分别|分项|清单|这几项|两[个项处]问题|另外|顺便|再问|还有|或者|两者")
BAG_PART = re.compile(r"电脑夹袋|电脑夹层|平板夹层|前袋|前仓|背部夹层|夹袋")
STANDARD_RACKS = re.compile(
    r"^[\s，,]*(?:上面和下面|上层(?:和|及|与)下层|上下(?:两层)?|两层)(?:的)?碗篮"
    r"(?:都在|都装着|一起用|都装上|均在位)(?:的时候|时|的情况下)[\s，,]*"
)
SETTING_REQUEST_HEAD = re.compile(
    r"^(?:[\s，,:：]+|请(?:问|核对)?|我(?:只)?想(?:知道|问|查)|麻烦(?:帮我)?(?:看一下|查一下)?|"
    r"想知道|只问|只查|(?:帮我)?(?:确认|核对|查)一下|帮我(?:确认|核对)|"
    r"(?:原厂|官方)(?:的)?(?:记录|资料|规格)(?:里|的)?|(?:标称|额定|标准|认证)(?:的)?)+"
)
WHOLE_DISHWASHER = (r"(?:(?:整台(?:洗碗机|机器)?|整机|本机|(?:这|该)(?:一)?(?:台|款|个)"
                    r"(?:洗碗机|机器)?|洗碗机)(?:本身|本体)?(?:的)?\s*)?")
STD_DISHES = r"(?:(?:标准|成套)?(?:餐具|碟筷|碗盘))"
PER_CYCLE = (r"(?:能(?:够)?|可(?:以)?|大约|大概|同一(?:次|轮)|同时|一口气|一(?:次(?:性)?|轮|回)|"
             r"(?:一|每)个(?:完整)?(?:洗涤)?周期|每(?:次|轮)|单(?:次|轮)|最多|最大|正常(?:使用|装载)(?:时)?)")
DISH_SETTINGS = re.compile(
    rf"{WHOLE_DISHWASHER}(?:{STD_DISHES}(?:的)?)?(?:{PER_CYCLE}){{0,5}}"
    rf"(?:洗|装|放|盛|容纳)(?:进(?:去)?|得下|得动|得了|下)?(?:{PER_CYCLE}){{0,2}}"
    rf"(?:多少|几)\s*(?:标准)?套(?:{STD_DISHES})?|"
    rf"{WHOLE_DISHWASHER}(?:最大|标称|额定)?{STD_DISHES}(?:的)?套数(?:的上限)?(?:是多少|多少)?"
)
ACTUAL_MEASUREMENT = re.compile(
    r"(?:实地|现场|本次)(?:量|称|测|检测)|实际(?:量|称|测)(?:出来|得|到)?|(?:我家|我这台|我这件).{0,12}(?:真的|实际|实测)|"
    r"改过之后|维修完.{0,8}实测|(?:称|量|测)(?:出来|得出).{0,8}(?:是|有)?(?:多少|几)"
)
EXTERNAL_MEASUREMENT = re.compile(
    r"(?:按|根据|依据|以|用|看)(?:我(?:家|的|这边)?|自家|用户|买家)?(?:自己的?)?"
    r"(?:[^，,。；;！？?!]{0,6}(?:实测|读到|测出|测得)的?)?"
    r"(?:插座(?:式)?(?:电表|表|功耗计|功率计)|电耗表|电表|功耗计|功率计|温度计|电子秤|测量工具)(?:的?(?:读数|实测))?|"
    r"(?:骑友|买家|网友|用户|店员|第三方|我|我们|朋友|评测).{0,5}(?:自己)?实测(?:的|说|出来|结果)|"
    r"(?:按|依据|根据|只看|只用|仅看|仅用).{0,6}(?:卖家实测|网评|买家评论|第三方测评|第三方检测|实物实测)|"
    r"(?:按|依据|根据|照|用|看).{0,9}(?:随箱|随附|随货)(?:的)?(?:说明书|手册|纸质资料)|"
    r"(?:按|依据|根据|照|用|看).{0,8}(?:门店|经销商|店家|商家|卖家).{0,10}(?:记录|实测|参数表|数据)|"
    r"(?:我|用户|买家)(?:收到|手上|手里|拿到).{0,10}(?:这|那)?[瓶盒箱件].{0,8}(?:印|标|写|贴)"
)
EDITION_REQUEST = re.compile(
    r"(?:同款|同型号|问的是|查的是|查的?是|要的是|我手上的是|这个型号的|这(?:一)?款的|"
    r"[，,。；;:：]\s*)(?:对应的?)?\s*(?:20\d{2}\s*(?:年)?(?:新|旧|改|升级)?(?:款|版|型|批次)|"
    r"(?:欧洲|欧盟|英|美|北美|加拿大|澳洲|日本|中国|大陆|国行|英国|美国|海外|国际|港澳)(?:地区)?(?:版|款|规格)|"
    r"(?:新版|旧版|新款|旧款|第[一二三四五六七八九十\d]+代|升级版|改版|改款|加大版|青春版|纪念版))|"
    r"(?:后来|之后|后来的|那一批).{0,5}(?:那版|一版|改版|加[长宽高大]|新的版)"
)
TEST_CONDITION = re.compile(
    r"(?P<electric>\d+(?:\.\d+)?\s*(?:伏(?:特)?|v(?![a-z])|赫兹|hz))\s*(?:电压|频率|供电|市电)?\s*(?:下|时|条件|环境|运行)|"
    r"(?P<room>(?:狭窄|偏小|窄|密闭|敞开|没通风|没有通风|不通风)(?:的)?(?:房间|室内|空间|房内))"
    r"|(?P<elapsed>(?:隔夜|一夜|整夜|一晚|整晚|\d+\s*(?:个小时|小时|分钟)))(?:之)?后(?:的)?(?:第一|首)[杯次份壶]"
    r"|(?P<connector>(?:通过|借助|搭配|加装|接上|配上|装着|用了?|用上)\s*[^，,。；;！？?!]{0,8}?"
    r"(?:转接(?:头|器|线|套|夹具)|转换(?:头|器|线|夹具)|延长(?:线|杆)|外接模块|软管))"
    r"|(?P<temperature>\d+(?:\.\d+)?\s*(?:摄氏度|华氏度|℃|°[cf]))(?=\s*(?:时|下|条件|环境))"
    r"|(?:冷水|热水|离开出水嘴|接出来|倒出来).{0,12}(?P<delay>(?:搁|放|等)(?:上|了)?(?:一会|半分钟|半小时|几秒|\d+\s*(?:分钟|秒|小时)))(?:才|再|后|之后)"
    r"|(?P<wear>(?:用过|已经用|已经使用|已用|服役|老化).{0,8}(?:年|月|老旧|衰减))[^，,。；;！？?!]{0,7}(?:电池|电瓶)"
)
EXPLICIT_TEST_BASIS = re.compile(
    r"(?:^|[\s，,。；;])(?:仅|只)?(?:在|按|采用|用|当)\s*"
    r"(?P<basis>[^，,。；;！？?!]{2,28}?)(?:的)?(?:工况|使用条件|试验条件|测试条件|供电条件|环境|条件)"
    r"(?:下|时|内|中|(?:进行)?测试|运行|使用)"
)
HYPOTHETICAL_SETUP = re.compile(
    r"(?:假如|假设|如果|倘若|要是)(?P<setup>[^，,。；;！？?!]{0,26}?"
    r"(?:装[进到入]|封在|挂到|放进|套进|夹在|隔着|浸在|拔掉|换上|改接)[^，,。；;！？?!]{2,18}?)"
    r"(?=再(?:开|用|量|测)|然后|[，,。;；]|还(?:能|会|可)|维持时|要(?:用|耗))"
)
# These field titles themselves document the stated basis in the retained registry.
DOCUMENTED_TEST_BASES = {
    ("full_load_runtime", "Energy Storage System Runtime at 100% Load (min.)"):
        {"满载", "全载", "满负荷", "全负荷", "100%负载", "100%额定负荷"},
    ("half_load_runtime", "Energy Storage System Runtime at 50% Load (min.)"):
        {"半载", "半负荷", "50%负载", "50%额定负荷", "额定负荷的一半", "额定负载的一半"},
    ("high_speed_power", "Fan Power Consumption-High Speed (W)"):
        {"最高档", "最高挡", "高速档", "高速挡", "最高风速", "高速"},
    ("low_speed_power", "Fan Power Consumption-Low Speed (W)"):
        {"最低档", "最低挡", "低速档", "低速挡", "最低风速", "低速"},
    ("serving_temperature", "Maximum serving temperature during heavy-use brew test (°F)"):
        {"重负荷冲煮", "重负载冲煮", "高负荷冲煮", "重度使用冲煮", "高强度使用冲煮"},
}
NOMINAL_TEST_BASES = frozenset({"正常", "额定", "标称", "标准", "认证", "官方", "厂家标明", "厂商标示"})
FOREIGN_COUNTERPART = re.compile(
    r"(?:第三方|其它牌子|其他品牌|别家|异牌|任意品牌|通用款|自己做|自制|非原厂|非原装|别的牌子)"
    r"[^。；;！？?!]{0,12}(?:盒(?:身|体|子|盖)|箱(?:身|体|子|盖)|盖(?:子|板)|接头|气嘴|钻杆?|花盆|内盆)|"
    r"(?:换了?|更换|替换|改用|去掉|取下|拆掉|拿走|少了|缺)(?:过|了)?[^。；;！？?!]{0,8}"
    r"(?:密封圈|卡扣|橡胶圈|夹爪|嘴头|底托|内胆|隔层)(?:之后|以后|时|后|的情况下)?"
)
FIT_FIELDS = frozenset({"lid_fit", "bookcase_fit", "valve_fit", "chuck_range", "pot_max_diameter", "laptop_slot", "tablet_slot"})
EXCLUDED_CONDITION = re.compile(r"(?:不是|不在|不用|不走|不拨(?:到)?|不调(?:到)?|不按|并非|排除|除开|先不看|不要查)\s*$")
NEGATED_PREFIX = re.compile(r"(?:没有|不(?:想|要|用|必|需|考虑|采用|进行|再)?|未(?:曾)?|没|别|并非|排除)\s*$")
DIFFERENCE = re.compile(r"(?:增加|减少|下降|上升|高了|低了|少耗|多耗|多费|差了|相差|差值)(?:了|约|大概)?(?:多少|几)|差值|增量")
BODY_EXCLUSION = re.compile(r"(?:不(?:带|算|装|含)|去掉)电池|电池不(?:算|在)")
SERVING_QUANTITY = r"(?:\d+(?:\.\d+)?|[一二两三四五六七八九十]{1,4})"
SERVING_UNIT = r"(?:美制液量盎司|英制液量盎司|液量盎司|(?:us\s*)?fl\s*oz|毫升|ml|厘升|cl|升)"
SERVING_BASIS = re.compile(
    rf"(?:每|一)(?:一)?杯(?:的?容量|装|按|是|为|算作)?\s*(?P<first>{SERVING_QUANTITY})\s*(?P<first_unit>{SERVING_UNIT})|"
    rf"(?P<last>{SERVING_QUANTITY})\s*(?P<last_unit>{SERVING_UNIT})\s*(?:/?\s*(?:每杯|一杯)|/杯|的杯(?:子)?)"
)
EXCLUDED_SERVING_BASIS = re.compile(
    r"(?:不(?:用|拿|选|按|以|照|算|要|打算|采用)|别(?:用|按|拿|选)|并非|排除|不是)(?:按|照|用|拿)?\s*$"
)
DENIED_QUANTITY = re.compile(rf"(?P<amount>{SERVING_QUANTITY})\s*(?P<unit>{SERVING_UNIT})(?=\s*[,，。；;])")
SERVING_NUMERALS = dict(zip("一二两三四五六七八九", (1, 2, 2, 3, 4, 5, 6, 7, 8, 9)))
SERVING_UNITS = {"ml": "毫升", "cl": "厘升", "usfloz": "美制液量盎司"}
LOGICAL_PROCESSORS = re.compile(r"逻辑(?:处理器|cpu|核心|核数|核)|线程数|(?:超|逻辑)线程(?:的)?(?:个数|数量)", re.I)
REQUESTED_COUNT = re.compile(r"几(?:个|核|条|行|列)|多少(?:个|核|条|行|列)?|个数|数量|数目|几个")
PIXEL_AXES = re.compile(r"像素(?:点|矩阵|分辨率)?(?:的)?(?:行数|列数|横向|纵向|横竖)|"
                        r"(?:多少|几)(?:个)?[行列][^。！？!?；;\r\n]{0,12}(?:像素|画点)|"
                        r"(?:横向|纵向|横竖|(?:每|一)[行列])[^。！？!?；;\r\n]{0,10}(?:多少|几)(?:个)?(?:像素|画点)")
PIXEL_AXIS_PAIR = re.compile(r"(?:多少|几)(?:个)?([行列])\s*[,，、和与及]\s*(?:多少|几)(?:个)?(?!\1)[行列](?:的)?(?:像素|画点)")
SIGNAL_OWNER = (r"(?:外接设备|上游(?:设备|主机)|信号源|主机|显卡|笔记本(?:电脑)?|电脑|机顶盒|游戏机|播放(?:器|设备))")
OUTPUT_SIGNAL = re.compile(SIGNAL_OWNER + r"[^，,。！？!?；;\r\n]{0,16}(?:送出|输出|传来|发出的?|发送|送进|供给|给到)"
                           r"[^，,。！？!?；;\r\n]{0,10}(?:多少|几|信号的?|实际(?:的)?分辨率|分辨率)|"
                           r"(?:多少|几)[^。！？!?；;\r\n]{0,8}(?:行|列|个)(?:像素)?[^。！？!?；;\r\n]{0,8}"
                           r"(?:来自|由|是从)" + SIGNAL_OWNER)
SIGNAL_MEASURE = re.compile(r"分辨率|像素|画点|横[竖向]|[行列]数")
SIGNAL_BACKGROUND = re.compile(r"^\s*(?:我(?:已经|早就|刚)?(?:清楚|知道|看过|记得|核实过)|我这里(?:已有|有记录)|"
                               r"只是(?:背景|对照|示例))")

# Match a stated change in the object or aggregation covered by the row.
POWER_PART = r"(?:只(?:量|测|算|查)|单(?:量|测|算|看)|另算|和|连(?:着|同)).{0,10}(?:照明灯|灯(?:光|具|泡)?|电机|驱动板)|(?:灯|电机)(?:本体|单独|自身).{0,8}(?:功率|功耗|耗电)"
POT_BOTTOM = r"(?:盆底|底部|底座)(?:的)?(?:外|内|边缘|边沿|直径|宽)"
INSEAM_STRAIGHT = re.compile(r"直线\s*(?:的)?(?:长度|距离|间距|量|测|有多长|多长)|"
                             r"(?:两端|两点|两个端点)(?:间|之间)?(?:的)?(?:最短距离|直线)")
RELATION_CONFLICTS = {field: re.compile(pattern) for field, pattern in {
    "low_speed_power": POWER_PART,
    "high_speed_power": POWER_PART,
    "tool_body_mass": r"(?:连(?:同|着)?|带着|加上|算上|包含)电池|(?:充电器|配件|工具箱)(?:自己|单独|本身|自身|[，,])?.{0,5}(?:多重|重量|几克|公斤)",
    "pot_outside": POT_BOTTOM,
    "pot_inside": POT_BOTTOM,
    "bag_volume_all": r"(?:侧袋|水[壶瓶杯]袋)(?:自己|本身|单独|分别|各自|挑出|拆出)|(?:袋|兜).{0,12}(?:只算(?:袋|兜)|(?:两|二)个(?:外|侧)?袋能装)|(?:不(?:算|带|含)|除去)主[仓体包]",
    "shelf_load": r"(?:托钉|支撑(?:销|件)|托销|承托销|小螺丝)(?:单独|本身|自身|自己|这一颗).{0,10}(?:多重|承重|能(?:放|扛|撑|承))",
}.items()}


@dataclass(frozen=True)
class CatalogueConstraints:
    actual: bool
    edition: bool
    sources: RecordRequest
    conditions: tuple[str, ...]
    changed_counterpart: bool
    serving_bases: frozenset[tuple[Decimal | str, str]]
    excluded_serving_bases: frozenset[tuple[Decimal | str, str]]
    measurement: MeasurementContract

    @classmethod
    def from_request(cls, question):
        sources = requested_record(question)
        question = hide_source_locations(question, sources.locations)
        conditions = [match[match.lastgroup] for match in _asserted(TEST_CONDITION, question)]
        conditions.extend(match["basis"].removesuffix("的").strip() for match in _asserted(EXPLICIT_TEST_BASIS, question)
                          if match["basis"].removesuffix("的").strip() not in NOMINAL_TEST_BASES)
        conditions.extend(match["setup"] for match in _asserted(HYPOTHETICAL_SETUP, question))
        serving, excluded = _serving_bases(question)
        return cls(
            bool(_asserted(ACTUAL_MEASUREMENT, question) or _asserted(EXTERNAL_MEASUREMENT, question)),
            bool(EDITION_REQUEST.search(question)),
            sources,
            tuple(conditions),
            bool(_asserted(FOREIGN_COUNTERPART, question)),
            serving, excluded,
            MeasurementContract.from_request(question),
        )

    def present(self):
        return bool(self.actual or self.edition or self.sources or self.conditions or self.changed_counterpart
                    or self.serving_bases or self.excluded_serving_bases or self.measurement.rollup or self.measurement.changed_item)

    def provenance(self):
        return self.actual or bool(self.sources)

    def permits(self, row, scope, record, *, documented_conditions=()):
        if self.actual or self.changed_counterpart and row["field"] in FIT_FIELDS:
            return False
        if (self.serving_bases or self.excluded_serving_bases) and row["field"] in {"hot_water_rate", "cold_water_rate"}:
            basis, _ = _serving_bases(row["unit"])
            if not self.serving_bases <= basis or self.excluded_serving_bases & basis:
                return False
        if not self.sources.permits(record, row) or not self.measurement.permits(row):
            return False
        if not self.conditions:
            return True
        documented = {_test_basis(term) for term in scope.condition_terms} if scope is not None else set()
        documented.update(_test_basis(term) for term in documented_conditions)
        if record.issuer == "certification" and record.dataset is not None:
            documented.update(DOCUMENTED_TEST_BASES.get((row["field"], row.get("source_column_title")), ()))
        return all(_test_basis(term) in documented for term in self.conditions)


def _compact(term):
    return re.sub(r"\s+", "", term.casefold()).replace("伏特", "v").replace("伏", "v").replace("赫兹", "hz")


def _serving_bases(text):
    text = normalize("NFKC", text).casefold()
    active, excluded = set(), set()
    for match in SERVING_BASIS.finditer(text):
        quantity = match["first"] or match["last"]
        unit = _compact(match["first_unit"] or match["last_unit"])
        target = excluded if EXCLUDED_SERVING_BASIS.search(text[:match.start()]) else active
        target.add(_serving_amount(quantity, unit))
    if active:
        excluded.update(_serving_amount(match["amount"], _compact(match["unit"])) for match in DENIED_QUANTITY.finditer(text)
                        if EXCLUDED_SERVING_BASIS.search(text[:match.start()]))
    return frozenset(active), frozenset(excluded)


def _serving_amount(quantity, unit):
    amount = Decimal(quantity) if quantity[0].isdecimal() else SERVING_NUMERALS.get(quantity, quantity)
    return amount, SERVING_UNITS.get(unit, unit)


def _test_basis(term):
    term = re.sub(r"(?:使用条件|试验条件|测试条件|供电条件|工况|条件|环境)$", "", _compact(term)).removesuffix("的")
    term = re.sub(r"(?<=[档挡速载])(?:运行|测试)$", "", term)
    return re.sub(r"(?<=\d[vz])(?:电压|供电|频率)$", "", term)


def _asserted(pattern, question):
    return [match for match in pattern.finditer(question) if not NEGATED_PREFIX.search(question[:match.start()])]


def relation_conflicts(question, field):
    if field == "inseam":
        return any(not EXCLUDED_CONDITION.search(question[:match.start()])
                   for match in _asserted(INSEAM_STRAIGHT, question))
    if field in WATER_DISPENSING_FIELDS:
        # A purpose or receiving accessory mentioned after the requested
        # value does not set the point of delivery being measured.
        if (ask := WATER_VALUE_REQUEST.search(question)) and (purpose := WATER_PURPOSE.search(question, ask.end())):
            question = question[:purpose.start()]
        points = _asserted(WATER_POINT, question)
        if ALTERED_WATER.search(question) or (points and points[-1].lastgroup != "outlet"):
            return True
        # Temperature is the reported test value. Capacity is a rated amount.
        request = question[points[-2].end():] if len(points) > 1 else question
        return field.endswith("_temp") and bool(WATER_TEMPERATURE_LIMIT.search(request))
    pattern = RELATION_CONFLICTS.get(field)
    return bool(pattern and pattern.search(question))


def whole_place_settings(question, *, mentions_model=False):
    """A standard place-setting count describes the complete dishwasher."""
    text = SETTING_REQUEST_HEAD.sub("", question).strip(" ，,。？！?!呢呀吗")
    if racks := STANDARD_RACKS.match(text):
        text = SETTING_REQUEST_HEAD.sub("", text[racks.end():])
    if mentions_model and text.startswith("它"):
        text = text[1:].lstrip()
    return bool(DISH_SETTINGS.fullmatch(text))


def reading_remainder(question, reading):
    """Remove a scope phrase only where it defines the requested quantity."""
    if reading and reading.field == "tool_body_mass":
        return BODY_EXCLUSION.sub(lambda match: match[0] if NEGATED_PREFIX.search(question[:match.start()]) else " ",
                                  question)
    if reading and reading.field in {"pot_inside", "pot_outside"}:
        return re.sub(r"(?:从|由)?(?:一|这)边(?:直着)?(?:量)?到(?:另(?:一)?|那)边", " ", question)
    if reading and reading.field in WATER_DISPENSING_FIELDS:
        return HOT_WATER_SUBJECT.sub(" ", question)
    return question


# Each row describes both the measurement and its documented condition.
# The question is interpreted before the product's current cards are considered.
MEASUREMENTS = (
    ("low_speed_power", (POWER, r"最慢|最轻(?:那)?一[挡档]|(?:最低|慢速|低速|低)[档挡]|风速最低")),
    ("high_speed_power", (POWER, r"最快|全速|满速|最高(?:速)?[档挡]|高速[档挡]|风速最高")),
    ("network_standby_power", (POWER, r"联[着在]?网|网络连着|开着网络|连(?:着|上)(?:网络|网)", r"待机|等候|驻留|无人使用|闲置")),
    ("standby_delay", (DURATION, r"(?:才|会|就|自动|开始)(?:进(?:入)?|切(?:到|换成)?)(?:休眠|待机)|进(?:入)?(?:休眠|待机)")),
    ("full_load_runtime", (DURATION, r"电池|储能|断电|停电",
                           r"满负荷|全负荷|满载|带足额定负荷|足额(?:的)?(?:负担|负载|负荷)|额定负荷(?:全部|全用|拉满)")),
    ("half_load_runtime", (DURATION, r"电池|储能|断电|停电",
                           r"半载|半负荷|额定(?:能力|负担|负载|负荷)(?:的一半|50%)|一半(?:的)?额定")),
    ("cold_water_temp", (COLD, TEMPERATURE)),
    ("hot_water_temp", (HOT, TEMPERATURE)),
    ("cold_water_rate", (COLD, RATE, WATER_AMOUNT)),
    ("hot_water_rate", (HOT, RATE, WATER_AMOUNT)),
    ("place_settings", (r"(?:几|多少)(?:标准)?套", STD_DISHES, r"容纳|洗|装|放|盛|能一次|一口气")),
    ("refrigerant_charge", (r"冷媒|制冷剂", r"几盎司|多少(?:盎司|克|千克|公斤)|充注量|灌.+重", r"灌|充|填|注")),
    ("bag_volume_core", (CAPACITY, r"主仓|主包|主体|中间.{0,5}(?:仓|袋)", r"只(?:数|算|计)|不(?:带|含|算|计)|除去")),
    ("bag_volume_all", (CAPACITY, r"水[杯瓶壶]袋|侧(?:边|面)?袋|插水[杯瓶壶]",
                        r"连同|包括|加上|算上|合在一起|一并|都算")),
    ("roll_volume", (CAPACITY, r"卷[顶口]|卷起来|卷好|不用卷|放开顶|顶端展开", r"展开|扩|放开|区间|从.{0,8}到")),
    ("inseam", (r"多长|多大|多少(?:公分|厘米)|几(?:公分|厘米|寸)|长度",
                r"裤裆|裆(?:部|点|口)|裤腿内侧|内缝", r"裤脚|裤边|下摆|裤腿|内缝")),
    ("pot_inside", (r"内[径圈沿壁]|内缘|里口|里圈", DIAMETER.pattern)),
    ("pot_outside", (r"外[径圈沿壁]|外缘|外口|外面.{0,6}两[边端]", DIAMETER.pattern)),
    ("tool_body_mass", (r"多(?:重|沉)|重量|多少(?:克|斤|公斤)|几(?:克|斤|公斤)",
                        r"裸机|机身|机体|本体|工具", r"不(?:带|算|装|含)电池|去掉电池|电池不(?:算|在)|裸机")),
    ("eu_size_range", (r"欧洲码|欧码|欧标", r"区间|范围|最(?:小|大|低|高)|从.{0,8}到|都有什么|可选")),
    ("valve_fit", (r"气嘴|嘴头|阀嘴|气门嘴|气门芯",
                   r"哪(?:一)?类|哪(?:一)?种|哪(?:两|几)种|(?:法式|法嘴).{0,9}(?:美式|美嘴)|接口|都(?:接|能用)|能接什么|能用什么")),
    ("chuck_range", (r"夹头|夹具|夹爪", r"上限|范围|直径|粗细|多粗|多细|多少毫米|几毫米",
                     r"夹持|夹住|夹紧|夹得|能夹|可夹|钻头|钻杆")),
)
MEASUREMENTS = tuple((field, tuple(re.compile(cue) for cue in cues)) for field, cues in MEASUREMENTS)


def catalogue_reading(question):
    logical_count = _asserted(LOGICAL_PROCESSORS, question) and REQUESTED_COUNT.search(question)
    pixels = bool(_asserted(PIXEL_AXES, question))
    if not (logical_count or pixels or QUESTION.search(question) or MEASUREMENT_ASK.search(question)):
        return None
    actual = _asserted(ACTUAL_MEASUREMENT, question)
    if logical_count:
        # A platform-realized logical count is distinct from the registry's
        # physical CPU-core column and from the operating-system label.
        return CatalogueReading(None)
    if SIGNAL_MEASURE.search(question) and any(not SIGNAL_BACKGROUND.match(question[hit.end():])
                                              for hit in _asserted(OUTPUT_SIGNAL, question)):
        return CatalogueReading(None)
    if pixels:
        return CatalogueReading(None if actual else "resolution")
    receiving_product = POT_RECEIVER.search(question)
    inverse = POT_AS_INSERT.search(question)
    if DIAMETER.search(question) and inverse and not (
            receiving_product and receiving_product.start() < inverse.end() and inverse['insert']
            and inverse['insert'].endswith('盆')):
        return CatalogueReading(None)
    if DIAMETER.search(question) and (POT_SCOPE.search(question) and CONTAIN.search(question)
                                      or receiving_product and '花盆' in question):
        if MINIMUM.search(question):
            return CatalogueReading(None)
        if MAXIMUM.search(question):
            return CatalogueReading(None if actual else "pot_max_diameter")
    if ENERGY_ASK.search(question) and POWER_SETTING.search(question):
        return CatalogueReading(None)
    if LID.search(question) and BOX.search(question) and MATCH_LID.search(question) and re.search(CAPACITY, question):
        return CatalogueReading(None if actual or LID_BODY.search(question) else "lid_fit")
    if BAG_PART.search(question) and re.search(CAPACITY, question):
        return CatalogueReading(None)
    if UNLISTED_MODE.search(question) and re.search(rf"{POWER}|{DURATION}", question):
        return CatalogueReading(None)
    matches = [(field, cues) for field, cues in MEASUREMENTS if all(cue.search(question) for cue in cues)]
    if not matches:
        return None
    if len(matches) > 1:
        return CatalogueReading(None, ambiguous=True)
    (field, cues), = matches
    if field == "tool_body_mass" and BODY_EXCLUSION.search(question) and not _asserted(BODY_EXCLUSION, question):
        return CatalogueReading(None)
    if DIFFERENCE.search(question) or relation_conflicts(question, field) or any(not any(not EXCLUDED_CONDITION.search(question[:match.start()])
                                                  for match in cue.finditer(question)) for cue in cues):
        return CatalogueReading(None)
    if field == "network_standby_power" and OFFLINE.search(question):
        return CatalogueReading(None)
    return CatalogueReading(None if actual else field)


def single_catalogue_reading(question):
    """Keep a source, condition and the only measurement request together."""
    if not ONE_SENTENCE.fullmatch(question) or LIST.search(question) or CALCULATED_DIFFERENCE.search(question):
        return False
    # Rows and columns with a shared pixel head form one matrix request.
    head = PIXEL_AXIS_PAIR.sub("像素行列数", question)
    leading = re.split(r"[,，、]", head)[:-1]
    if any(STRONG_QUESTION.search(text) or REQUEST_VERB.match(text.strip()) for text in leading):
        return False
    reading = catalogue_reading(question)
    return reading is not None and not reading.ambiguous
